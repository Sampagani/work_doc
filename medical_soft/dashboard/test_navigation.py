"""Menu, « Ma journée » et page de connexion."""
import re
from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.test import RequestFactory, TestCase
from django.urls import resolve, reverse
from django.utils import timezone

from accounts.models import UserProfile
from accounts.permissions import can_open
from appointments.models import Appointment, DoctorSchedule
from dashboard import navigation
from dashboard.models import ClinicSettings
from messaging.models import Conversation, Message
from medical_records.models import Consultation, Patient, WaitingList

NOON = timezone.make_aware(datetime(2030, 3, 6, 12, 0))  # un mercredi


class NavigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create = UserProfile.objects.create_user
        cls.users = {role: create(role, user_type=role) for role in (
            'doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        cls.users['admin'] = create('admin', is_staff=True)
        cls.doctor = cls.users['doctor']
        cls.patients = [Patient.objects.create(
            first_name=name, last_name='Fictif', date_of_birth='1970-01-01', gender='female') for name in 'ABCDEFGHIJKL']

    def visit(self, patient=None, doctor=None, minutes=0):
        found = Consultation.objects.create(
            patient=patient or self.patients[0], doctor=doctor or self.doctor, status='in_progress')
        Consultation.objects.filter(pk=found.pk).update(started_at=NOON - timedelta(minutes=minutes))
        return found

    def appointment(self, patient, hour, minute=0, **fields):
        start = time(hour, minute)
        return Appointment.objects.create(**{
            'patient': self.patients[patient], 'doctor': self.doctor, 'date': NOON.date(), 'start_time': start,
            'end_time': (datetime.combine(NOON, start) + timedelta(minutes=20)).time(), **fields})

    def day(self, user=None):
        with patch('django.utils.timezone.now', return_value=NOON):
            return navigation.my_day(user or self.doctor)

    # Menu
    def test_every_link_of_the_menu_opens_for_its_role(self):
        visit = self.visit()
        pages = [reverse('home'), reverse('medical_records:consultation_page', args=[visit.pk])]
        for role, user in self.users.items():
            self.client.force_login(user)
            for page in pages[:1] if role in ('accountant', 'admin') else pages:
                html = self.client.get(page).content.decode()
                menus = html[html.index('id="sidebar"'):html.index('messages-container')]
                links = set(re.findall(r'href="([^"]+)"', menus))
                self.assertGreater(len(links), 8, role)
                for link in links:
                    self.assertEqual(self.client.get(link.replace('&amp;', '&')).status_code, 200, f'{role} {link}')

    def test_menu_follows_the_permissions(self):
        for role, user in self.users.items():
            request = RequestFactory().get('/')
            request.user, request.resolver_match = user, resolve('/')
            found = navigation.sections(request)
            shown = {page['url'] for section in found for page in section['pages']}
            for *_, pages in navigation.SECTIONS:
                for _, view in pages:
                    app = view.split(':')[0]
                    allowed = user.is_staff if app == 'admin' else can_open(user, view, app)
                    if (role == 'accountant' and view == 'accounts:profile_list'
                            or role == 'admin' and view in navigation.CARE_ONLY):
                        allowed = False
                    self.assertEqual(reverse(view) in shown, allowed, f'{role} {view}')
            self.assertEqual([section['code'] for section in navigation.phone_sections(found)],
                             {'accountant': ['home', 'messages', 'billing'],
                              'admin': ['home', 'messages', 'billing', 'settings'],
                              }.get(role, ['home', 'patients', 'agenda', 'messages']))

    def test_the_part_of_the_page_is_marked(self):
        self.client.force_login(self.doctor)
        for view, label in (('home', 'Accueil'), ('medical_records:patient_add', 'Patients'),
                            ('reminders:list', 'Agenda'), ('lab_import:list', 'Résultats'),
                            ('orientations:certificate_template_list', 'Catalogues'),
                            ('dashboard:medicine_create', 'Catalogues'), ('accounts:profile_list', 'Comptes')):
            html = self.client.get(reverse(view)).content.decode()
            self.assertEqual(re.findall(r'class="menu-link" aria-current="true"><i[^>]*></i>([^<]+)', html), [label], view)

    def test_settings_pages_are_in_the_menu_of_the_administrator(self):
        boss = UserProfile.objects.create_user('boss', user_type='doctor', is_staff=True)
        self.client.force_login(boss)
        for view, label in (('appointments:setup', 'Motifs, salles et assurances'), ('lab_import:codes', 'Codes du laboratoire'),
                            ('reminders:settings', 'Réglages des rappels'), ('dashboard:clinic_settings', 'Réglages du cabinet')):
            html = self.client.get(reverse(view)).content.decode()
            self.assertIn(f'aria-current="page">{label}</a>', html)
            self.assertEqual(re.findall(r'class="menu-link" aria-current="true"><i[^>]*></i>([^<]+)', html), ['Réglages'], view)

    def test_consultation_menu(self):
        visit = self.visit()
        url = reverse('medical_records:consultation_page', args=[visit.pk])
        create = reverse('prescriptions:create_prescription') + f'?consultation_id={visit.pk}'
        for role, sees in (('doctor', True), ('replacement', True), ('nurse', False), ('secretary', False)):
            self.client.force_login(self.users[role])
            html = self.client.get(url).content.decode()
            self.assertEqual(f'href="{create}"' in html, sees, role)
            self.assertIn('menu-link-small" aria-current="page"><i class="fas fa-stethoscope" aria-hidden="true"></i>Consultation', html)
            self.assertNotIn('id="my-day"', html)
        self.client.force_login(self.doctor)
        # Un groupe replié s'ouvre quand sa page est affichée.
        html = self.client.get(reverse('riskcalculation:egfr', args=[visit.pk])).content.decode()
        self.assertRegex(html, r'<details class="menu-group" open><summary>Calculs de risque')
        self.assertRegex(html, r'<details class="menu-group"><summary>Historique et rapport')

    def test_unread_messages_are_counted_in_both_menus(self):
        self.client.force_login(self.doctor)
        badge = '<span class="menu-count" data-unread{}>{}</span>'
        self.assertContains(self.client.get(reverse('home')), badge.format(' hidden', 0), count=2)
        talk = Conversation.objects.create()
        talk.participants.set([self.doctor, self.users['nurse']])
        Message.objects.create(conversation=talk, sender=self.users['nurse'], content='Bonjour')
        self.assertContains(self.client.get(reverse('home')), badge.format('', 1), count=2)

    # Ma journée
    def test_day_states(self):
        for index, (hour, status) in enumerate([
                (8, 'completed'), (9, 'completed'), (10, 'completed'), (11, 'scheduled'), (14, 'confirmed'),
                (15, 'cancelled'), (16, 'missed')]):
            self.appointment(index, hour, status=status)
        self.appointment(7, 11, 30, status='in_consultation')
        visit = self.visit(self.patients[7], minutes=25)
        self.appointment(8, 11, 40, status='arrived')
        for patient, minutes in ((self.patients[8], 65), (self.patients[9], 5)):  # le deuxième vient sans rendez-vous
            entry = WaitingList.objects.create(patient=patient)
            WaitingList.objects.filter(pk=entry.pk).update(added_at=NOON - timedelta(minutes=minutes))
        lines = [(f"{line['time']:%H:%M}", line['patient'] and line['patient'].first_name, line['state'], line['detail'])
                 for line in self.day()['lines']]
        self.assertEqual(lines, [
            ('09:00', 'B', 'done', ''), ('10:00', 'C', 'done', ''), ('11:00', 'D', 'next', 'Pas encore arrivé'),
            ('11:30', 'H', 'now', 'En cours, 25 min'), ('11:40', 'I', 'waiting', 'Attend, 1 h 05'),
            ('11:55', 'J', 'waiting', 'Attend, 5 min'), ('12:00', None, 'free', 'Libre 2 h 00'), ('14:00', 'E', 'next', '')])
        self.assertIn(reverse('medical_records:consultation_page', args=[visit.pk]),
                      [line['url'] for line in self.day()['lines']])

    def test_a_doctor_sees_only_his_day(self):
        other = self.users['replacement']
        self.appointment(0, 14)
        self.appointment(1, 15, doctor=other)
        self.appointment(2, 16, doctor=None)
        self.visit(self.patients[3], doctor=other)

        def names(user):
            return [line['patient'].first_name for line in self.day(user)['lines'] if line['patient']]
        self.assertEqual(names(self.doctor), ['A', 'C'])
        self.assertEqual(names(other), ['D', 'B', 'C'])
        self.assertEqual(names(self.users['secretary']), ['D', 'A', 'B', 'C'])

    def test_free_time_respects_the_lunch_break(self):
        DoctorSchedule.objects.create(doctor=self.doctor, hours={'2': [['09:00', '12:30'], ['14:00', '17:00']]})
        self.appointment(0, 11, 50)
        self.appointment(1, 15)
        free = [(f"{line['time']:%H:%M}", line['detail'], line['url']) for line in self.day()['lines'] if line['state'] == 'free']
        add = reverse('appointments:appointment_add') + '?date=2030-03-06&start='
        self.assertEqual(free, [('12:10', 'Libre 20 min', add + '12:10'), ('14:00', 'Libre 1 h 00', add + '14:00')])

    def test_long_day_is_cut(self):
        for index in range(10):
            self.appointment(index, 13, index * 5)
        day = self.day(self.users['secretary'])
        self.assertEqual((len(day['lines']), day['more']), (navigation.DAY_LINES, True))

    def test_the_day_is_for_care_staff_only(self):
        for role, user in self.users.items():
            self.client.force_login(user)
            self.assertEqual(b'id="my-day"' in self.client.get(reverse('home')).content,
                             role not in ('accountant', 'admin'), role)

    # Connexion
    def test_login_shows_the_clinic_day_without_patient(self):
        ClinicSettings(name='Cabinet Test', opening_time=time(9), closing_time=time(16, 30), closed_weekdays=[4]).save()
        self.appointment(0, 14)
        url = reverse('accounts:login')
        for moment, text, clock in (
                (NOON.replace(hour=7), 'Le cabinet ouvre à 9 h.', False), (NOON, "Cabinet ouvert jusqu'à 16 h 30.", True),
                (NOON.replace(hour=17), 'Le cabinet a fermé à 16 h 30.', True),
                (NOON + timedelta(days=2), "Cabinet fermé aujourd'hui.", True)):
            with patch('django.utils.timezone.now', return_value=moment):
                html = self.client.get(url).content.decode().replace('&#x27;', "'")
            self.assertIn(text, html)
            self.assertIn('Cabinet Test', html)
            self.assertNotIn('Fictif', html)
            self.assertEqual('id="clock-now" style="top: 0%" hidden' not in html, clock, text)
            for value in re.findall(r'style="([^"]+)"', html):
                self.assertRegex(value, r'^(top|bottom): -?[\d.]+%(; bottom: [\d.]+%)?$')

    def test_login_errors_and_return_page(self):
        url = reverse('accounts:login')
        UserProfile.objects.create_user('marie', password='bon-mot-de-passe', user_type='doctor')
        page = self.client.post(url, {'username': 'marie', 'password': 'faux', 'next': '/messaging/'})
        self.assertContains(page, 'role="alert"')
        self.assertContains(page, 'value="marie"')
        self.assertContains(page, 'name="next" value="/messaging/"')
        self.assertNotContains(page, 'faux')
        page = self.client.post(url, {'username': 'marie', 'password': 'bon-mot-de-passe', 'next': '/messaging/'})
        self.assertRedirects(page, '/messaging/')

    def test_pages_without_account(self):
        self.assertRedirects(self.client.get('/'), reverse('accounts:login'))
        self.client.force_login(self.users['admin'])
        self.assertContains(self.client.get(reverse('accounts:signup')), 'id="sidebar"')

    def test_opening_all_day(self):
        ClinicSettings(opening_time=time(0), closing_time=time(23, 59), closed_weekdays=[]).save()
        self.assertEqual(self.client.get(reverse('accounts:login')).status_code, 200)
