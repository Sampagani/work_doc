from pathlib import Path

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from system.databases import CopyError, check_sqlite, copy_all, migrate, sqlite_database


class Command(BaseCommand):
    help = "Copie une base SQLite dans la base PostgreSQL indiquée dans .env. Le fichier SQLite n'est pas modifié."

    def add_arguments(self, parser):
        parser.add_argument('file', help="par exemple db.sqlite3")

    def handle(self, *args, file, **options):
        path = Path(file)
        if connection.vendor != 'postgresql':
            raise CommandError("Le fichier .env n'indique pas PostgreSQL (DJANGO_DB_NAME).")
        if not path.is_file():
            raise CommandError(f"Fichier introuvable : {path}")
        problem = check_sqlite(path)
        if problem:
            raise CommandError(f"Base SQLite abîmée : {problem}")
        call_command('migrate', verbosity=0, interactive=False)
        patient = apps.get_model('medical_records.Patient')
        if get_user_model().objects.exists() or patient.objects.exists():
            raise CommandError("La base PostgreSQL contient déjà des comptes ou des patients. Rien n'a été copié.")
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / 'db.sqlite3'
            shutil.copyfile(path, work)  # la mise à niveau se fait sur une copie
            with sqlite_database(work) as alias:
                migrate(alias)
                try:
                    rows = copy_all(alias, 'default')
                except CopyError as error:
                    raise CommandError(str(error))
        self.stdout.write(self.style.SUCCESS(
            f"{sum(rows.values())} lignes copiées et comptées, dont "
            f"{rows['medical_records_patient']} patients et {rows['accounts_userprofile']} comptes."))
