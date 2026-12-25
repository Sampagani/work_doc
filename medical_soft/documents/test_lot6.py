"""Lot 6 : documents imprimés, certificats, lettres, consentements."""
import shutil
import tempfile
from datetime import date, timedelta
from importlib import import_module
from io import BytesIO
from unittest import mock

from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import AccessLog, Doctor, UserProfile
from analyses.models import AnalysesTest, MedicalTest, MedicalTestResult
from billing.models import Counter
from config.views import patient_file
from dashboard.models import ClinicSettings
from documents import pdf
from documents.engine import age_text, build
from documents.models import Consent, DocumentPrint, IssuedDocument
from documents.services import patient_documents
from medical_records.models import ECG, Consultation, Medicine, Patient
from orientations.certificate_text import fill
from orientations.models import CertificateTemplate, Colleague, MedicalCertificate, OrientationLetter
from prescriptions.models import Prescription, PrescriptionItem


def picture(name='s.png', size=(300, 120)):
    content = BytesIO()
    Image.new('RGBA', size, (0, 0, 200, 90)).save(content, 'PNG')
    return SimpleUploadedFile(name, content.getvalue(), content_type='image/png')


class Base(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.media, ignore_errors=True)
        settings = override_settings(MEDIA_ROOT=cls.media)
        settings.enable()
        cls.addClassCleanup(settings.disable)

    def setUp(self):
        self.users = {role: UserProfile.objects.create_user(role, password='x', user_type=role, last_name=role.title())
                      for role in ('doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        self.doctor = self.users['doctor']
        self.profile, _ = Doctor.objects.get_or_create(user_profile=self.doctor)
        self.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=date(1970, 5, 20), gender='male')
        self.visit = Consultation.objects.create(
            patient=self.patient, doctor=self.doctor, status='in_progress', chief_complaint='Palpitations')
        self.client.force_login(self.doctor)

    def login(self, role):
        self.client.force_login(self.users[role])

    def clinic(self, **values):
        clinic = ClinicSettings.load()
        for name, value in values.items():
            setattr(clinic, name, value)
        clinic.save()

    def prescription(self, lines=1):
        item = Prescription.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit)
        for number in range(lines):
            PrescriptionItem.objects.create(
                prescription=item, medicine=Medicine.objects.create(Nom=f'MEDIC{number}', Dci=f'dci{number}'))
        return item

    def certificate(self, kind='good_heart', **data):
        template = CertificateTemplate.objects.get(kind=kind)
        self.client.post(reverse('orientations:medical_certificate_create', args=[self.visit.pk]),
                         {'template': template.pk, **data})
        return MedicalCertificate.objects.order_by('-pk').first()

    def issue(self, kind, pk, **data):
        return self.client.post(reverse('documents:print_issue', args=[kind, pk]), {'set': 1, 'paper': 'A5', **data})

    def may_open(self, role, file):
        request = RequestFactory().get(file.url)
        request.user = self.users[role]
        try:
            return patient_file(request, file.name, self.media).status_code == 200
        except PermissionDenied:
            return False


