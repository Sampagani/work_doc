"""Lot 1 : connexion, rôles, comptes et journal d'accès."""
from datetime import date, timedelta

from django.contrib.auth import get_user
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessLog, LoginFailure, UserProfile
from analyses.models import AnalysesTest
from billing.models import Invoice
from medical_records.models import Consultation, Medicine, Patient
from orientations.models import MedicalCertificate
from prescriptions.models import Prescription, PrescriptionItem

PASSWORD = 'Zx9!kkqpw'


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {
            role: UserProfile.objects.create_user(role, password=PASSWORD, user_type=role)
            for role in ('doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        cls.admin = UserProfile.objects.create_user(
            'admin', password=PASSWORD, user_type='secretary', is_staff=True)
        cls.root = UserProfile.objects.create_superuser('root', password=PASSWORD)
        cls.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=date(1980, 1, 1), gender='male')
        cls.consultation = Consultation.objects.create(
            patient=cls.patient, doctor=cls.users['doctor'], status='in_progress')
        cls.prescription = Prescription.objects.create(
            doctor=cls.users['doctor'], patient=cls.patient, consultation=cls.consultation)
        cls.analysis = AnalysesTest.objects.create(
            doctor=cls.users['doctor'], patient=cls.patient, consultation=cls.consultation)
        cls.certificate = MedicalCertificate.objects.create(
            doctor=cls.users['doctor'], patient=cls.patient, consultation=cls.consultation)

    def allowed(self, url, method='get', data=None):
        """Rôles qui peuvent ouvrir cette adresse."""
        found = set()
        for role, user in self.users.items():
            self.client.force_login(user)
            if getattr(self.client, method)(url, data or {}).status_code != 403:
                found.add(role)
        return found


class LoginTests(Base):
    url = '/accounts/login/'

    def attempt(self, password, username='doctor', **extra):
        return self.client.post(self.url, {'username': username, 'password': password}, **extra)

    def is_connected(self):
        return get_user(self.client).is_authenticated

    def test_lockout_after_five_failures_even_with_the_right_password(self):
        for _ in range(4):
            self.assertNotContains(self.attempt('faux'), 'Trop d')
        self.assertContains(self.attempt('faux'), 'Trop d')
        self.assertContains(self.attempt(PASSWORD), 'Trop d')
        self.assertFalse(self.is_connected())

    def test_lockout_ends_after_the_delay(self):
        for _ in range(5):
            self.attempt('faux')
        LoginFailure.objects.update(failed_at=timezone.now() - timedelta(minutes=16))
        self.attempt(PASSWORD)
        self.assertTrue(self.is_connected())

    def test_trying_again_does_not_extend_the_lockout(self):
        for _ in range(9):
            self.attempt('faux')
        self.assertEqual(LoginFailure.objects.count(), 5)

    def test_lockout_covers_the_admin_login_and_ignores_case(self):
        for name in ('root', 'ROOT', 'Root', 'root', 'root'):
            self.client.post('/admin/login/', {'username': name, 'password': 'faux'})
        self.client.post('/admin/login/', {'username': 'root', 'password': PASSWORD})
        self.assertFalse(self.is_connected())

    def test_another_computer_is_not_blocked(self):
        for _ in range(5):
            self.attempt('faux', REMOTE_ADDR='10.0.0.9')
        self.attempt(PASSWORD)
        self.assertTrue(self.is_connected())

    def test_account_is_blocked_when_failures_come_from_everywhere(self):
        for i in range(20):
            self.attempt('faux', REMOTE_ADDR=f'10.0.0.{i}')
        self.attempt(PASSWORD)
        self.assertFalse(self.is_connected())

    def test_success_resets_the_counter(self):
        for _ in range(4):
            self.attempt('faux')
        self.attempt(PASSWORD)
        self.assertEqual(LoginFailure.objects.count(), 0)

    def test_next_page_is_followed_only_inside_the_site(self):
        data = {'username': 'doctor', 'password': PASSWORD}
        response = self.client.post(self.url, {**data, 'next': '/medical/patients/'})
        self.assertRedirects(response, '/medical/patients/')
        response = self.client.post(self.url, {**data, 'next': 'https://example.com/'})
        self.assertRedirects(response, '/')

    @override_settings(SESSION_COOKIE_AGE=1800)
    def test_session_expires_after_inactivity_and_activity_renews_it(self):
        self.client.force_login(self.users['doctor'])
        self.client.get('/medical/patients/')
        session = self.client.session
        self.assertLessEqual(session.get_expiry_age(), 1800)
        cookie = self.client.get(reverse('accounts:keep_alive')).cookies['sessionid']
        self.assertEqual(cookie['max-age'], 1800)
        from django.contrib.sessions.models import Session
        Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get('/medical/patients/').status_code, 302)

    def test_user_changes_own_password(self):
        self.client.force_login(self.users['secretary'])
        url = reverse('accounts:password_change')
        new = 'Nouveau-7Xq'
        bad = self.client.post(url, {'old_password': 'faux', 'new_password1': new, 'new_password2': new})
        self.assertEqual(bad.status_code, 200)
        self.client.post(url, {'old_password': PASSWORD, 'new_password1': new, 'new_password2': new})
        self.assertTrue(UserProfile.objects.get(username='secretary').check_password(new))
        self.assertTrue(self.is_connected())


