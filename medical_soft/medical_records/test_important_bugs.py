"""Un test au moins pour chacun des bugs importants (I1 à I19)."""
import base64
import datetime
import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import UserProfile
from analyses.models import AnalysesTest, MedicalTest
from appointments.models import Appointment
from billing.services import add_payment
from appointments.services import first_free_slot
from billing.models import Invoice
from medical_records.models import ECG, Consultation, MedicalHistory, Medicine, Patient
from orientations.models import OrientationLetter
from prescriptions.models import Prescription

MEDIA = tempfile.mkdtemp()


def picture(image_format, mode='RGB', size=(900, 600)):
    buffer = BytesIO()
    Image.new(mode, size).save(buffer, image_format)
    return buffer.getvalue()


@override_settings(MEDIA_ROOT=MEDIA)
class ImportantBugsTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.doctor = UserProfile.objects.create_user('doc', password='x', user_type='doctor')
        self.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=datetime.date(1980, 1, 1), gender='male')
        self.consultation = Consultation.objects.create(
            patient=self.patient, doctor=self.doctor, status='in_progress')
        self.page = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        self.client.force_login(self.doctor)

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def appointment(self, date, start=datetime.time(10, 0), end=datetime.time(10, 20), **extra):
        return Appointment.objects.create(
            patient=self.patient, date=date, start_time=start, end_time=end, **extra)

    def appointment_data(self, date, start='10:00', **extra):
        return {'patient': self.patient.pk, 'date': date.isoformat(), 'start_time': start, **extra}

    def invoice(self, **extra):
        return Invoice.objects.create(
            consultation=self.consultation, patient=self.patient, total_amount=2000, **extra)

    # I1
    def test_follow_up_is_during_opening_hours_on_an_open_day(self):
        # Un vendredi à 23:30 UTC, soit déjà samedi à Paris.
        night = datetime.datetime(2026, 1, 9, 23, 30, tzinfo=datetime.timezone.utc)
        with patch('django.utils.timezone.now', return_value=night):
            response = self.client.post(self.page, {'action': 'schedule_appointment', 'schedule_after': '1_week'})
        appointment = Appointment.objects.get()
        self.assertEqual(appointment.date, datetime.date(2026, 1, 17))
        self.assertEqual((appointment.start_time, appointment.end_time), (datetime.time(9, 0), datetime.time(9, 20)))
        self.assertIn('17/01/2026 à 09:00', self.messages_of(response))

    def test_free_slot_skips_closed_day_taken_slot_and_full_day(self):
        today = timezone.localdate()
        friday = today + datetime.timedelta(days=(4 - today.weekday()) % 7 + 7)
        saturday = friday + datetime.timedelta(days=1)
        self.appointment(saturday, datetime.time(9, 0), datetime.time(9, 20))
        self.assertEqual(first_free_slot(friday)[:2], (saturday, datetime.time(9, 20)))
        self.appointment(saturday, datetime.time(9, 0), datetime.time(17, 0))
        self.assertEqual(first_free_slot(friday)[:2], (friday + datetime.timedelta(days=2), datetime.time(9, 0)))

    # I2
    def test_overlap_is_saved_with_a_warning(self):
        day = timezone.localdate() + datetime.timedelta(days=5)
        url = reverse('appointments:appointment_add')
        self.assertNotIn('chevauche', self.messages_of(self.client.post(url, self.appointment_data(day))))
        self.assertNotIn('chevauche', self.messages_of(self.client.post(url, self.appointment_data(day, '10:20'))))
        response = self.client.post(url, self.appointment_data(day, '10:10'))
        self.assertIn('chevauche', self.messages_of(response))
        self.assertEqual(Appointment.objects.count(), 3)

    # I3
    def test_past_appointment_can_be_edited_but_not_moved_to_another_past_day(self):
        day = timezone.localdate() - datetime.timedelta(days=5)
        appointment = self.appointment(day)
        url = reverse('appointments:appointment_edit', args=[appointment.pk])
        self.assertEqual(self.client.post(url, self.appointment_data(day, notes='Vu')).status_code, 302)
        appointment.refresh_from_db()
        self.assertEqual(appointment.notes, 'Vu')
        other = day - datetime.timedelta(days=1)
        self.assertEqual(self.client.post(url, self.appointment_data(other)).status_code, 200)
        self.assertEqual(
            self.client.post(reverse('appointments:appointment_add'), self.appointment_data(day)).status_code, 200)

    # I4
    def test_late_appointment_is_accepted(self):
        day = timezone.localdate() + datetime.timedelta(days=5)
        self.client.post(reverse('appointments:appointment_add'), self.appointment_data(day, '23:50'))
        self.assertEqual(Appointment.objects.get().end_time, datetime.time(23, 59, 59))

    # I5
    def test_editing_a_letter_shows_the_saved_history(self):
        MedicalHistory.objects.create(patient=self.patient, allergies='Automatique')
        letter = OrientationLetter.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation, atcds='Texte du médecin')
        form = self.client.get(reverse('orientations:orientation_letter_update', args=[letter.pk])).context['form']
        self.assertEqual(form['atcds'].value(), 'Texte du médecin')

    # I6
    def test_files_are_kept_without_description(self):
        files = [SimpleUploadedFile('a.pdf', b'%PDF-1.4 a'), SimpleUploadedFile('b.pdf', b'%PDF-1.4 b')]
        self.client.post(self.page, {'action': 'upload_files', 'files': files, 'file_descriptions': ['Premier']})
        self.assertEqual(list(self.consultation.files.order_by('pk').values_list('description', flat=True)), ['Premier', ''])
        response = self.client.post(self.page, {'action': 'upload_files'})
        self.assertIn('Aucun fichier', self.messages_of(response))

    # I7
    def test_ecg_notes_are_shown_in_the_form_and_kept(self):
        ECG.objects.create(consultation=self.consultation, notes='Rythme sinusal')
        self.assertContains(self.client.get(self.page), 'rows="3">Rythme sinusal</textarea>')
        self.client.post(self.page, {'action': 'save_ecg'})
        self.assertEqual(ECG.objects.get().notes, 'Rythme sinusal')

    # I8
    def test_special_prescription_opens_the_print_page(self):
        medicine = Medicine.objects.create(Nom='Doliprane')
        url = reverse('prescriptions:create_or_update_special_prescription') + f'?consultation_id={self.consultation.pk}'
        response = self.client.post(url, {
            'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 0, 'form-0-medicine': medicine.pk,
            'form-0-medicine_search': 'Doliprane', 'form-0-dosage': '1', 'form-0-form': 'comprime',
            'form-0-frequency': 'jour', 'form-0-quantity': '3mois', 'form-0-instructions': ''})
        prescription = Prescription.objects.get()
        self.assertRedirects(response, reverse('prescriptions:print_prescription_html', args=[prescription.pk]))

    # I9
    def test_invalid_payments_change_nothing(self):
        invoice = self.invoice()
        add_payment(invoice, 500, 'cash', self.doctor)
        url = reverse('billing:invoice_detail', args=[invoice.pk])
        for amount in ('', 'abc', 'NaN', '0', '-1', '1.234', '1e30', '1501'):
            for data in ({'action': 'pay', 'amount': amount, 'method': 'cash'},
                         {'action': 'discount', 'discount_amount': amount, 'reason': 'x'}):
                if data['action'] == 'discount' and amount == '0':
                    continue  # retirer la remise est permis
                self.assertEqual(self.client.post(url, data).status_code, 302)
                invoice.refresh_from_db()
                self.assertEqual((invoice.amount_paid, invoice.discount_amount), (500, 0), data)
        self.assertEqual(invoice.payments.count(), 1)

    def test_valid_payments_update_the_status(self):
        invoice = self.invoice()
        url = reverse('billing:invoice_detail', args=[invoice.pk])
        for data, status in (({'action': 'pay', 'amount': '500,50', 'method': 'cash'}, 'partially_paid'),
                             ({'action': 'discount', 'discount_amount': '500', 'reason': 'Famille'}, 'partially_paid'),
                             ({'action': 'pay', 'amount': '999.50', 'method': 'card'}, 'paid')):
            self.client.post(url, data)
            invoice.refresh_from_db()
            self.assertEqual(invoice.status, status)

    def test_a_note_does_not_reopen_a_cancelled_invoice(self):
        invoice = self.invoice(status='cancelled')
        self.client.post(reverse('billing:invoice_detail', args=[invoice.pk]), {'action': 'notes', 'notes': 'Erreur'})
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.notes), ('cancelled', 'Erreur'))

    # I10
    def test_unknown_statuses_are_refused(self):
        invoice = self.invoice()
        self.client.post(reverse('billing:invoice_detail', args=[invoice.pk]), {'action': 'nimporte', 'status': 'paid'})
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, 'pending')
        appointment = self.appointment(timezone.localdate())
        for status, expected in (('nimporte', 'scheduled'), ('missed', 'missed')):
            self.client.post(reverse('appointments:appointment_status_update', args=[appointment.pk, status]))
            appointment.refresh_from_db()
            self.assertEqual(appointment.status, expected)

    # I11
    def test_unpaid_list_shows_only_unpaid_invoices_once(self):
        ids = {}
        for status in ('pending', 'partially_paid', 'paid', 'cancelled'):
            consultation = Consultation.objects.create(patient=self.patient, doctor=self.doctor, status='completed')
            invoice = Invoice.objects.create(
                consultation=consultation, patient=self.patient, total_amount=1000, status=status)
            ids[status] = invoice.pk
        Invoice.objects.filter(pk=ids['pending']).update(invoice_date=datetime.date(2025, 1, 1))
        response = self.client.get(reverse('billing:unpaid_invoice_list'))
        for status, pk in ids.items():
            self.assertContains(
                response, reverse('billing:invoice_detail', args=[pk]),
                count=1 if status in ('pending', 'partially_paid') else 0)

    # I12
    def test_patient_invoice_page(self):
        url = reverse('billing:patient_invoice_list', args=[self.patient.pk])
        self.assertContains(self.client.get(url), 'Aucune facture pour ce patient.')
        invoice = self.invoice()
        self.assertContains(self.client.get(url), reverse('billing:invoice_detail', args=[invoice.pk]))
        self.assertContains(self.client.get(reverse('billing:invoice_detail', args=[invoice.pk])), url)

    # I13
    def save_patient(self, **extra):
        response = self.client.post(reverse('medical_records:patient_edit', args=[self.patient.pk]), {
            'first_name': 'Test', 'last_name': 'Fictif', 'date_of_birth': '1980-01-01', 'gender': 'male', **extra})
        self.assertEqual(response.status_code, 302)
        self.patient.refresh_from_db()
        return self.patient.profile_image

    def test_photos_are_resized_in_their_own_format(self):
        for name, image_format, mode, extension in (
                ('a.png', 'PNG', 'RGBA', '.png'), ('b.png', 'PNG', 'RGB', '.png'),
                ('c.jpeg', 'JPEG', 'RGB', '.jpg'), ('d.webp', 'WEBP', 'RGBA', '.jpg')):
            upload = SimpleUploadedFile(name, picture(image_format, mode), f'image/{image_format.lower()}')
            photo = self.save_patient(profile_image=upload)
            with Image.open(photo.path) as image:
                self.assertEqual(image.size, (300, 200), name)
                self.assertEqual(image.format, 'PNG' if extension == '.png' else 'JPEG', name)
                if name == 'a.png':
                    self.assertEqual(image.mode, 'RGBA')
            self.assertTrue(photo.name.endswith(extension), photo.name)

    def test_saving_without_new_photo_keeps_the_current_one(self):
        captured = 'data:image/jpeg;base64,' + base64.b64encode(picture('JPEG')).decode()
        name = self.save_patient(captured_image_data=captured).name
        self.assertTrue(name)
        self.assertEqual(self.save_patient().name, name)
        # Une nouvelle capture remplace la photo existante.
        self.assertNotEqual(self.save_patient(captured_image_data=captured).name, name)
        self.assertFalse(self.save_patient(**{'profile_image-clear': 'on'}))

    # I14
    def test_invalid_week_shows_the_current_one(self):
        for week in ('abc', '', '99999999999'):
            response = self.client.get(reverse('appointments:appointment_list'), {'week': week})
            self.assertEqual(response.context['week_offset'], 0, week)
        self.assertEqual(self.client.get(reverse('appointments:appointment_list'), {'week': '-2'}).context['week_offset'], -2)

    # I15
    def test_advice_matches_the_level(self):
        url = reverse('riskcalculation:calculate_score2', args=[self.consultation.pk])
        for risk, level in ((8, 'Très élevé'), (3, 'Élevé'), (1, 'Faible à modéré')):
            with patch('riskcalculation.views.calculate_score2', return_value=risk):
                response = self.client.post(url, {
                    'age': 45, 'sex': 'male', 'sbp': 130, 'total_cholesterol': 5, 'hdl': 1.3, 'region': 'low'})
            self.assertEqual(response.context['outcome']['level'], level)
            self.assertTrue(response.context['outcome']['considerations'][0].startswith(f'Risque {level.lower()} :'))

    # I17
    def test_doctor_with_records_cannot_be_deleted(self):
        admin = UserProfile.objects.create_superuser('admin', password='x')
        unused = UserProfile.objects.create_user('unused', password='x', user_type='doctor')
        only_analyses = UserProfile.objects.create_user('ana', password='x', user_type='doctor')
        AnalysesTest.objects.create(doctor=only_analyses, patient=self.patient, consultation=self.consultation)
        only_letters = UserProfile.objects.create_user('let', password='x', user_type='doctor')
        OrientationLetter.objects.create(doctor=only_letters, patient=self.patient, consultation=self.consultation)
        self.client.force_login(admin)
        for user in (self.doctor, only_analyses, only_letters):
            response = self.client.post(reverse('accounts:profile_delete', args=[user.pk]))
            self.assertIn('suppression impossible', self.messages_of(response))
            self.assertTrue(UserProfile.objects.filter(pk=user.pk).exists())
        self.assertTrue(Consultation.objects.exists())
        self.client.post(reverse('accounts:profile_delete', args=[unused.pk]))
        self.assertFalse(UserProfile.objects.filter(pk=unused.pk).exists())

    # I18
    def test_score2_never_preselects_a_sex_for_other(self):
        Patient.objects.filter(pk=self.patient.pk).update(gender='other')
        for name in ('calculate_score2', 'calculate_score2_diabetes'):
            response = self.client.get(reverse(f'riskcalculation:{name}', args=[self.consultation.pk]))
            self.assertContains(response, 'Choisir')
            self.assertNotContains(response, 'value="male" selected')

    # I19
    def test_priority_analyses_come_first(self):
        MedicalTest.objects.create(name_fr='A')
        MedicalTest.objects.create(name_fr='Z', en_premier=True)
        response = self.client.get(reverse('analyses:analyses_test_create', args=[self.consultation.pk]))
        self.assertEqual([test.name_fr for test in response.context['groups'][0][1]], ['Z', 'A'])