class CertificateTests(Base):
    def test_lines_without_value_are_dropped_and_values_are_not_replaced_again(self):
        text = fill('A {patient}\nMotif : {motif}\n{notes}', {'patient': 'X', 'motif': ' ', 'notes': 'voir {motif}'})
        self.assertEqual(text, 'A X\nvoir {motif}')

    def test_yearly_number_without_gap(self):
        year = timezone.localdate().year
        first, second = self.certificate(), self.certificate()
        self.assertEqual((first.number, second.number), (f'{year}-0001', f'{year}-0002'))

    def test_text_is_frozen_when_the_model_changes(self):
        certificate = self.certificate('sick_leave', sick_leave_start_date='2026-01-05', sick_leave_end_date='2026-01-07')
        self.assertIn('3 jour(s) à partir du 05/01/2026', certificate.text)
        CertificateTemplate.objects.filter(kind='sick_leave').update(body='Autre texte')
        certificate.refresh_from_db()
        self.assertIn('arrêt de travail de 3 jour(s)', certificate.printed[1])

    def test_required_fields_and_hidden_fields(self):
        url = reverse('orientations:medical_certificate_create', args=[self.visit.pk])
        model = CertificateTemplate.objects.get(kind='sick_leave')
        for data in ({}, {'sick_leave_start_date': '2026-01-05'},
                     {'sick_leave_start_date': '2026-01-07', 'sick_leave_end_date': '2026-01-05'}):
            self.assertEqual(self.client.post(url, {'template': model.pk, **data}).status_code, 200)
        self.assertFalse(MedicalCertificate.objects.exists())
        kept = self.certificate('good_heart', sick_leave_start_date='2026-01-05', sick_leave_end_date='2026-01-07',
                                diagnosis='secret')
        self.assertEqual((kept.number_of_day, kept.diagnosis), (None, None))

    def test_own_model(self):
        url = reverse('orientations:certificate_template_add')
        data = {'name': 'Sport', 'title': 'CERTIFICAT', 'active': 'on'}
        self.assertContains(self.client.post(url, {**data, 'body': 'Bonjour {patiente}'}), 'Mot inconnu')
        self.client.post(url, {**data, 'body': '{patient}, {age}, peut courir.\nNotes : {notes}'})
        model = CertificateTemplate.objects.get(name='Sport')
        self.client.post(reverse('orientations:medical_certificate_create', args=[self.visit.pk]), {'template': model.pk})
        certificate = MedicalCertificate.objects.get()
        self.assertEqual(certificate.text, f"FICTIF Test, {age_text(self.patient, date.today())}, peut courir.")
        self.assertEqual(certificate.certificate_type, 'other')
        self.login('replacement')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse('orientations:certificate_template_list')).status_code, 200)

    def test_original_then_duplicate_then_locked(self):
        certificate = self.certificate()
        edit = reverse('orientations:medical_certificate_update', args=[certificate.pk])
        self.assertEqual(self.client.get(edit).status_code, 200)
        page = reverse('orientations:medical_certificate_print', args=[certificate.pk])
        self.assertNotContains(self.client.get(page), 'DUPLICATA')
        self.assertFalse(DocumentPrint.objects.exists())  # un aperçu n'est pas une impression
        first = self.issue('certificate', certificate.pk, html=1)
        self.assertNotContains(self.client.get(first.url), 'DUPLICATA')
        self.assertContains(self.client.get(page), 'DUPLICATA')
        second = self.issue('certificate', certificate.pk, html=1)
        self.assertContains(self.client.get(second.url), 'DUPLICATA, imprimé le')
        self.assertNotContains(self.client.get(first.url), 'DUPLICATA')  # rouvrir l'original ne le change pas
        self.assertRedirects(self.client.get(edit), reverse('orientations:medical_certificate_detail', args=[certificate.pk]))

    def test_cancel_keeps_the_certificate(self):
        certificate = self.certificate()
        copy = self.issue('certificate', certificate.pk).url
        url = reverse('orientations:medical_certificate_cancel', args=[certificate.pk])
        self.client.post(url, {'reason': ' '})
        self.login('replacement')
        self.client.post(url, {'reason': 'Pas le mien'})
        certificate.refresh_from_db()
        self.assertIsNone(certificate.cancelled_at)
        self.login('doctor')
        self.client.post(url, {'reason': 'Erreur de date'})
        certificate.refresh_from_db()
        self.assertEqual((certificate.cancelled_by, certificate.cancel_reason), (self.doctor, 'Erreur de date'))
        detail = reverse('orientations:medical_certificate_detail', args=[certificate.pk])
        self.assertContains(self.client.get(detail), 'Erreur de date')
        self.assertRedirects(self.client.get(copy), detail)
        self.assertRedirects(self.issue('certificate', certificate.pk), detail)
        self.assertEqual(DocumentPrint.objects.count(), 1)

    def test_migration_numbers_old_certificates(self):
        for day in (date(2024, 3, 1), date(2025, 1, 2), date(2024, 1, 1)):
            item = MedicalCertificate.objects.create(
                doctor=self.doctor, patient=self.patient, consultation=self.visit, certificate_type='good_heart')
            MedicalCertificate.objects.filter(pk=item.pk).update(number=None, certificate_date=day)
        import_module('orientations.migrations.0007_certificate_numbers').fill(apps, None)
        numbers = MedicalCertificate.objects.order_by('certificate_date').values_list('number', 'printed_before')
        self.assertEqual(list(numbers), [('2024-0001', True), ('2024-0002', True), ('2025-0001', True)])
        self.assertEqual(Counter.next('certificat-2024'), 3)
        self.assertEqual(CertificateTemplate.objects.count(), 6)
        old = MedicalCertificate.objects.get(number='2024-0001')
        self.assertIn('aucune pathologie cardiaque', old.printed[1])
        self.assertContains(self.client.get(self.issue('certificate', old.pk, html=1).url), 'DUPLICATA')


