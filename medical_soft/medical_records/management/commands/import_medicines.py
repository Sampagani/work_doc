# medical_records/management/commands/import_medicines.py
import csv
import os
from django.core.management.base import BaseCommand
from medical_records.models import Medicine
from pathlib import Path

class Command(BaseCommand):
    help = 'Imports medicines from a CSV file'

    def handle(self, *args, **options):
        # Get the directory of manage.py
        manage_py_dir = Path(__file__).resolve().parent.parent.parent.parent
        csv_file_path = os.path.join(manage_py_dir, 'scraped_data.csv')

        if not os.path.exists(csv_file_path):
            self.stdout.write(self.style.ERROR(f"CSV file not found at: {csv_file_path}"))
            return

        with open(csv_file_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file, quoting=csv.QUOTE_MINIMAL)  # Use QUOTE_MINIMAL
            for row in reader:
                try:
                    Medicine.objects.create(
                        Nom=row['Nom'],
                        Dci=row['Dci'],
                        Classe_therapeutique=row['Classe thérapeutique'],
                        Classe_pharmacologique=row['Classe pharmacologique'],
                        Dosage=row['Dosage'],
                        Princeps=row['Princeps'],
                        Conditionnement=row['Conditionnement'],
                        N_denregistrement=row['N° d\'enregistrement'],
                        Laboratoire=row['Laboratoire'],
                        Fome_galenique=row['Fome galenique'],
                        Liste=row['Liste'],
                        Prix=row['Prix'],
                        PDF_Link=row['PDF_Link'],
                        Image_Link=row['Image_Link'],
                        Type=row['Type'],
                        Pays=row['Pays'],
                        Remboursable=row['Remboursable'],
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"Error importing row: {row}. Error: {e}"))
        self.stdout.write(self.style.SUCCESS('Successfully imported medicines.'))