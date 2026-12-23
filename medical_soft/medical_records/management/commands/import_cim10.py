from django.core.management.base import BaseCommand, CommandError

from medical_records.cim10 import read_codes, update_catalogue
from medical_records.models import DiagnosisCode


class Command(BaseCommand):
    help = "Ajoute des codes CIM-10 depuis un fichier CSV « code;libelle » (UTF-8)."

    def add_arguments(self, parser):
        parser.add_argument('fichier')

    def handle(self, *args, **options):
        try:
            count = update_catalogue(DiagnosisCode, read_codes(options['fichier']))
        except (OSError, ValueError) as error:
            raise CommandError(f"Rien n'a été importé. {error}")
        self.stdout.write(self.style.SUCCESS(f"{count} codes CIM-10 ajoutés ou mis à jour."))