class LetterTests(Base):
    def url(self, name, pk):
        return reverse(f'orientations:{name}', args=[pk])

    def test_colleague_added_from_the_letter(self):
        # La fenêtre de la lettre reçoit le confrère, ou l'erreur, sans changer de page.
        def add(name):
            return self.client.post(reverse('orientations:colleague_add'), {'name': name, 'active': 'on'},
                                    headers={'X-Requested-With': 'XMLHttpRequest'}).json()
        self.assertIn('errors', add(''))
        answer = add('Dr Exemple')
        self.assertEqual(Colleague.objects.get(pk=answer['id']).name, 'Dr Exemple')
        self.assertContains(self.client.get(self.url('orientation_letter_create', self.visit.pk)), 'id="colleague-window"')

    def send(self, **data):
        self.client.post(self.url('orientation_letter_create', self.visit.pk), {
            'patient_age': 56, 'motif': 'Souffle', 'object_of_orientation': 'Avis', 'atcds': '', **data})
        return OrientationLetter.objects.order_by('-pk').first()

    def test_address_book(self):
        self.login('secretary')
        self.client.post(reverse('orientations:colleague_add'), {
            'name': 'Dr Exemple', 'speciality': 'Cardiologie', 'phone': '000', 'active': 'on'})
        colleague = Colleague.objects.get()
        self.login('doctor')
        letter = self.send(colleague=colleague.pk)
        self.client.post(reverse('orientations:colleague_edit', args=[colleague.pk]), {'name': 'Autre nom'})
        letter.refresh_from_db()
        self.assertEqual(letter.recipient, 'Dr Exemple, Cardiologie')  # la lettre garde son destinataire
        form = self.client.get(self.url('orientation_letter_create', self.visit.pk)).context['form']
        self.assertNotIn(colleague, form.fields['colleague'].queryset)
        self.assertIn(colleague, self.client.get(
            self.url('orientation_letter_update', letter.pk)).context['form'].fields['colleague'].queryset)

    def test_attachments_are_copied(self):
        order = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit)
        result = MedicalTestResult.objects.create(
            analyses_test=order, medical_test=MedicalTest.objects.create(name_fr='Troponine'), test_result='12')
        ecg = ECG.objects.create(consultation=self.visit, notes='Rythme sinusal', ecg_pdf=picture('ecg.png', (900, 300)))
        letter = self.send(with_analyses='on', with_ecg='on')
        MedicalTestResult.objects.filter(pk=result.pk).update(test_result='99')
        page = self.client.get(self.url('orientation_letter_print', letter.pk))
        for text in ('Troponine', '12', 'Rythme sinusal', ecg.ecg_pdf.url):
            self.assertContains(page, text)
        self.assertNotContains(page, '99')
        self.assertNotContains(page, 'Traitement en cours')
        content = self.client.get(self.issue('letter', letter.pk).url).content
        self.assertIn(b'/Count 2', content)  # le tracé ajoute une page

    def test_reply_follow_up(self):
        letter = self.send(reply_expected='on')
        waiting = reverse('orientations:waiting_replies')
        self.assertContains(self.client.get(waiting), 'Avis')
        reply = self.url('letter_reply', letter.pk)
        self.client.post(reply, {'replied_on': '2026-01-05', 'reply_file': SimpleUploadedFile('x.exe', b'MZ')})
        letter.refresh_from_db()
        self.assertIsNone(letter.replied_on)
        self.client.post(reply, {'replied_on': '2026-01-05', 'reply_text': 'Écho normale',
                                 'reply_file': SimpleUploadedFile('r.pdf', b'%PDF-1.4 r')})
        letter.refresh_from_db()
        self.assertEqual((letter.reply_text, letter.reply_by), ('Écho normale', self.doctor))
        self.assertNotContains(self.client.get(waiting), 'Avis')
        self.assertTrue(self.may_open('nurse', letter.reply_file))
        self.assertFalse(self.may_open('accountant', letter.reply_file))
        self.client.get(letter.reply_file.url)
        self.assertEqual(AccessLog.objects.first().patient_id, self.patient.pk)


