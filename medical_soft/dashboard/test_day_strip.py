from datetime import date, datetime, time
from unittest import mock
from types import SimpleNamespace

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from appointments.models import Appointment
from dashboard.day_strip import day_strip
from dashboard.models import ClinicSettings
from medical_records.templatetags.record_facts import history_facts, profile_facts
from medical_records.models import MedicalHistory, Patient


def visit(start, end):
    return SimpleNamespace(start_time=time(*start), end_time=time(*end))


class DayStripTests(TestCase):
    def setUp(self):
        clinic = ClinicSettings.load()
        clinic.opening_time, clinic.closing_time = time(8), time(18)
        clinic.save()

    def test_places(self):
        strip = day_strip([visit((8, 0), (9, 0)), visit((13, 0), (13, 30))], datetime(2026, 1, 5, 13, 0))
        self.assertEqual([(block['left'], block['width'], block['row']) for block in strip['blocks']],
                         [('0.00', '10.00', 1), ('50.00', '5.00', 1)])
        self.assertEqual((strip['now_left'], strip['rows'], strip['open_width']), ('50.00', 1, '100.00'))

    def test_same_hour_uses_several_rows(self):
        strip = day_strip([visit((9, 0), (9, 30))] * 5 + [visit((9, 30), (10, 0))], datetime(2026, 1, 5, 20, 0))
        self.assertEqual([block['row'] for block in strip['blocks']], [1, 2, 3, 3, 3, 1])
        self.assertEqual((strip['rows'], strip['now_left']), (3, None))

    def test_outside_opening_hours(self):
        strip = day_strip([visit((6, 30), (7, 0)), visit((18, 30), (19, 15))], datetime(2026, 1, 5, 6, 0))
        self.assertEqual(strip['hours'][0], {'left': '0.00', 'label': '6 h'})
        for block in strip['blocks']:
            self.assertLessEqual(float(block['left']) + float(block['width']), 100)

    def test_empty_day(self):
        self.assertIsNone(day_strip([], datetime(2026, 1, 5, 9, 0)))


class HomeDayTests(TestCase):
    def test_confirmed_appointment_is_the_next_one(self):
        doctor = UserProfile.objects.create_user('doctor', user_type='doctor')
        patient = Patient.objects.create(first_name='Alpha', last_name='Essai', gender='female', date_of_birth=date(1980, 1, 1))
        morning = timezone.make_aware(datetime.combine(timezone.localdate(), time(8)))
        for hour, status in ((9, 'confirmed'), (10, 'scheduled')):
            Appointment.objects.create(patient=patient, date=morning.date(), start_time=time(hour), end_time=time(hour, 20), status=status)
        self.client.force_login(doctor)
        with mock.patch('dashboard.home.timezone.localtime', return_value=morning), mock.patch('dashboard.home.mark_missed'):
            page = self.client.get(reverse('home'))
        self.assertEqual(page.context['next_appointment'].start_time, time(9))
        self.assertContains(page, 'id="home-day"')


class RecordFactsTests(TestCase):
    def test_filled_then_missing(self):
        patient = Patient(first_name='Alpha', last_name='Essai', gender='female', date_of_birth=date(1980, 1, 1), height='170')
        facts = profile_facts(patient)
        self.assertIn(('Taille', '170 cm'), facts['filled'])
        self.assertIn('Groupe sanguin', facts['missing'])
        history = MedicalHistory(patient=patient, allergies='Pénicilline', pregnancies=0)
        shown = history_facts({'clinic': SimpleNamespace(show_obstetrics=True)}, history)
        # Zéro grossesse est une réponse, pas un oubli.
        self.assertEqual(shown['filled'], [('Allergies', 'Pénicilline'), ('Grossesses', 0)])
        self.assertIn('Accouchements', shown['missing'])
        hidden = history_facts({'clinic': SimpleNamespace(show_obstetrics=False)}, history)
        self.assertNotIn('Accouchements', hidden['missing'])
