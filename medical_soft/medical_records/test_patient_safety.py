"""Lot 1 : allergies, constantes, fichiers, archivage et annulation d'ordonnance."""
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from appointments.models import Appointment
from medical_records.allergies import find_conflicts
from medical_records.models import (
    Allergy, Consultation, ConsultationFile, ECG, MedicalHistory, Medicine, Patient, VitalThreshold, WaitingList)
from prescriptions.models import Prescription, PrescriptionItem

PDF = b'%PDF-1.4 test'
PNG = b'\x89PNG\r\n\x1a\n test'
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class SafetyTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.doctor = UserProfile.objects.create_user('doc', password='x', user_type='doctor')
        self.secretary = UserProfile.objects.create_user('sec', password='x', user_type='secretary')
        self.admin = UserProfile.objects.create_user('adm', password='x', user_type='doctor', is_staff=True)
        self.patient = Patient.objects.create(
            first_name='Zoé', last_name='Fictif', date_of_birth=date(1970, 1, 1), gender='female')
        self.consultation = Consultation.objects.create(
            patient=self.patient, doctor=self.doctor, status='in_progress')
        self.page = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        self.client.force_login(self.doctor)

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def url(self, name, *args):
        return reverse(f'medical_records:{name}', args=args or [self.patient.pk])

    # Allergies et bandeau
    def test_allergy_is_added_and_shown_on_every_patient_page(self):
        self.client.post(self.url('allergy_add'), {
            'substance': 'Pénicilline', 'reaction': 'Œdème', 'severity': 'severe'})
        self.assertEqual(Allergy.objects.get().created_by, self.doctor)
        k = self.consultation.pk
        for url in (self.url('patient_detail'), self.url('patient_edit'), self.page,
                    self.url('consultation_history', k), self.url('patient_report'),
                    reverse('prescriptions:create_prescription') + f'?consultation_id={k}',
                    reverse('prescriptions:special_prescription_form') + f'?consultation_id={k}',
                    reverse('prescriptions:prescription_list', args=[k]),
                    reverse('analyses:analyses_test_create', args=[k]),
                    reverse('orientations:orientation_letter_create', args=[k])):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'ALLERGIES de Zoé Fictif')
                self.assertContains(response, 'Pénicilline, Œdème (grave)')

    def test_banner_tells_unknown_from_none(self):
        detail = self.url('patient_detail')
        self.assertContains(self.client.get(detail), 'allergies non renseignées')
        self.client.post(self.url('declare_no_allergies'))
        self.assertContains(self.client.get(detail), 'Zoé Fictif : aucune allergie connue')
        self.client.post(self.url('allergy_add'), {'substance': 'Iode', 'severity': 'unknown'})
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.no_known_allergies)
        self.client.post(self.url('declare_no_allergies'))
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.no_known_allergies)

    def test_old_free_text_is_still_shown(self):
        history = MedicalHistory.objects.create(
            patient=self.patient, allergies='Aspirine', past_illnesses='Hépatite')
        response = self.client.get(self.page)
        self.assertContains(response, 'ALLERGIES de')
        self.assertContains(response, 'Antécédents : Hépatite')
        history.allergies, history.serious_conditions = 'Aucune', 'Insuffisance cardiaque'
        history.save()
        response = self.client.get(self.page)
        self.assertNotContains(response, 'ALLERGIES de')
        self.assertContains(response, 'aucune allergie connue')
        self.assertContains(response, 'Insuffisance cardiaque')

    def test_removed_allergy_stays_in_history(self):
        allergy = Allergy.objects.create(patient=self.patient, substance='Iode')
        self.client.post(self.url('allergy_delete', allergy.pk))
        self.assertFalse(Allergy.objects.exists())
        self.assertEqual(Allergy.history.filter(substance='Iode', history_type='-').count(), 1)

    def test_new_patient_with_allergies(self):
        data = {'first_name': 'Neuf', 'last_name': 'Fictif', 'date_of_birth': '1990-01-01', 'gender': 'male',
                'allergy-TOTAL_FORMS': '3', 'allergy-INITIAL_FORMS': '0',
                'allergy-0-substance': 'Latex', 'allergy-0-severity': 'mild',
                'allergy-1-severity': 'unknown', 'allergy-2-severity': 'unknown'}
        self.client.post(reverse('medical_records:patient_add'), data)
        self.assertEqual([a.substance for a in Patient.objects.get(first_name='Neuf').allergy_list.all()], ['Latex'])
        data.update({'first_name': 'Autre', 'allergy-1-reaction': 'Urticaire'})  # réaction sans substance
        self.client.post(reverse('medical_records:patient_add'), data)
        self.assertFalse(Patient.objects.filter(first_name='Autre').exists())

    def test_matching(self):
        def medicine(nom, dci='', classe=''):
            return Medicine(Nom=nom, Dci=dci, Classe_pharmacologique=classe)
        cases = [
            ('Amoxicilline', medicine('CLAMOXYL', 'AMOXICILLINE'), True),
            ('clamoxyl', medicine('CLAMOXYL 500', 'AMOXICILLINE'), True),
            ('Pénicilline', medicine('EXTENCILLINE', 'Benzylpénicilline'), True),
            ('Pénicillines', medicine('CLAMOXYL', 'AMOXICILLINE', 'PENICILLINE A'), True),
            ('Allergie à la pénicilline (urticaire)', medicine('ORACILLINE', 'PENICILLINE V'), True),
            ('Acide clavulanique', medicine('ASPEGIC', 'ACIDE ACETYLSALICYLIQUE'), False),
            ('Iode', medicine('CORDARONE', 'AMIODARONE'), False),
            ('Aspirine', medicine('DOLIPRANE', 'PARACETAMOL'), False),
        ]
        for substance, drug, expected in cases:
            with self.subTest(substance=substance, medicine=drug.Nom):
                Allergy.objects.all().delete()
                Allergy.objects.create(patient=self.patient, substance=substance)
                self.assertEqual(bool(find_conflicts(self.patient, [drug])), expected)

    # Ordonnances
    def prescribe(self, *medicines, name='create_prescription', **extra):
        data = {'form-TOTAL_FORMS': len(medicines), 'form-INITIAL_FORMS': 0, **extra}
        for i, medicine in enumerate(medicines):
            data.update({f'form-{i}-medicine': medicine.pk, f'form-{i}-dosage': '1', f'form-{i}-form': 'comprime',
                         f'form-{i}-frequency': 'jour', f'form-{i}-quantity': '1mois'})
        return self.client.post(
            reverse(f'prescriptions:{name}') + f'?consultation_id={self.consultation.pk}', data)

    def test_prescription_is_blocked_until_confirmed(self):
        Allergy.objects.create(patient=self.patient, substance='Amoxicilline')
        MedicalHistory.objects.create(patient=self.patient, allergies='Codéine')
        amox = Medicine.objects.create(Nom='CLAMOXYL', Dci='AMOXICILLINE')
        codeine = Medicine.objects.create(Nom='CODOLIPRANE', Dci='PARACETAMOL CODEINE')
        for name in ('create_prescription', 'create_or_update_special_prescription'):
            with self.subTest(view=name):
                Prescription.objects.all().delete()
                response = self.prescribe(amox, name=name)
                self.assertContains(response, 'ordonnance bloquée')
                self.assertContains(response, 'value="CLAMOXYL"')  # le médicament reste affiché
                self.assertFalse(Prescription.objects.exists())
                pairs = response.context['allergy_alert']['pairs']
                # Un second médicament ajouté après la confirmation redemande une confirmation.
                self.assertContains(
                    self.prescribe(amox, codeine, name=name, confirmed_allergy=pairs), 'ordonnance bloquée')
                self.assertFalse(Prescription.objects.exists())
                self.prescribe(amox, name=name, confirmed_allergy=pairs)
                self.assertIn('CLAMOXYL (allergie : Amoxicilline)', Prescription.objects.get().allergy_confirmation)

    def test_prescription_without_allergy_is_not_blocked(self):
        Allergy.objects.create(patient=self.patient, substance='Amoxicilline')
        self.prescribe(Medicine.objects.create(Nom='DOLIPRANE', Dci='PARACETAMOL'))
        self.assertEqual(Prescription.objects.get().allergy_confirmation, '')

    def test_cancel_keeps_the_prescription_but_stops_printing_and_reuse(self):
        prescription = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation, type=True)
        PrescriptionItem.objects.create(
            prescription=prescription, medicine=Medicine.objects.create(Nom='ERREUR', Dci='x'))
        url = reverse('prescriptions:prescription_cancel', args=[prescription.pk])
        self.client.post(url, {'reason': ' '})
        prescription.refresh_from_db()
        self.assertIsNone(prescription.cancelled_at)
        self.client.post(url, {'reason': 'Mauvais dosage'})
        prescription.refresh_from_db()
        self.assertEqual((prescription.cancelled_by, prescription.cancel_reason), (self.doctor, 'Mauvais dosage'))
        listing = self.client.get(reverse('prescriptions:prescription_list', args=[self.consultation.pk]))
        self.assertContains(listing, 'Mauvais dosage')
        printing = self.client.get(reverse('prescriptions:print_prescription_html', args=[prescription.pk]))
        self.assertRedirects(printing, reverse('prescriptions:prescription_detail', args=[prescription.pk]))
        form = self.client.get(reverse('prescriptions:special_prescription_form')
                               + f'?consultation_id={self.consultation.pk}')
        self.assertNotContains(form, 'ERREUR')
        # Une nouvelle ordonnance ne réécrit pas celle qui est annulée.
        self.prescribe(Medicine.objects.create(Nom='BON', Dci='y'), name='create_or_update_special_prescription')
        self.assertEqual(Prescription.objects.count(), 2)

    def test_another_doctor_cannot_cancel(self):
        other = UserProfile.objects.create_user('doc2', password='x', user_type='doctor')
        prescription = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation)
        self.client.force_login(other)
        self.client.post(reverse('prescriptions:prescription_cancel', args=[prescription.pk]), {'reason': 'x'})
        prescription.refresh_from_db()
        self.assertIsNone(prescription.cancelled_at)

    # Constantes
    def vitals(self, **values):
        response = self.client.post(self.page, {'action': 'save_vitals', **values})
        self.consultation.refresh_from_db()
        return response

    def test_impossible_vitals_are_refused(self):
        for values in ({'blood_pressure': '12/8'}, {'blood_pressure': '80/120'}, {'blood_pressure': '1200/80'},
                       {'blood_pressure': 'haute'}, {'temperature': '370'}, {'temperature': '3.7'},
                       {'temperature': 'nan'}, {'heart_rate': '0'}, {'heart_rate': '700'}, {'weight': '7000'},
                       {'weight': '-5'}):
            with self.subTest(values=values):
                response = self.vitals(**values)
                self.assertTrue(response.context['vitals_form'].errors)
                self.assertContains(response, f'value="{list(values.values())[0]}"')  # la saisie reste affichée
                self.assertFalse(self.consultation.blood_pressure or self.consultation.temperature
                                 or self.consultation.heart_rate or self.consultation.weight)

    def test_usual_writings_are_accepted(self):
        self.vitals(blood_pressure='130 / 85 mmHg', temperature='37,5 °C', heart_rate='72', weight='70,5 kg')
        k = self.consultation
        self.assertEqual((k.blood_pressure, k.temperature, k.heart_rate, k.weight), ('130/85', '37.5', 72, '70.5'))
        self.vitals(blood_pressure='')  # le navigateur envoie toujours le champ, même vide
        self.assertFalse(self.consultation.blood_pressure)

    def test_abnormal_vitals_are_flagged_with_the_doctor_s_thresholds(self):
        self.vitals(blood_pressure='150/95', temperature='34', heart_rate='72', weight='70')
        self.assertEqual(self.client.get(self.page).context['abnormal_vitals'],
                         {'blood_pressure': 'high', 'temperature': 'low'})
        VitalThreshold.objects.filter(vital='systolic').update(high=160)
        VitalThreshold.objects.filter(vital='diastolic').update(high=100)
        self.assertNotIn('blood_pressure', self.client.get(self.page).context['abnormal_vitals'])

    def test_adult_thresholds_are_not_applied_to_children(self):
        Patient.objects.update(date_of_birth=timezone.localdate() - timedelta(days=400))
        self.vitals(heart_rate='130')
        self.assertEqual(self.client.get(self.page).context['abnormal_vitals'], {})

    # Fichiers
    def upload(self, *files):
        return self.client.post(self.page, {'action': 'upload_files', 'files': [
            SimpleUploadedFile(name, content) for name, content in files]})

    def test_only_real_pdf_and_images_are_kept(self):
        response = self.upload(('bon.pdf', PDF), ('bon.PNG', PNG), ('page.html', b'<script>'),
                               ('faux.pdf', b'<html>'), ('faux.jpg', PNG))
        self.assertEqual(ConsultationFile.objects.count(), 2)
        for name in ('page.html', 'faux.pdf', 'faux.jpg'):
            self.assertIn(name, self.messages_of(response))

    @override_settings(MAX_UPLOAD_MB=0.00001)
    def test_large_files_are_refused(self):
        self.assertIn('dépasse', self.messages_of(self.upload(('gros.pdf', PDF))))
        self.assertFalse(ConsultationFile.objects.exists())

    def test_ecg_follows_the_same_rule(self):
        self.client.post(self.page, {'action': 'save_ecg', 'ecg_pdf': SimpleUploadedFile('x.exe', b'MZ')})
        self.assertFalse(ECG.objects.exists())
        self.client.post(self.page, {'action': 'save_ecg', 'ecg_pdf': SimpleUploadedFile('x.pdf', PDF)})
        self.assertTrue(ECG.objects.get().ecg_pdf)

    def test_old_file_of_another_type_is_downloaded_not_run(self):
        Path(MEDIA, 'consultation_files').mkdir(exist_ok=True)
        Path(MEDIA, 'consultation_files', 'ancien.html').write_text('<script>')
        from accounts.tests import all_views
        pattern = next(p for n, p in all_views() if n == 'media')
        original = pattern.default_args['document_root']
        pattern.default_args['document_root'] = MEDIA
        self.addCleanup(pattern.default_args.__setitem__, 'document_root', original)
        response = self.client.get('/media/consultation_files/ancien.html')
        self.assertEqual(response.headers['Content-Disposition'], 'attachment')
        b''.join(response.streaming_content)

    # Archivage et suppression
    def archive(self):
        Consultation.objects.update(status='completed')
        return self.client.post(self.url('patient_archive'))

    def test_archive_hides_then_restore_shows(self):
        self.client.force_login(self.secretary)
        self.client.post(self.url('patient_archive'))
        self.patient.refresh_from_db()
        self.assertIsNone(self.patient.archived_at)  # une consultation est en cours
        WaitingList.objects.create(patient=self.patient)
        Appointment.objects.create(patient=self.patient, date=timezone.localdate() + timedelta(days=3),
                                   start_time='09:00', end_time='09:20')
        response = self.archive()
        self.assertIn('1 rendez-vous à venir', self.messages_of(response))
        listing = reverse('medical_records:patient_list')
        search = reverse('appointments:search_patients') + '?q=Fictif'
        link = self.url('patient_detail')
        self.assertNotContains(self.client.get(listing), link)
        self.assertNotContains(self.client.get(listing + '?q=Fictif'), link)
        self.assertContains(self.client.get(listing + '?archived=1'), link)
        self.assertEqual(self.client.get(search).json(), [])
        self.assertFalse(WaitingList.objects.exists())
        self.assertContains(self.client.get(link), 'Dossier archivé')
        self.client.post(self.url('patient_restore'))
        self.assertContains(self.client.get(listing), link)

    def test_archived_patient_cannot_start_a_consultation_or_wait(self):
        self.archive()
        self.client.post(self.url('start_consultation'))
        self.client.post(self.url('add_to_waiting_list'))
        self.assertEqual(Consultation.objects.count(), 1)
        self.assertFalse(WaitingList.objects.exists())

    def test_permanent_deletion(self):
        self.upload(('radio.pdf', PDF))
        stored = Path(MEDIA, ConsultationFile.objects.get().file.name)
        url, right = self.url('patient_delete'), {'patient_name': 'fictif zoe'}
        self.client.force_login(self.admin)
        self.client.post(url, right)  # pas encore archivé
        self.assertTrue(Patient.objects.exists())
        self.archive()
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.post(url, right).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), '1 consultations')
        for wrong in ('', 'Zoé', 'Zoé Fictive'):
            self.client.post(url, {'patient_name': wrong})
            self.assertTrue(Patient.objects.exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, right)
        self.assertFalse(Patient.objects.exists())
        self.assertFalse(Patient.history.exists())
        self.assertFalse(stored.exists())

    def test_django_admin_does_not_delete_patients_or_prescriptions(self):
        root = UserProfile.objects.create_superuser('root', password='x')
        prescription = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation)
        self.client.force_login(root)
        for name, pk in (('medical_records_patient', self.patient.pk),
                         ('prescriptions_prescription', prescription.pk)):
            url = reverse(f'admin:{name}_delete', args=[pk])
            self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)

    # Actions protégées
    def test_actions_refuse_get(self):
        appointment = Appointment.objects.create(
            patient=self.patient, date=timezone.localdate(), start_time='09:00', end_time='09:20')
        for url in (self.url('start_consultation'), self.url('add_to_waiting_list'),
                    self.url('remove_from_waiting_list'), self.url('patient_archive'),
                    self.url('patient_restore'), self.url('allergy_add'),
                    reverse('appointments:appointment_status_update', args=[appointment.pk, 'cancelled'])):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, 'scheduled')

    def test_buttons_are_forms(self):
        WaitingList.objects.create(patient=self.patient)
        Appointment.objects.create(
            patient=self.patient, date=timezone.localdate(), start_time='09:00', end_time='09:20')
        page = self.client.get(reverse('medical_records:patient_list')).content.decode()
        self.assertIn(f'action="{self.url("start_consultation")}"', page)
        self.assertNotIn(f'href="{self.url("start_consultation")}"', page)
        page = self.client.get(reverse('appointments:appointment_list')).content.decode()
        self.assertRegex(page, r'<form method="post" action="[^"]*/status/missed/">')
        self.assertNotRegex(page, r'href="[^"]*/status/missed/')

    def test_new_patient_goes_straight_to_consultation(self):
        data = {'first_name': 'Direct', 'last_name': 'Fictif', 'date_of_birth': '1990-01-01',
                'gender': 'male', 'next_action': 'consultation'}
        response = self.client.post(reverse('medical_records:patient_add'), data)
        self.assertRedirects(response, reverse(
            'medical_records:consultation_page', args=[Consultation.objects.latest('pk').pk]))