class RoleTests(Base):
    DOCTORS = {'doctor', 'replacement'}
    CARE = DOCTORS | {'nurse', 'secretary'}

    def test_pages_by_role(self):
        k, p = self.consultation.pk, self.patient.pk
        with_consultation = f'?consultation_id={k}'
        expected = [
            (reverse('medical_records:patient_detail', args=[p]), self.CARE),
            (reverse('medical_records:consultation_page', args=[k]), self.CARE),
            (reverse('appointments:appointment_list'), self.CARE),
            (reverse('prescriptions:prescription_list', args=[k]), self.CARE),
            (reverse('prescriptions:print_prescription_html', args=[self.prescription.pk]), self.CARE),
            (reverse('orientations:medical_certificate_print', args=[self.certificate.pk]), self.CARE),
            (reverse('billing:invoice_list'), self.CARE | {'accountant'}),
            (reverse('billing:revenue_report'), {'doctor', 'accountant'}),
            (reverse('prescriptions:create_prescription') + with_consultation, self.DOCTORS),
            (reverse('prescriptions:special_prescription_form') + with_consultation, self.DOCTORS),
            (reverse('prescriptions:prescription_cancel', args=[self.prescription.pk]), self.DOCTORS),
            (reverse('orientations:medical_certificate_create', args=[k]), self.DOCTORS),
            (reverse('orientations:medical_certificate_update', args=[self.certificate.pk]), self.DOCTORS),
        ]
        for url, roles in expected:
            with self.subTest(url=url):
                self.assertEqual(self.allowed(url), roles)

    def test_actions_by_role(self):
        # Le numéro n'existe pas : le rôle est vérifié avant, et rien n'est modifié.
        for name, roles in [
            ('analyses:analyses_test_delete', self.DOCTORS),
            ('medical_records:start_consultation', self.DOCTORS),
            ('medical_records:consultation_delete', self.DOCTORS),
            ('medical_records:patient_archive', self.DOCTORS | {'secretary'}),
            ('medical_records:allergy_delete', self.DOCTORS | {'nurse'}),
            ('orientations:medical_certificate_cancel', self.DOCTORS),
            ('prescriptions:prescription_cancel', self.DOCTORS),
        ]:
            with self.subTest(view=name):
                self.assertEqual(self.allowed(reverse(name, args=[999999]), 'post'), roles)

    def test_secretary_cannot_delete_an_analysis(self):
        self.client.force_login(self.users['secretary'])
        self.client.post(reverse('analyses:analyses_test_delete', args=[self.analysis.pk]))
        self.assertTrue(AnalysesTest.objects.filter(pk=self.analysis.pk).exists())

    def test_administrator_without_medical_role_cannot_prescribe(self):
        url = reverse('prescriptions:create_prescription') + f'?consultation_id={self.consultation.pk}'
        for user in (self.admin, self.root):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_nurse_saves_vitals_but_not_the_examination(self):
        url = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        self.client.force_login(self.users['nurse'])
        self.client.post(url, {'action': 'save_vitals', 'temperature': '37.2'})
        for action in ('save_examination', 'end_consultation'):
            self.assertEqual(self.client.post(url, {'action': action, 'diagnosis': 'X'}).status_code, 403)
        self.consultation.refresh_from_db()
        self.assertEqual(self.consultation.temperature, '37.2')
        self.assertFalse(self.consultation.diagnosis)
        self.assertEqual(self.consultation.status, 'in_progress')

    def test_menus_follow_the_role(self):
        url = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        create = reverse('prescriptions:create_prescription')
        revenue = reverse('billing:revenue_report')
        for role, sees_create, sees_revenue in (('doctor', True, True), ('replacement', True, False),
                                                ('secretary', False, False), ('nurse', False, False)):
            self.client.force_login(self.users[role])
            page = self.client.get(url).content.decode() + self.client.get(reverse('home')).content.decode()
            self.assertEqual((create in page, revenue in page), (sees_create, sees_revenue), role)

    def test_accountant_pages_have_no_clinical_link_or_banner(self):
        Invoice.objects.create(consultation=self.consultation, patient=self.patient, total_amount=100)
        self.client.force_login(self.users['accountant'])
        for url in ('/', reverse('billing:invoice_list'),
                    reverse('billing:patient_invoice_list', args=[self.patient.pk])):
            page = self.client.get(url).content.decode()
            self.assertNotIn('/medical/', page)
            self.assertNotIn('id="patient-banner"', page)

    def test_accountant_cannot_open_medical_files(self):
        self.client.force_login(self.users['accountant'])
        for path in ('ecg_pdfs/x.pdf', 'consultation_files/x.pdf', 'patient_images/../ecg_pdfs/x.pdf'):
            self.assertEqual(self.client.get('/media/' + path).status_code, 403, path)

    def test_all_staff_roles_can_be_created(self):
        self.client.force_login(self.admin)
        for role in self.users:
            self.client.post(reverse('accounts:signup'), {
                'username': f'nouveau_{role}', 'password1': PASSWORD, 'password2': PASSWORD, 'user_type': role})
            user = UserProfile.objects.get(username=f'nouveau_{role}')
            self.assertEqual(user.user_type, role)
            self.assertEqual(hasattr(user, 'doctor_profile'), role in self.DOCTORS)


