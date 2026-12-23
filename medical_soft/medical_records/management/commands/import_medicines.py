from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from medical_records.medicine_import import MODES, import_medicines


class Command(BaseCommand):
    help = "Met à jour les médicaments depuis la nomenclature officielle enregistrée en CSV."

    def add_arguments(self, parser):
        parser.add_argument('fichier')
        parser.add_argument('--mode', choices=[mode for mode, _ in MODES], default='update')
        parser.add_argument('--essai', action='store_true', help="Compte sans rien enregistrer.")

    def handle(self, *args, **options):
        try:
            count = import_medicines(Path(options['fichier']).read_bytes(), options['mode'], options['essai'])
        except (OSError, ValueError) as error:
            raise CommandError(f"Rien n'a été importé. {error}")
        self.stdout.write(', '.join(f"{name} : {number}" for name, number in count.items()))