class PrintTests(Base):
    def test_pdf_of_every_kind_in_both_sizes(self):
        self.clinic(name='Cabinet Œuvre & Cie', address='1 rue <b>Fictive</b>', phone='000')
        order = AnalysesTest.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.visit, clinical_info='Fièvre <i>')
        MedicalTestResult.objects.create(analyses_test=order, medical_test=MedicalTest.objects.create(name_fr='Urée'))
        letter = OrientationLetter.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit)
        consent = Consent.objects.create(patient=self.patient, text='J’accepte')
        records = {'prescription': self.prescription(25).pk, 'analysis': order.pk, 'letter': letter.pk,
                   'certificate': self.certificate().pk, 'summary': self.patient.pk, 'consent': consent.pk}
        sizes = {'A5': b'419.5276 595.2756', 'A4': b'595.2756 841.8898'}
        for kind, pk in records.items():
            for paper, box in sizes.items():
                for header in ({}, {'header': 'on'}):
                    with self.subTest(kind=kind, paper=paper, header=header):
                        response = self.client.get(self.issue(
                            kind, pk, paper=paper, show_name='on', show_date='on', **header).url)
                        self.assertEqual(response['Content-Type'], 'application/pdf')
                        self.assertTrue(response.content.startswith(b'%PDF'))
                        self.assertIn(box, response.content)

    def test_long_prescription_fills_its_pages(self):
        content = self.client.get(self.issue('prescription', self.prescription(14).pk, header='on').url).content
        self.assertIn(b'/Count 2', content)

    def test_prescription_keeps_its_own_date(self):
        item = self.prescription()
        Prescription.objects.filter(pk=item.pk).update(created_at=timezone.now() - timedelta(days=400))
        item.refresh_from_db()
        page = self.client.get(reverse('prescriptions:print_prescription_html', args=[item.pk]))
        self.assertContains(page, f'{timezone.localtime(item.created_at):%d/%m/%Y}')
        self.assertNotContains(page, f'{timezone.localdate():%d/%m/%Y}')

    def test_choices_of_the_page(self):
        self.clinic(name='Cabinet Imprimé', print_header=True, paper_format='A4')
        url = reverse('prescriptions:print_prescription_html', args=[self.prescription().pk])
        page = self.client.get(url)
        self.assertContains(page, 'sheet A4 with-header')
        page = self.client.get(url, {'set': 1, 'paper': 'A5'})
        self.assertContains(page, 'sheet A5 letterhead')
        self.assertNotContains(page, '<span class="at name">')
        # Un certificat sans nom ni date n'aurait aucun sens.
        self.assertContains(self.client.get(
            reverse('orientations:medical_certificate_print', args=[self.certificate().pk]), {'set': 1}), 'at name')

    def test_browser_page_when_pdf_is_impossible(self):
        self.patient.last_name = 'فاطمة'
        self.patient.save()
        page = self.client.get(self.issue('prescription', self.prescription().pk).url)
        self.assertContains(page, 'en arabe')
        self.assertContains(page, IssuedDocument.objects.get().code)
        with mock.patch.object(pdf, '_fonts', side_effect=pdf.PdfUnavailable('reportlab absent.')):
            self.assertContains(self.client.get(self.issue('summary', self.patient.pk).url), 'reportlab absent.')

    def sign(self, **values):
        self.client.post(reverse('accounts:profile_edit', args=[self.doctor.pk]), {
            'username': 'doctor', 'first_name': 'A', 'last_name': 'Doctor', 'email': 'a@example.com',
            'speciality': 'Cardiologie', 'order_number': '1234', 'stamp_image': picture(), 'signature_image': picture(),
            **values})
        self.profile.refresh_from_db()

    def test_signature_belongs_to_the_doctor(self):
        self.sign()
        self.assertTrue(self.profile.signature_image)
        self.assertEqual(self.profile.order_number, '1234')
        url = reverse('prescriptions:print_prescription_html', args=[self.prescription().pk])
        self.assertContains(self.client.get(url), 'data:image/png;base64', count=2)
        self.assertTrue(self.may_open('doctor', self.profile.signature_image))
        self.login('secretary')
        self.assertNotContains(self.client.get(url), 'data:image/png')
        for role in ('secretary', 'replacement', 'accountant'):
            self.assertFalse(self.may_open(role, self.profile.signature_image))
        copy = DocumentPrint.objects.create(
            document=IssuedDocument.objects.create(kind='prescription', record_id=Prescription.objects.get().pk, patient=self.patient),
            options={'paper': 'A5', 'header': True, 'signature': True, 'show_date': True, 'show_name': True, 'sections': []})
        self.login('secretary')  # rouvrir la copie du médecin ne donne pas sa signature
        self.assertNotContains(self.client.get(reverse('documents:print_copy', args=[copy.pk]) + '?html=1'), 'data:image')
        Doctor.objects.filter(pk=self.profile.pk).update(staff_may_sign=True)
        self.assertContains(self.client.get(url), 'data:image/png;base64', count=2)

    def test_administrator_cannot_change_the_signature_of_a_doctor(self):
        root = UserProfile.objects.create_superuser('root', password='x')
        self.client.force_login(root)
        self.sign(staff_may_sign='on')
        self.assertEqual(self.profile.order_number, '1234')
        self.assertFalse(self.profile.signature_image or self.profile.stamp_image or self.profile.staff_may_sign)
        self.assertNotContains(self.client.get(
            reverse('admin:accounts_doctor_change', args=[self.profile.pk])), 'signature_image')

    def test_verification_page(self):
        certificate = self.certificate('sick_leave', sick_leave_start_date='2026-01-05', sick_leave_end_date='2026-01-07',
                                       sick_leave_reason='Lombalgie')
        self.issue('certificate', certificate.pk)
        code = IssuedDocument.objects.get().code
        url = reverse('documents:verify', args=[code])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)  # pas en ligne : réservé au cabinet
        self.clinic(public_url='https://cabinet.example')
        page = self.client.get(url)
        self.assertContains(page, 'Document délivré par ce cabinet')
        self.assertContains(page, '3 jour(s)')
        self.assertContains(page, 'F. T.')
        for secret in ('Fictif', 'FICTIF', 'Lombalgie', 'Palpitations'):
            self.assertNotContains(page, secret)
        self.assertContains(self.client.get(reverse('documents:verify_form'), {'code': code.replace('-', ' ').lower()}), 'délivré')
        self.assertContains(self.client.get(reverse('documents:verify', args=['AAAA-BBBB-CCCC'])), 'Aucun document')
        MedicalCertificate.objects.update(cancelled_at=timezone.now())
        self.assertContains(self.client.get(url), 'Document annulé')

    def test_qr_code_only_when_online(self):
        item = self.prescription()
        with mock.patch.object(pdf._Renderer, 'qr_code', autospec=True, side_effect=pdf._Renderer.qr_code) as code:
            self.client.get(self.issue('prescription', item.pk).url)
            code.assert_not_called()
            self.clinic(public_url='https://cabinet.example/')
            self.client.get(self.issue('prescription', item.pk).url)
            code.assert_called_once()
            self.assertRegex(code.call_args.args[0].verify_url,
                             r'^https://cabinet\.example/documents/verify/[A-Z2-9]{4}(-[A-Z2-9]{4}){2}/$')

    def test_lab_order_carries_clinical_information(self):
        url = reverse('analyses:analyses_test_create', args=[self.visit.pk])
        self.assertContains(self.client.get(url), 'Motif : Palpitations')
        self.client.post(url, {'medical_tests': [MedicalTest.objects.create(name_fr='TSH').pk], 'clinical_info': 'Sous amiodarone'})
        page = self.client.get(reverse('analyses:print_analyses_test', args=[AnalysesTest.objects.get().pk]))
        self.assertContains(page, 'Sous amiodarone')

    def test_summary_sections_and_missing_allergies(self):
        url = reverse('documents:summary_print', args=[self.patient.pk])
        page = self.client.get(url)
        self.assertContains(page, 'Non renseigné : à demander au patient.')
        self.assertContains(page, 'Palpitations')
        page = self.client.get(url, {'set': 1, 'sections': ['treatment']})
        self.assertNotContains(page, 'Non renseigné')
        self.assertNotContains(page, 'Palpitations')
        self.assertEqual(build('summary', self.patient, self.users['secretary']).doctor, None)

    def test_documents_page(self):
        prescription, certificate = self.prescription(), self.certificate()
        OrientationLetter.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit, recipient='Dr Éloi')
        self.assertEqual({row['kind'] for row in patient_documents(self.patient)}, {'prescription', 'certificate', 'letter'})
        url = reverse('documents:patient_documents', args=[self.patient.pk])
        for query, expected in (({'kind': 'prescription'}, 'MEDIC0'), ({'q': 'eloi'}, 'Dr Éloi'), ({'q': certificate.number}, certificate.number)):
            page = self.client.get(url, query)
            self.assertContains(page, expected)
            self.assertEqual(len(page.context['page_obj'].object_list), 1)
        self.assertRedirects(self.client.get(reverse('orientations:patient_medical_certificates', args=[self.patient.pk])),
                             f'{url}?kind=certificate')
        self.issue('prescription', prescription.pk)
        entry = AccessLog.objects.first()
        self.assertEqual((entry.action, entry.patient_id), ('print', self.patient.pk))

    def test_accountant_has_no_access(self):
        issued = self.issue('prescription', self.prescription().pk).url
        self.login('accountant')
        for url in (issued, reverse('documents:patient_documents', args=[self.patient.pk]),
                    reverse('documents:summary_print', args=[self.patient.pk]), reverse('orientations:colleague_list'),
                    reverse('orientations:waiting_replies'), reverse('documents:consent_list', args=[self.patient.pk])):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_unknown_document(self):
        self.assertEqual(self.issue('autre', 1).status_code, 404)
        self.assertEqual(self.issue('letter', 999).status_code, 404)


