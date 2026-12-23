# accounts/tests.py
import tempfile
from pathlib import Path

from django.test import Client, TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from accounts.middleware import PUBLIC_VIEWS
from accounts.models import UserProfile
from medical_records.models import Consultation, Patient


def all_views(patterns=None, prefix='/', namespace=''):
    """Parcourt toutes les URL du projet, hors admin et fichiers statiques."""
    for item in patterns if patterns is not None else get_resolver().url_patterns:
        if isinstance(item, URLResolver):
            if item.namespace != 'admin':
                yield from all_views(item.url_patterns, prefix + str(item.pattern),
                                     f'{item.namespace}:' if item.namespace else namespace)
        elif isinstance(item, URLPattern) and item.name:
            yield namespace + item.name, item


class AccessControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def user(name, **extra):
            return UserProfile.objects.create_user(name, password='Zx9!kkqpw', **extra)

        cls.doctor = user('doctor', user_type='doctor')
        cls.secretary = user('secretary', user_type='secretary')
        cls.patient_user = user('patient', user_type='patient')
        cls.admin = user('admin', user_type='doctor', is_staff=True)
        cls.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth='1980-01-01', gender='male')
        cls.consultation = Consultation.objects.create(
            patient=cls.patient, doctor=cls.doctor, diagnosis='DIAGNOSTIC_SECRET')
        cls.consultation_url = reverse('medical_records:consultation_page', args=[cls.consultation.pk])
        cls.signup_data = {'username': 'nouveau', 'password1': 'Zx9!kkqpw',
                           'password2': 'Zx9!kkqpw', 'user_type': 'doctor'}

    def assertLoginRequired(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('accounts:login')))

    def test_every_view_refuses_anonymous_and_patient_accounts(self):
        checked = 0
        for name, pattern in all_views():
            if name in PUBLIC_VIEWS:
                continue
            kwargs = {k: ('x' if c.__class__.__name__ == 'StringConverter' else 1)
                      for k, c in pattern.pattern.converters.items()}
            if name == 'media':
                kwargs = {'path': 'x.jpg'}
            url = reverse(name, kwargs=kwargs)
            for method in ('get', 'post'):
                with self.subTest(view=name, method=method):
                    self.client.logout()
                    self.assertLoginRequired(getattr(self.client, method)(url))
                    self.client.force_login(self.patient_user)
                    self.assertEqual(getattr(self.client, method)(url).status_code, 403)
            checked += 1
        self.assertGreater(checked, 40)

    def test_consultation_visible_to_clinic_staff(self):
        for user in (self.doctor, self.secretary):
            self.client.force_login(user)
            self.assertContains(self.client.get(self.consultation_url), 'DIAGNOSTIC_SECRET')

    def test_anonymous_cannot_change_consultation(self):
        self.assertLoginRequired(self.client.post(self.consultation_url, {'action': 'end_consultation'}))
        self.consultation.refresh_from_db()
        self.assertNotEqual(self.consultation.status, 'completed')

    def test_public_pages(self):
        for name in ('home', 'accounts:login'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, reverse('accounts:signup'))

    def test_login_and_logout(self):
        self.client.post(reverse('accounts:login'), {'username': 'doctor', 'password': 'Zx9!kkqpw'})
        self.assertEqual(self.client.get(reverse('medical_records:patient_list')).status_code, 200)
        self.client.post(reverse('logout'))
        self.assertLoginRequired(self.client.get(reverse('medical_records:patient_list')))

    def test_only_admin_creates_accounts(self):
        url = reverse('accounts:signup')
        self.assertLoginRequired(self.client.post(url, self.signup_data))
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.post(url, self.signup_data).status_code, 403)
        self.assertFalse(UserProfile.objects.filter(username='nouveau').exists())
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.post(url, self.signup_data), reverse('accounts:profile_list'))
        self.assertTrue(UserProfile.objects.get(username='nouveau').doctor_profile)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin.pk)

    def test_only_admin_deletes_accounts(self):
        url = reverse('accounts:profile_delete', args=[self.secretary.pk])
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(UserProfile.objects.filter(pk=self.secretary.pk).exists())
        self.client.force_login(self.admin)
        self.client.post(url)
        self.assertFalse(UserProfile.objects.filter(pk=self.secretary.pk).exists())

    def test_profile_edit_limited_to_self_or_admin(self):
        own = reverse('accounts:profile_edit', args=[self.doctor.pk])
        other = reverse('accounts:profile_edit', args=[self.secretary.pk])
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.get(own).status_code, 200)
        self.assertEqual(self.client.get(other).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(other).status_code, 200)

    def test_profile_pages_render_for_each_role(self):
        for user in (self.doctor, self.admin):
            self.client.force_login(user)
            for url in (reverse('accounts:profile_list'),
                        reverse('accounts:profile_detail', args=[self.secretary.pk])):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                delete_url = reverse('accounts:profile_delete', args=[self.secretary.pk])
                self.assertEqual(delete_url in response.content.decode(), user == self.admin)

    def test_medical_history_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.doctor)
        url = reverse('medical_records:save_medical_history', args=[self.patient.pk])
        self.assertEqual(client.post(url, {}).status_code, 403)
        client.get(self.consultation_url)
        token = client.cookies['csrftoken'].value
        self.assertNotEqual(client.post(url, {'csrfmiddlewaretoken': token}).status_code, 403)

    def test_media_requires_login(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'photo.txt').write_text('PHOTO')
            pattern = next(p for n, p in all_views() if n == 'media')
            original = pattern.default_args['document_root']
            pattern.default_args['document_root'] = folder
            self.addCleanup(pattern.default_args.__setitem__, 'document_root', original)
            self.assertLoginRequired(self.client.get('/media/photo.txt'))
            self.client.force_login(self.doctor)
            response = self.client.get('/media/photo.txt')
            self.assertEqual(b''.join(response.streaming_content), b'PHOTO')
            response.close()
