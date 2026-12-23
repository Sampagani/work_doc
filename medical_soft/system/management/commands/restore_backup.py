from getpass import getpass
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from system.backup import BackupError, restore
from system.databases import CopyError


class Command(BaseCommand):
    help = "Remplace les données actuelles par celles d'une sauvegarde. Arrêtez l'application avant."

    def add_arguments(self, parser):
        parser.add_argument('file', help="fichier .msauv")
        parser.add_argument('--yes', action='store_true', help="ne pas demander de confirmation")

    def handle(self, *args, file, yes, **options):
        path = Path(file)
        if not path.is_file():
            raise CommandError(f"Fichier introuvable : {path}")
        self.stdout.write("L'application doit être arrêtée. Les données actuelles seront mises de côté, pas effacées.")
        if not yes and input("Tapez RESTAURER pour continuer : ").strip() != 'RESTAURER':
            raise CommandError("Annulé. Rien n'a changé.")
        key = getpass("Clé de sauvegarde (elle ne s'affiche pas) : ")
        try:
            content, saved = restore(path, key)
        except (BackupError, CopyError) as error:
            raise CommandError(f"{error} Les données actuelles n'ont pas changé.")
        except PermissionError as error:
            raise CommandError(f"Un fichier est encore ouvert. Arrêtez l'application, puis recommencez. ({error})")
        self.stdout.write(self.style.SUCCESS(
            f"Données du {content['created_at'][:16].replace('T', ' à ')} restaurées : "
            f"{content['rows'].get('medical_records_patient', 0)} patients, {len(content['files'])} fichiers."))
        for item in saved:
            self.stdout.write(f"Anciennes données gardées ici : {item}")