class AccountListTests(Base):
    def toggle(self, user, active):
        return self.client.post(reverse('accounts:profile_set_active', args=[user.pk]), {'active': active})

    def test_admin_disables_then_enables_an_account(self):
        secretary = self.users['secretary']
        other = self.client_class()
        other.force_login(secretary)
        self.client.force_login(self.admin)
        self.toggle(secretary, '0')
        self.assertEqual(other.get('/medical/patients/').status_code, 302)  # déconnecté tout de suite
        self.assertContains(self.client.get(reverse('accounts:profile_list')), 'Désactivé')
        self.toggle(secretary, '1')
        secretary.refresh_from_db()
        self.assertTrue(secretary.is_active)

    def test_refused_for_others_for_self_and_by_get(self):
        self.client.force_login(self.users['doctor'])
        self.assertEqual(self.toggle(self.users['nurse'], '0').status_code, 403)
        self.client.force_login(self.admin)
        self.toggle(self.admin, '0')
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        url = reverse('accounts:profile_set_active', args=[self.users['nurse'].pk])
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_list_shows_last_login(self):
        UserProfile.objects.filter(username='doctor').update(
            last_login=timezone.make_aware(timezone.datetime(2026, 3, 4, 10, 5)))
        self.client.force_login(self.admin)
        response = self.client.get(reverse('accounts:profile_list'))
        self.assertContains(response, '04/03/2026 10:05')
        self.assertContains(response, 'Jamais')

    def test_django_admin_cannot_delete_a_doctor_with_records(self):
        Prescription.objects.all().delete()
        MedicalCertificate.objects.all().delete()  # reste la consultation et l'analyse
        self.client.force_login(self.root)
        url = reverse('admin:accounts_userprofile_delete', args=[self.users['doctor'].pk])
        self.client.post(url, {'post': 'yes'})
        self.assertTrue(UserProfile.objects.filter(username='doctor').exists())
        self.assertTrue(Consultation.objects.filter(pk=self.consultation.pk).exists())


