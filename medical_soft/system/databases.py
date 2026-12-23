"""Copie complète d'une base vers une autre : SQLite vers PostgreSQL, et l'inverse pour les sauvegardes."""
import copy
import sqlite3
import uuid
from contextlib import contextmanager

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.color import no_style
from django.db import connections, models, transaction

from .router import use_database

BATCH = 500


class CopyError(Exception):
    """Copie impossible ; le message est destiné à l'utilisateur."""


@contextmanager
def sqlite_database(path):
    """Ouvre un fichier SQLite comme base Django, le temps du bloc. Donne son nom de connexion."""
    alias = f'file_{uuid.uuid4().hex}'
    settings = copy.deepcopy(connections.settings['default'])
    settings.update(ENGINE='django.db.backends.sqlite3', NAME=str(path), OPTIONS={}, ATOMIC_REQUESTS=False,
                    CONN_MAX_AGE=0, USER='', PASSWORD='', HOST='', PORT='')
    connections.settings[alias] = settings
    try:
        yield alias
    finally:
        connections[alias].close()
        del connections[alias]
        del connections.settings[alias]
        ContentType.objects.clear_cache()


def migrate(alias):
    with use_database(alias):
        call_command('migrate', database=alias, verbosity=0, interactive=False)


def all_models():
    return [model for model in apps.get_models(include_auto_created=True)
            if model._meta.managed and not model._meta.proxy]


def count_rows(alias):
    return {model._meta.db_table: model._base_manager.using(alias).count() for model in all_models()}


def clear(alias):
    connection = connections[alias]
    tables = [model._meta.db_table for model in all_models()]
    connection.check_constraints()  # PostgreSQL refuse de vider une table dont des vérifications attendent
    with connection.cursor() as cursor:
        for statement in connection.ops.sql_flush(no_style(), tables, reset_sequences=True, allow_cascade=True):
            cursor.execute(statement)


def _check_lengths(record, fields):
    """SQLite accepte un texte trop long, PostgreSQL non : l'erreur doit dire quelle fiche corriger."""
    for field in fields:
        value = getattr(record, field.attname)
        if isinstance(field, models.CharField) and field.max_length and value and len(str(value)) > field.max_length:
            raise CopyError(
                f"{record._meta.verbose_name} n° {record.pk} : le champ « {field.verbose_name} » dépasse "
                f"{field.max_length} caractères. Raccourcissez-le, puis recommencez.")


def copy_all(source, target):
    """Remplace tout le contenu de la base target par celui de source. Tout ou rien.

    Les valeurs sont écrites telles quelles : ni date de modification changée, ni historique ajouté.
    """
    with transaction.atomic(using=target):
        clear(target)
        for model in all_models():
            fields = model._meta.local_concrete_fields
            manager, batch = model._base_manager, []
            for record in manager.using(source).order_by('pk').iterator(chunk_size=BATCH):
                _check_lengths(record, fields)
                batch.append(record)
                if len(batch) == BATCH:
                    manager.using(target)._insert(batch, fields=fields, using=target, raw=True)
                    batch = []
            if batch:
                manager.using(target)._insert(batch, fields=fields, using=target, raw=True)
        with connections[target].cursor() as cursor:
            for statement in connections[target].ops.sequence_reset_sql(no_style(), all_models()):
                cursor.execute(statement)
        before, after = count_rows(source), count_rows(target)
        if before != after:
            wrong = ', '.join(table for table in before if before[table] != after.get(table))
            raise CopyError(f"La copie est incomplète ({wrong}). Rien n'a été changé.")
    ContentType.objects.clear_cache()
    return after


def dump_to_sqlite(path):
    """Copie la base du cabinet dans un fichier SQLite, même pendant l'utilisation. Renvoie les nombres de lignes."""
    default = connections['default']
    # Dans une transaction, la copie directe de SQLite attendrait sa propre fin.
    if default.vendor == 'sqlite' and not default.in_atomic_block:
        default.ensure_connection()
        target = sqlite3.connect(str(path))
        try:
            default.connection.backup(target)
        finally:
            target.close()
        with sqlite_database(path) as alias:
            return count_rows(alias)
    with sqlite_database(path) as alias:
        migrate(alias)
        with transaction.atomic():
            if default.vendor == 'postgresql' and not default.savepoint_ids:
                with default.cursor() as cursor:  # une seule image de la base, même si l'équipe écrit en même temps
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            return copy_all('default', alias)


def check_sqlite(path):
    """Renvoie '' si le fichier est une base saine, sinon le problème."""
    connection = sqlite3.connect(str(path))
    try:
        result = connection.execute('PRAGMA integrity_check').fetchone()[0]
        return '' if result == 'ok' else str(result)[:200]
    except sqlite3.DatabaseError as error:
        return str(error)
    finally:
        connection.close()
