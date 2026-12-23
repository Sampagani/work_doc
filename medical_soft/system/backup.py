"""Sauvegarde chiffrée de la base et des fichiers des patients, vérification et restauration."""
import hashlib
import json
import logging
import os
import re
import shutil
import tarfile
import tempfile
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.db import connections
from django.utils import timezone

from .crypto import DecryptingReader, EncryptingWriter, WrongKey
from .databases import CopyError, check_sqlite, copy_all, dump_to_sqlite, migrate, sqlite_database
from .locks import lock
from .models import Backup, BackupSettings, TaskLock

logger = logging.getLogger(__name__)
SUFFIX = '.msauv'
BLOCK = 1024 * 1024
KEEP_DAYS, KEEP_WEEKS, KEEP_MONTHS = 14, 8, 12
LATE_AFTER = timedelta(days=2)


class BackupError(Exception):
    """Message destiné à l'utilisateur."""


def main_folder(config=None):
    config = config or BackupSettings.load()
    return Path(config.folder or settings.BACKUP_FOLDER)


def _digest(file):
    digest = hashlib.sha256()
    while block := file.read(BLOCK):
        digest.update(block)
    return digest.hexdigest()


# --- Écriture ---

def _media_files():
    root = Path(settings.MEDIA_ROOT)
    for folder, _, names in os.walk(root):
        for name in sorted(names):
            path = Path(folder) / name
            if path.is_file() and not path.is_symlink():
                yield path, path.relative_to(root).as_posix()


def write_archive(target, key):
    """Écrit la sauvegarde dans target (fichier ouvert). Renvoie son contenu : nombres de lignes et fichiers."""
    files = {}
    writer = EncryptingWriter(target, key)
    with tempfile.TemporaryDirectory() as folder, tarfile.open(fileobj=writer, mode='w|gz') as archive:
        database = Path(folder) / 'db.sqlite3'
        rows = dump_to_sqlite(database)
        archive.add(database, 'db.sqlite3')
        for path, name in _media_files():
            try:
                with path.open('rb') as file:
                    # L'empreinte est celle des octets écrits, relus depuis le même fichier ouvert.
                    digest = _digest(file)
                    file.seek(0)
                    info = archive.gettarinfo(arcname=f'media/{name}', fileobj=file)
                    archive.addfile(info, file)
            except FileNotFoundError:
                continue  # supprimé par l'équipe pendant la sauvegarde
            files[name] = digest
        content = {'version': 1, 'created_at': timezone.now().isoformat(), 'rows': rows, 'files': files}
        summary = Path(folder) / 'contenu.json'
        summary.write_text(json.dumps(content), encoding='utf-8')
        archive.add(summary, 'contenu.json')
    writer.finish()
    return content


# --- Lecture ---

def _safe_name(name):
    path = PurePosixPath(name)
    return not (path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name)


def read_archive(path, key, folder, with_media=True):
    """Déchiffre dans folder et contrôle tout : clé, empreintes, base saine, nombres de lignes."""
    folder, found, content = Path(folder), {}, None
    try:
        with open(path, 'rb') as source:
            reader = DecryptingReader(source, key)
            with tarfile.open(fileobj=reader, mode='r|gz') as archive:
                for member in archive:
                    if not member.isfile() or not _safe_name(member.name):
                        raise BackupError("La sauvegarde contient un fichier inattendu.")
                    data = archive.extractfile(member)
                    if member.name == 'contenu.json':
                        content = json.loads(data.read())
                    elif member.name == 'db.sqlite3' or (member.name.startswith('media/') and with_media):
                        target = folder / member.name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with target.open('wb') as output:
                            shutil.copyfileobj(data, output, BLOCK)
                        if member.name.startswith('media/'):
                            with target.open('rb') as written:
                                found[member.name[6:]] = _digest(written)
                    elif member.name.startswith('media/'):
                        found[member.name[6:]] = _digest(data)
            reader.drain()
    except WrongKey as error:
        raise BackupError(str(error)) from None
    except (tarfile.TarError, EOFError, ValueError, OSError) as error:
        raise BackupError(f"Sauvegarde illisible : {error}") from error
    database = folder / 'db.sqlite3'
    if content is None or not database.exists():
        raise BackupError("La sauvegarde est incomplète.")
    if found != content['files']:
        raise BackupError("Un fichier de patient manque ou a changé dans la sauvegarde.")
    problem = check_sqlite(database)
    if problem:
        raise BackupError(f"La base de la sauvegarde est abîmée : {problem}")
    return content