class ConsentTests(Base):
    def setUp(self):
        super().setUp()
        self.list = reverse('documents:consent_list', args=[self.patient.pk])

    def prepare(self):
        self.client.post(self.list, {'subject': 'data', 'text': 'Texte signé'})
        return Consent.objects.get()

    def test_life_of_a_consent(self):
        self.clinic(consent_text='Texte du cabinet')
        self.assertContains(self.client.get(self.list), 'Texte du cabinet')
        consent = self.prepare()
        self.assertContains(self.client.get(reverse('documents:consent_print', args=[consent.pk])), 'Je refuse')
        decide = reverse('documents:consent_decide', args=[consent.pk])
        future = timezone.localdate() + timedelta(days=1)
        self.client.post(decide, {'decision': 'granted', 'decided_on': future})
        consent.refresh_from_db()
        self.assertFalse(consent.is_valid)
        self.client.post(decide, {'decision': 'granted', 'decided_on': '2026-01-05', 'signed_file': picture()})
        consent.refresh_from_db()
        self.assertTrue(consent.is_valid)
        self.assertEqual((consent.decided_by, consent.text), (self.doctor, 'Texte signé'))
        self.client.post(decide, {'decision': 'refused', 'decided_on': '2026-01-06'})
        self.client.post(reverse('documents:consent_withdraw', args=[consent.pk]))
        consent.refresh_from_db()
        self.assertEqual((consent.decision, consent.state), ('granted', 'withdrawn'))
        self.assertTrue(consent.signed_file)
        self.assertContains(self.client.get(self.list), 'Retiré')
        self.assertTrue(self.may_open('secretary', consent.signed_file))
        self.assertFalse(self.may_open('accountant', consent.signed_file))

    def test_text_without_answer_can_be_removed(self):
        self.client.post(reverse('documents:consent_withdraw', args=[self.prepare().pk]))
        self.assertFalse(Consent.objects.exists())

    def test_deleting_the_patient_removes_files_and_copies(self):
        from medical_records.services import delete_patient_permanently
        consent = Consent.objects.create(patient=self.patient, text='x', signed_file=picture())
        self.issue('consent', consent.pk)
        storage, name = consent.signed_file.storage, consent.signed_file.name
        with self.captureOnCommitCallbacks(execute=True):
            delete_patient_permanently(self.patient)
        self.assertFalse(storage.exists(name))
        self.assertFalse(IssuedDocument.objects.exists())