class AccessLogTests(Base):
    def last(self):
        return AccessLog.objects.first()

    def check(self, user, method, url, action, data=None):
        AccessLog.objects.all().delete()
        self.client.force_login(user)
        getattr(self.client, method)(url, data or {})
        entry = AccessLog.objects.get()
        self.assertEqual((entry.username, entry.action, entry.patient_id, entry.patient_name),
                         (user.username, action, self.patient.pk, 'Test Fictif'))
        return entry

    def test_opening_changing_printing_and_refusal_are_noted(self):
        doctor, secretary = self.users['doctor'], self.users['secretary']
        page = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        self.check(secretary, 'get', reverse('medical_records:patient_detail', args=[self.patient.pk]), 'view')
        self.check(doctor, 'get', page, 'view')
        entry = self.check(doctor, 'post', page, 'change', {'action': 'save_vitals', 'temperature': '37'})
        self.assertEqual(entry.detail, 'save_vitals')
        self.check(doctor, 'post', page, 'view', {'action': 'save_vitals', 'temperature': '400'})  # refusé
        self.check(secretary, 'get',
                   reverse('prescriptions:print_prescription_html', args=[self.prescription.pk]), 'print')
        self.check(secretary, 'get', reverse('orientations:medical_certificate_print', args=[self.certificate.pk]), 'print')
        self.check(secretary, 'get', reverse('analyses:print_analyses_test', args=[self.analysis.pk]), 'print')
        self.check(secretary, 'get', reverse('prescriptions:create_prescription')
                   + f'?consultation_id={self.consultation.pk}', 'denied')
        self.check(doctor, 'post', reverse('analyses:analyses_test_delete', args=[self.analysis.pk]), 'delete')

    def test_opening_from_django_admin_is_noted(self):
        for name, pk in (('medical_records_patient', self.patient.pk),
                         ('medical_records_consultation', self.consultation.pk),
                         ('prescriptions_prescription', self.prescription.pk)):
            self.check(self.root, 'get', reverse(f'admin:{name}_change', args=[pk]), 'view')

    def test_every_patient_page_is_noted(self):
        """Une nouvelle page avec un numéro de dossier ne doit pas échapper au journal."""
        from accounts.audit import PK_MODELS, VIEW_PK_MODELS
        from accounts.tests import all_views
        known = set(PK_MODELS) | {'orientations'}
        for name, pattern in all_views():
            arguments = set(pattern.pattern.converters)
            app = name.split(':')[0]
            if app in ('accounts', 'dashboard', 'messaging', 'media', 'system') or not arguments or name in (
                    'documents:verify', 'lab_import:code_delete'):
                continue
            with self.subTest(view=name):
                self.assertTrue(
                    arguments & {'patient_id', 'patient_pk', 'consultation_id', 'item_id', 'document_id', 'assessment_id',
                                 'consent_id', 'record_id', 'print_id', 'message_id'}
                    or name in VIEW_PK_MODELS or app in known)

    def test_journal_is_read_only_and_for_administrators(self):
        self.client.force_login(self.users['doctor'])
        self.client.get(reverse('medical_records:patient_detail', args=[self.patient.pk]))
        entry = self.last()
        listing = reverse('admin:accounts_accesslog_changelist')
        self.assertEqual(self.client.get(listing).status_code, 302)
        for user in (self.admin, self.root):
            self.client.force_login(user)
            self.assertContains(self.client.get(listing), 'Test Fictif')
            self.client.post(reverse('admin:accounts_accesslog_delete', args=[entry.pk]), {'post': 'yes'})
            self.client.post(listing, {'action': 'delete_selected', '_selected_action': entry.pk, 'post': 'yes'})
            self.assertTrue(AccessLog.objects.filter(pk=entry.pk).exists())

    def test_no_clinical_data_in_the_console(self):
        import contextlib
        import io
        medicine = Medicine.objects.create(Nom='SECRETOL', Dci='secretine')
        PrescriptionItem.objects.create(prescription=self.prescription, medicine=medicine)
        self.client.force_login(self.users['doctor'])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.client.get(reverse('prescriptions:print_prescription_html', args=[self.prescription.pk]))
            self.client.post(reverse('riskcalculation:calculate_score2', args=[self.consultation.pk]), {
                'age': 50, 'sex': 'male', 'sbp': 140, 'total_cholesterol': 5, 'hdl': 1, 'region': 'high'})
            self.client.post(reverse('medical_records:patient_add'), {'first_name': 'Incomplet'})
        self.assertEqual(output.getvalue(), '')


class LeftoverLinksTests(Base):
    def test_superuser_without_role_opens_own_profile_only(self):
        other = UserProfile.objects.create_user('patient', password=PASSWORD, user_type='patient')
        self.client.force_login(self.root)
        self.assertEqual(self.client.get(reverse('accounts:profile_detail', args=[self.root.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('accounts:profile_detail', args=[other.pk])).status_code, 404)

    def test_delete_consultation_button_is_for_doctors(self):
        old = Consultation.objects.create(
            patient=self.patient, doctor=self.users['doctor'], status='completed')
        url = reverse('medical_records:consultation_history', args=[self.consultation.pk])
        button = reverse('medical_records:consultation_delete', args=[old.pk])
        for role, visible in (('doctor', True), ('secretary', False), ('nurse', False)):
            self.client.force_login(self.users[role])
            self.assertEqual(button in self.client.get(url).content.decode(), visible, role)