def _check_rows(database, content):
    """Compare avec la base ouverte. Une table absente vient d'une autre version : elle n'est pas comparée ici."""
    import sqlite3
    connection = sqlite3.connect(str(database))
    try:
        tables = {name for name, in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, expected in content['rows'].items():
            if table not in tables:
                raise BackupError(f"La table {table} manque dans la sauvegarde.")
            found = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if found != expected:
                raise BackupError(f"La table {table} contient {found} lignes au lieu de {expected}.")
    finally:
        connection.close()


def test_archive(path, key):
    """Restaure la sauvegarde dans un dossier provisoire, puis l'efface. Lève BackupError en cas de problème."""
    with tempfile.TemporaryDirectory() as folder:
        content = read_archive(path, key, folder, with_media=False)
        _check_rows(Path(folder) / 'db.sqlite3', content)
        return content


def run_test(backup, key=None):
    """Test de restauration d'une sauvegarde de la liste."""
    backup.tested_at = timezone.now()
    try:
        if not backup.on_disk:
            raise BackupError("Le fichier n'est plus dans son dossier.")
        content = test_archive(backup.path, key or BackupSettings.load().key)
        backup.test_ok = True
        backup.test_message = (f"{content['rows'].get('medical_records_patient', 0)} patients et "
                               f"{len(content['files'])} fichiers relus.")
    except BackupError as error:
        backup.test_ok, backup.test_message = False, str(error)[:500]
    backup.save()
    return backup.test_ok


# --- Sauvegarde complète ---

def _copy_away(source, config, backup):
    backup.copy_folder = config.second_folder
    if not config.second_folder:
        backup.copy_status = ''
        return
    folder = Path(config.second_folder)
    part = folder / (source.name + '.part')
    try:
        if not folder.is_dir():  # disque débranché : ne pas créer un dossier au mauvais endroit
            raise OSError("dossier introuvable, disque débranché ?")
        shutil.copyfile(source, part)
        with source.open('rb') as first, part.open('rb') as second:
            if _digest(first) != _digest(second):
                raise OSError("la copie est différente de l'original")
        os.replace(part, folder / source.name)
        backup.copy_status = 'ok'
    except OSError as error:
        part.unlink(missing_ok=True) if folder.is_dir() else None
        backup.copy_status = 'failed'
        backup.message = f"Copie hors du cabinet impossible : {error}"[:500]


def make_backup(user=None, automatic=False):
    """Sauvegarde, vérifie en relisant tout, copie dans le second dossier, puis efface les plus anciennes."""
    config = BackupSettings.load()
    if not config.key:
        raise BackupError("Créez d'abord la clé de sauvegarde.")
    with lock('backup') as free:
        if not free:
            raise BackupError("Une sauvegarde est déjà en cours.")
        Backup.objects.filter(status='running').update(status='failed', message="Interrompue avant la fin.")
        backup = Backup.objects.create(created_by=user, automatic=automatic)
        part = None
        try:
            folder = main_folder(config)
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f'medical_soft_{timezone.localtime():%Y%m%d_%H%M%S}_{backup.pk}{SUFFIX}'
            part = target.with_name(target.name + '.part')
            with part.open('wb') as file:
                write_archive(file, config.key)
            content = test_archive(part, config.key)
            os.replace(part, target)
            backup.folder, backup.file_name, backup.size = str(folder), target.name, target.stat().st_size
            backup.patients = content['rows'].get('medical_records_patient', 0)
            backup.files = len(content['files'])
            backup.status, backup.tested_at, backup.test_ok = 'ok', timezone.now(), True
            backup.test_message = "Relue entièrement après l'écriture."
            _copy_away(target, config, backup)
        except Exception as error:
            if part:
                part.unlink(missing_ok=True)
            logger.exception("Sauvegarde impossible")
            backup.status = 'failed'
            backup.message = (str(error) if isinstance(error, (BackupError, CopyError, OSError))
                              else f"Erreur inattendue : {type(error).__name__}")[:500]
        backup.finished_at = timezone.now()
        backup.save()
        if backup.status == 'ok':
            remove_old_backups()
    return backup


def to_keep(backups):
    """Toutes celles de 14 jours, puis une par semaine (8) et une par mois (12)."""
    kept, weeks, months = set(), set(), set()
    now = timezone.now()
    for backup in backups:  # de la plus récente à la plus ancienne
        day = timezone.localtime(backup.started_at).date()
        week, month = tuple(day.isocalendar())[:2], (day.year, day.month)
        if now - backup.started_at < timedelta(days=KEEP_DAYS):
            kept.add(backup.pk)
        if week not in weeks and len(weeks) < KEEP_WEEKS:
            weeks.add(week)
            kept.add(backup.pk)
        if month not in months and len(months) < KEEP_MONTHS:
            months.add(month)
            kept.add(backup.pk)
    return kept


def remove_old_backups():
    """N'efface que les fichiers créés par l'application et connus de la liste."""
    backups = list(Backup.objects.filter(status='ok'))
    kept = to_keep(backups)
    for backup in backups:
        if backup.pk in kept:
            continue
        try:
            for folder in {backup.folder, backup.copy_folder} - {''}:
                (Path(folder) / backup.file_name).unlink(missing_ok=True)
            backup.delete()
        except OSError:
            logger.warning("Ancienne sauvegarde non effacée : %s", backup.file_name)
    Backup.objects.filter(status='failed', started_at__lt=timezone.now() - timedelta(days=90)).delete()


def last_good():
    return Backup.objects.filter(status='ok').first()


def backup_is_due(now=None):
    """Une sauvegarde automatique par jour après l'heure choisie, ou dès le démarrage si la dernière date trop."""
    config, now = BackupSettings.load(), timezone.localtime(now)
    if not (config.key and config.automatic):
        return False
    recent = Backup.objects.filter(automatic=True, started_at__gt=now - timedelta(hours=1))
    if recent.exists():
        return False  # après un échec, nouvel essai une heure plus tard
    last = last_good()
    if last is None or now - last.started_at > timedelta(hours=26):
        return True
    hour = datetime.combine(now.date(), config.hour, now.tzinfo)
    return now >= hour and last.started_at < hour


def backup_state():
    """Résumé pour l'accueil et la page : niveau (ok, warning, danger) et phrase."""
    config, last = BackupSettings.load(), last_good()
    if not config.key:
        return {'level': 'danger', 'text': "Les sauvegardes ne sont pas réglées."}
    if last is None:
        return {'level': 'danger', 'text': "Aucune sauvegarde réussie.", 'last': None}
    if timezone.now() - last.started_at > LATE_AFTER:
        return {'level': 'danger', 'text': "La dernière sauvegarde est trop ancienne.", 'last': last}
    if not config.key_confirmed:
        return {'level': 'warning', 'text': "Notez la clé sur papier : sans elle, rien ne peut être restauré.", 'last': last}
    if last.copy_status != 'ok':
        return {'level': 'warning', 'text': "Pas de copie hors du cabinet : un vol ou un incendie détruirait tout.",
                'last': last}
    return {'level': 'ok', 'text': "Les données sont sauvegardées.", 'last': last}


# --- Restauration ---

def _free_name(path, label):
    stamp = timezone.localtime().strftime('%Y%m%d_%H%M%S')
    return path.with_name(f'{path.stem}_{label}_{stamp}{path.suffix}')


def restore(path, key):
    """Remplace la base et les fichiers par ceux de la sauvegarde. L'existant est mis de côté, jamais effacé.

    La sauvegarde est vérifiée et mise à niveau avant de toucher aux données actuelles.
    """
    media = Path(settings.MEDIA_ROOT)
    media.parent.mkdir(parents=True, exist_ok=True)
    # Dans le même dossier que media : le remplacement est alors un simple renommage.
    with tempfile.TemporaryDirectory(dir=media.parent, prefix='restauration_') as folder:
        content = read_archive(path, key, folder)
        database = Path(folder) / 'db.sqlite3'
        _check_rows(database, content)
        with sqlite_database(database) as alias:
            migrate(alias)
            # La sauvegarde a été prise pendant son propre travail : elle ne doit pas sembler en cours.
            TaskLock.objects.using(alias).all().delete()
            Backup.objects.using(alias).filter(status='running').delete()
        new_media = Path(folder) / 'media'
        new_media.mkdir(exist_ok=True)

        saved, default = [], connections['default']
        old_media = _free_name(media, 'avant')
        if media.exists():
            os.replace(media, old_media)  # en premier : échoue sans rien changer si un fichier est ouvert
            saved.append(old_media)
        try:
            if default.vendor == 'sqlite':
                current = Path(settings.DATABASES['default']['NAME'])
                default.close()
                if current.exists():
                    old = _free_name(current, 'avant')
                    os.replace(current, old)
                    saved.append(old)
                try:
                    shutil.copyfile(database, current)
                except OSError:
                    if saved and saved[-1] != old_media:
                        os.replace(saved.pop(), current)
                    raise
            else:
                old = _free_name(media.parent / 'db.sqlite3', 'avant')
                dump_to_sqlite(old)
                saved.append(old)
                with sqlite_database(database) as alias:
                    copy_all(alias, 'default')
            os.replace(new_media, media)
        except Exception:
            if old_media.exists() and not media.exists():
                os.replace(old_media, media)
            raise
    return content, saved
