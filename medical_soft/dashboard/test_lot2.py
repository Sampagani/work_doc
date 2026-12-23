"""Lot 2 : accueil, réglages du cabinet, recherche, agenda, impressions, langue."""
import re
import shutil
import tempfile
from datetime import date, time, timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import UserProfile
from analyses.models import AnalysesTest, MedicalTest, MedicalTestResult
from analyses.services import mark_read, save_results
from appointments.models import Appointment
from appointments.services import end_time_for, first_free_slot
from billing.models import Invoice
from config.views import patient_file
from dashboard.models import ClinicSettings
from medical_records.models import Consultation, Medicine, Patient, WaitingList
from orientations.models import MedicalCertificate, OrientationLetter

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class Lot2Tests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        create = UserProfile.objects.create_user
        cls.users = {role: create(role, user_type=role) for role in (
            'doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        cls.users['admin'] = create('admin', is_staff=True)
        cls.doctor = cls.users['doctor']
        cls.patient = cls.make_patient('Zoé', 'Fictif', phone_number='0550123456')
        cls.consultation = Consultation.objects.create(
            patient=cls.patient, doctor=cls.doctor, status='in_progress', chief_complaint='Toux', diagnosis='Rhume')

    @staticmethod
    def make_patient(first, last, born=date(1970, 1, 1), **fields):
        return Patient.objects.create(
            first_name=first, last_name=last, date_of_birth=born, gender=fields.pop('gender', 'female'), **fields)

    def setUp(self):
        self.client.force_login(self.doctor)

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def clinic(self, **fields):
        clinic = ClinicSettings.load()
        for name, value in fields.items():
            setattr(clinic, name, value)
        clinic.full_clean()
        clinic.save()
        return clinic

    # Accueil
    def test_home_shows_the_blocks_of_each_role(self):
        expected = {
            'doctor': {'revenue', 'appointments', 'waiting', 'open', 'treatments', 'vaccines', 'results', 'unpaid'},
            'replacement': {'appointments', 'waiting', 'open', 'treatments', 'vaccines', 'results', 'unpaid'},
            'nurse': {'appointments', 'waiting', 'open', 'treatments', 'vaccines', 'results'},
            'secretary': {'appointments', 'waiting', 'open', 'treatments', 'vaccines', 'unpaid'},
            'accountant': {'revenue', 'unpaid'},
            'admin': {'admin', 'backup'},
        }
        for role, blocks in expected.items():
            self.client.force_login(self.users[role])
            page = self.client.get(reverse('home')).content.decode()
            self.assertEqual(set(re.findall(r'id="home-(\w+)"', page)), blocks, role)

    def test_home_shows_the_real_content(self):
        today = timezone.localdate()
        for start, status, day in ((9, 'scheduled', today), (10, 'cancelled', today),
                                   (11, 'scheduled', today + timedelta(days=1))):
            Appointment.objects.create(
                patient=self.patient, date=day, start_time=time(start), end_time=time(start, 20), status=status)
        WaitingList.objects.create(patient=self.patient)
        order = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.consultation)
        test = MedicalTest.objects.create(name_fr='Glycémie')
        result = MedicalTestResult.objects.create(analyses_test=order, medical_test=test)
        Invoice.objects.create(
            consultation=self.consultation, patient=self.patient, total_amount=1000, amount_paid=300, discount_amount=100)

        context = self.client.get(reverse('home')).context
        self.assertEqual([a.start_time for a in context['today_appointments']], [time(9)])
        self.assertEqual(len(context['waiting_entries']), 1)
        self.assertEqual(list(context['open_consultations']), [self.consultation])
        self.assertEqual((context['unpaid_count'], context['unpaid_total']), (1, 600))
        self.assertEqual(list(context['results']), [])  # demandé, sans résultat

        save_results(order, {result.pk: '1,02'})
        self.assertEqual(list(self.client.get(reverse('home')).context['results']), [order])
        # Un résultat reste sur l'accueil jusqu'à sa lecture, même après 7 jours.
        AnalysesTest.objects.update(received_at=timezone.now() - timedelta(days=30))
        self.assertEqual(list(self.client.get(reverse('home')).context['results']), [order])
        mark_read(AnalysesTest.objects.get(), self.doctor)
        self.assertEqual(list(self.client.get(reverse('home')).context['results']), [])

    # Liste des patients
    def test_filters_and_counters_cover_all_patients(self):
        now = timezone.now()
        for index in range(20):
            patient = self.make_patient(f'Vieux{index}', 'Dossier')
            visit = Consultation.objects.create(patient=patient, doctor=self.doctor, status='completed')
            Consultation.objects.filter(pk=visit.pk).update(started_at=now - timedelta(days=100))
        WaitingList.objects.create(patient=self.make_patient('Neuf', 'Dossier'))
        archived = self.make_patient('Ancien', 'Archivé', archived_at=now)
        url = reverse('medical_records:patient_list')
        counts = self.client.get(url).context['counts']
        self.assertEqual(counts, {'all': 22, 'recent': 1, 'overdue': 20, 'waiting': 1, 'new': 1})
        for name in ('recent', 'overdue', 'waiting', 'new'):
            page = self.client.get(url, {'f': name}).context['page_obj']
            self.assertEqual(page.paginator.count, counts[name], name)
        second = self.client.get(url, {'f': 'overdue', 'page': 2})
        self.assertEqual(len(second.context['page_obj']), 5)
        self.assertContains(second, '?page=1&f=overdue')
        self.assertEqual(self.client.get(url, {'f': 'inconnu'}).context['active_filter'], 'all')
        self.assertEqual(
            list(self.client.get(url, {'archived': '1', 'f': 'new'}).context['page_obj']), [archived])

    def test_search_by_name_phone_birth_date_and_number(self):
        other = self.make_patient('Zoé', 'Autre', born=date(1985, 3, 12))
        url = reverse('medical_records:patient_list')

        def found(text):
            return set(self.client.get(url, {'q': text}).context['page_obj'] or [])
        self.assertEqual(found('Zoé'), {self.patient, other})
        self.assertEqual(found('Zoé Fictif'), {self.patient})
        self.assertEqual(found('fictif zoé'), {self.patient})
        self.assertEqual(found('0550123'), {self.patient})
        for text in ('12/03/1985', '1985-03-12', 'autre 12/03/1985', f'n°{other.pk}', f'N° {other.pk}', f'#{other.pk}'):
            self.assertEqual(found(text), {other}, text)
        self.assertIn(other, found(str(other.pk)))
        for text in ('12/03/1986', '99/99/9999', '9' * 30, '#' + '9' * 18, '%', '²'):
            self.assertEqual(found(text), set(), text)

    def test_search_is_on_every_page_for_care_staff(self):
        for role in ('doctor', 'nurse', 'secretary', 'accountant'):
            self.client.force_login(self.users[role])
            for name in ('home', 'billing:invoice_list', 'messaging:inbox'):
                self.assertEqual(b'id="global-search"' in self.client.get(reverse(name)).content, role != 'accountant')
        self.client.force_login(self.doctor)
        answer = self.client.get(reverse('appointments:search_patients'), {'q': '01/01/1970'}).json()
        self.assertEqual(answer, [{
            'id': self.patient.pk, 'name': 'Zoé Fictif',
            'detail': f'né(e) le 01/01/1970 · dossier n° {self.patient.pk}',
            'url': reverse('medical_records:patient_detail', args=[self.patient.pk])}])

    # Nouveau patient
    def add_patient(self, **fields):
        return self.client.post(reverse('medical_records:patient_add'), {
            'first_name': 'Zoé', 'last_name': 'Fictif', 'date_of_birth': '1970-01-01', 'gender': 'female', **fields})

    def test_existing_patient_is_reported_before_saving(self):
        for names in ({}, {'first_name': 'ZOE', 'last_name': 'fictif'}, {'first_name': 'Fictif', 'last_name': 'Zoé'}):
            response = self.add_patient(**names)
            self.assertContains(response, 'Ce patient existe peut-être déjà')
            self.assertContains(response, reverse('medical_records:patient_detail', args=[self.patient.pk]))
            self.assertContains(response, 'value="1970-01-01"')  # la saisie est gardée
        self.assertEqual(Patient.objects.count(), 1)
        self.assertEqual(self.add_patient(confirm_duplicate='1').status_code, 302)
        self.assertEqual(Patient.objects.count(), 2)
        self.assertEqual(self.add_patient(date_of_birth='1970-01-02').status_code, 302)
        self.assertEqual(self.add_patient(first_name='Léa').status_code, 302)
        self.assertEqual(Patient.objects.count(), 4)

    def test_save_and_consult_or_wait(self):
        page = self.client.get(reverse('medical_records:patient_add'))
        self.assertContains(page, 'Enregistrer et consulter')
        self.assertContains(page, 'Enregistrer et mettre en attente')
        response = self.add_patient(first_name='Un', next_action='consultation')
        visit = Consultation.objects.get(patient__first_name='Un')
        self.assertRedirects(response, reverse('medical_records:consultation_page', args=[visit.pk]))
        self.add_patient(first_name='Deux', next_action='waiting')
        self.assertTrue(WaitingList.objects.filter(patient__first_name='Deux').exists())
        self.client.force_login(self.users['secretary'])
        page = self.client.get(reverse('medical_records:patient_add'))
        self.assertNotContains(page, 'Enregistrer et consulter')
        self.assertContains(page, 'Enregistrer et mettre en attente')
        self.add_patient(first_name='Trois', next_action='consultation')
        self.assertFalse(Consultation.objects.filter(patient__first_name='Trois').exists())

    def test_patient_page_lists_the_visits(self):
        response = self.client.get(reverse('medical_records:patient_detail', args=[self.patient.pk]))
        self.assertEqual(list(response.context['consultations']), [self.consultation])
        for text in ('Toux', 'Rhume', reverse('medical_records:consultation_page', args=[self.consultation.pk])):
            self.assertContains(response, text)

    # Réglages et agenda
    def settings_data(self, **fields):
        return {'name': 'Cabinet Test', 'address': '1 rue Fictive', 'phone': '021 00 00 00', 'opening_time': '08:30',
                'closing_time': '12:00', 'closed_weekdays': ['5', '6'], 'first_weekday': '0',
                'appointment_minutes': '30', 'paper_format': 'A5', **fields}

    def test_only_the_admin_opens_the_settings(self):
        url = reverse('dashboard:clinic_settings')
        for role, user in self.users.items():
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 200 if role == 'admin' else 403, role)
            if role != 'admin':
                self.assertEqual(self.client.post(url, self.settings_data()).status_code, 403)
                self.assertNotContains(self.client.get(reverse('home')), url)
        self.assertFalse(ClinicSettings.objects.exists())

    def test_settings_drive_the_agenda_and_the_slots(self):
        self.client.force_login(self.users['admin'])
        self.assertEqual(self.client.post(reverse('dashboard:clinic_settings'), self.settings_data()).status_code, 302)
        self.assertEqual(end_time_for(time(9)), time(9, 30))
        today = timezone.localdate()
        saturday = today + timedelta(days=(5 - today.weekday()) % 7 + 7)
        self.assertEqual(first_free_slot(saturday), (saturday + timedelta(days=2), time(8, 30), time(9)))
        self.client.force_login(self.doctor)
        page = self.client.get(reverse('appointments:appointment_list'))
        self.assertEqual([day.weekday() for day in page.context['days_of_week']], [0, 1, 2, 3, 4])
        self.assertContains(page, 'Cabinet Test')

    def test_agenda_keeps_a_closed_day_that_has_an_appointment(self):
        url = reverse('appointments:appointment_list')
        days = self.client.get(url).context['days_of_week']
        self.assertEqual([day.weekday() for day in days], [5, 6, 0, 1, 2, 3])
        friday = days[0] + timedelta(days=6)
        Appointment.objects.create(patient=self.patient, date=friday, start_time=time(14), end_time=time(14, 20))
        page = self.client.get(url)
        self.assertEqual(page.context['days_of_week'][-1], friday)
        self.assertContains(page, '14:00')

    def test_impossible_settings_are_refused(self):
        self.client.force_login(self.users['admin'])
        for fields in ({'closed_weekdays': list('0123456')}, {'closing_time': '08:30'}, {'closing_time': '08:45'},
                       {'appointment_minutes': '0'}, {'appointment_minutes': '999'}, {'closed_weekdays': ['9']}):
            response = self.client.post(reverse('dashboard:clinic_settings'), self.settings_data(**fields))
            self.assertEqual(response.status_code, 200, fields)
        self.assertFalse(ClinicSettings.objects.exists())

    def test_appointment_duration_applies_to_new_times_only(self):
        self.clinic(appointment_minutes=30)
        day = timezone.localdate() + timedelta(days=2)
        old = Appointment.objects.create(patient=self.patient, date=day, start_time=time(10), end_time=time(10, 20))
        url = reverse('appointments:appointment_edit', args=[old.pk])
        self.assertContains(self.client.get(url), f'value="{day:%Y-%m-%d}"')
        data = {'patient': self.patient.pk, 'date': day, 'start_time': '10:00', 'notes': 'Vu'}
        self.client.post(url, data)
        old.refresh_from_db()
        self.assertEqual((old.notes, old.end_time), ('Vu', time(10, 20)))
        self.client.post(url, {**data, 'start_time': '11:00'})
        old.refresh_from_db()
        self.assertEqual(old.end_time, time(11, 30))

    def test_appointment_outside_opening_hours_is_reported(self):
        day = timezone.localdate() + timedelta(days=1)
        while day.weekday() == 4:
            day += timedelta(days=1)
        data = {'patient': self.patient.pk, 'date': day, 'start_time': '10:00'}
        url = reverse('appointments:appointment_add')
        self.assertNotIn('horaires', self.messages_of(self.client.post(url, data)))
        self.client.get(reverse('home'))
        self.assertIn('horaires', self.messages_of(self.client.post(url, {**data, 'start_time': '20:00'})))

    # Impressions
    def test_analyses_print_uses_the_french_name(self):
        order = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.consultation)
        for fields in ({'name_fr': 'Glycémie'}, {'name_fr': 'Urée', 'name_en': 'Blood urea'}):
            MedicalTestResult.objects.create(analyses_test=order, medical_test=MedicalTest.objects.create(**fields))
        page = self.client.get(reverse('analyses:print_analyses_test', args=[order.pk]))
        self.assertContains(page, 'Glycémie')
        self.assertContains(page, 'Urée')
        self.assertNotContains(page, 'None')
        self.assertNotContains(page, 'Blood urea')

    def certificate(self, kind, **fields):
        item = MedicalCertificate.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation, certificate_type=kind, **fields)
        return self.client.get(reverse('orientations:medical_certificate_print', args=[item.pk]))

    def test_letter_and_certificates(self):
        letter = OrientationLetter.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation, patient_age=50)
        self.assertContains(
            self.client.get(reverse('orientations:orientation_letter_print', args=[letter.pk])),
            f'{letter.referral_date:%d/%m/%Y}')
        page = self.certificate(
            'chronic_illness', chronic_illness_pathology='Asthme', chronic_illness_treatments='Salbutamol')
        for text in ('présente', 'Asthme', 'Salbutamol'):
            self.assertContains(page, text)
        self.assertNotContains(page, 'présent(e)')
        self.assertContains(self.certificate(
            'sick_leave', sick_leave_start_date=date(2026, 1, 5), sick_leave_end_date=date(2026, 1, 7)),
            '3 jour(s) à partir du 05/01/2026')
        self.assertContains(
            self.certificate('return_work', sick_leave_start_date=date(2026, 1, 8)),
            'reprendre le travail à partir du 08/01/2026')

    def test_header_is_printed_only_when_asked(self):
        self.clinic(name='Cabinet Imprimé', address='1 rue Fictive')
        self.assertNotContains(self.certificate('good_heart'), 'Cabinet Imprimé')
        self.clinic(print_header=True)
        for kind, _ in MedicalCertificate.CERTIFICATE_TYPE_CHOICES:
            self.assertContains(self.certificate(kind), 'Cabinet Imprimé')

    def test_logo_is_sent_and_refused_when_not_an_image(self):
        self.client.force_login(self.users['admin'])
        url = reverse('dashboard:clinic_settings')
        bad = SimpleUploadedFile('logo.png', b'<script>', content_type='image/png')
        self.assertEqual(self.client.post(url, self.settings_data(logo=bad)).status_code, 200)
        buffer = BytesIO()
        Image.new('RGB', (4, 4)).save(buffer, 'PNG')
        good = SimpleUploadedFile('logo.png', buffer.getvalue(), content_type='image/png')
        self.assertEqual(self.client.post(url, self.settings_data(logo=good)).status_code, 302)
        request = RequestFactory().get('/')
        request.user = self.users['accountant']
        response = patient_file(request, ClinicSettings.load().logo.name, document_root=MEDIA)
        self.assertEqual(response.status_code, 200)
        b''.join(response.streaming_content)

    # Catalogues
    def test_medicine_delete_page_names_the_medicine(self):
        medicine = Medicine.objects.create(Nom='FICTIVOL')
        page = self.client.get(reverse('dashboard:medicine_delete', args=[medicine.pk]))
        self.assertContains(page, 'Supprimer un médicament')
        self.assertContains(page, 'FICTIVOL')

    def test_analysis_can_be_edited(self):
        test = MedicalTest.objects.create(name_fr='Glicémie')
        url = reverse('dashboard:medicaltest_update', args=[test.pk])
        self.assertContains(self.client.get(reverse('dashboard:medicaltest_list')), url)
        self.assertContains(self.client.get(url), 'Glicémie')
        self.client.post(url, {'name_fr': 'Glycémie', 'normal_range': '0,7 - 1,1'})
        test.refresh_from_db()
        self.assertEqual((test.name_fr, test.normal_range), ('Glycémie', '0,7 - 1,1'))

    # Sans Internet
    def test_no_page_loads_a_file_from_the_internet(self):
        folders = [Path(settings.BASE_DIR) / 'templates', *Path(settings.BASE_DIR).glob('*/templates')]
        loads = re.compile(r'(?:src|href)\s*=\s*["\'](?:https?:)?//|\{% bootstrap_(?:css|javascript)')
        found = [str(path) for folder in folders for path in folder.rglob('*.html')
                 if loads.search(path.read_text(encoding='utf-8'))]
        self.assertEqual(found, [])
