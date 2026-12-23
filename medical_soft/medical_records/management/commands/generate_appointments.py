# medical_records/management/commands/generate_appointments.py
import os
import django
import random
from datetime import date, timedelta, datetime
from django.core.management.base import BaseCommand
from faker import Faker

# Set up Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from medical_records.models import Patient
from appointments.models import Appointment

class Command(BaseCommand):
    help = 'Generates random appointments for all patients'

    def handle(self, *args, **options):
        fake = Faker()
        patients = Patient.objects.all()
        
        if not patients:
            self.stdout.write(self.style.WARNING("No patients found in the database."))
            return

        for patient in patients:
            # Generate a random date in the next 30 days
            start_date = date.today()
            end_date = date.today() + timedelta(days=30)
            time_between_dates = end_date - start_date
            days_between_dates = time_between_dates.days
            random_number_of_days = random.randrange(days_between_dates)
            appointment_date = start_date + timedelta(days=random_number_of_days)

            # Generate a random time between 9 AM and 5 PM
            start_hour = 9
            end_hour = 17
            random_hour = random.randint(start_hour, end_hour)
            random_minute = random.choice([0, 15, 30, 45])
            start_time = datetime.combine(appointment_date, datetime.min.time()).replace(hour=random_hour, minute=random_minute).time()
            end_time = datetime.combine(appointment_date, datetime.min.time()).replace(hour=random_hour + 1, minute=random_minute).time()

            # Create a new appointment object
            appointment = Appointment.objects.create(
                patient=patient,
                date=appointment_date,
                start_time=start_time,
                end_time=end_time,
                notes=fake.sentence()
            )
            self.stdout.write(self.style.SUCCESS(f"Created appointment: {appointment}"))

        self.stdout.write(self.style.SUCCESS(f"Successfully generated appointments for {len(patients)} patients."))