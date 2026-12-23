"""Lot 7 : sauvegardes, double authentification, rappels, laboratoire, mise en ligne."""
import base64
import json
import os
import shutil
import tempfile
import time
from datetime import date, timedelta
from datetime import time as clock
from io import BytesIO
from pathlib import Path
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import two_factor
from accounts.models import AccessLog, TwoFactor, UserProfile
from analyses.models import AnalysesTest, MedicalTest, MedicalTestResult, ReferenceRange
from appointments.models import Appointment
from config.views import patient_file
from dashboard.models import ClinicSettings
from documents.models import Consent
from lab_import import messages as lab
from lab_import.models import LabCode, LabMessage
from lab_import.services import read_inbox, receive
from medical_records.models import Consultation, Patient
from reminders import providers
from reminders.models import Reminder, ReminderSettings
from reminders.services import international, message_for, send_due_reminders, send_reminder

from . import backup as backups
from .crypto import CHUNK, DecryptingReader, EncryptingWriter, WrongKey, new_key
from .databases import CopyError, all_models, copy_all, count_rows, dump_to_sqlite, migrate, sqlite_database
from .jobs import run_due_jobs
from .locks import lock
from .models import Backup, BackupSettings


class FileDatabases(frozenset):
    """Autorise aussi, pendant un test, les fichiers SQLite provisoires des sauvegardes."""

    def __contains__(self, alias):
        return alias.startswith('file_') or super().__contains__(alias)


class AllowFiles:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.databases = FileDatabases(cls.databases)


class Base(AllowFiles, TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        settings = override_settings(MEDIA_ROOT=str(self.folder / 'media'), BACKUP_FOLDER=self.folder / 'sauvegardes')
        settings.enable()
        self.addCleanup(settings.disable)
        self.admin = UserProfile.objects.create_user('admin', password='x', user_type='secretary', is_staff=True)
        self.doctor = UserProfile.objects.create_user('doctor', password='x', user_type='doctor')
        self.secretary = UserProfile.objects.create_user('secretary', password='x', user_type='secretary')
        self.patient = Patient.objects.create(
            first_name='Zoé', last_name='Fictif', date_of_birth=date(1970, 5, 20), gender='female',
            phone_number='0550 12 34 56')
        self.client.force_login(self.admin)


class BackupTests(Base):
    def setUp(self):
        super().setUp()
        self.photo = default_storage.save('patient_images/a.txt', ContentFile(b'contenu' * 1000))
        self.config = BackupSettings.load()
        self.config.key = new_key()
        self.config.save()

    def test_encryption_detects_any_change(self):
        for size in (0, 10, CHUNK, CHUNK + 1, CHUNK * 2 + 5):
            data, sink = os.urandom(size), BytesIO()
            writer = EncryptingWriter(sink, 'ABCD')
            writer.write(data)
            writer.finish()
            blob = sink.getvalue()
            self.assertEqual(DecryptingReader(BytesIO(blob), 'ab-cd').readall(), data)
            with self.assertRaises(WrongKey):
                DecryptingReader(BytesIO(blob), 'XXXX').readall()
        body = len(blob) - 5 - 16  # fin exacte du deuxième morceau
        damaged = bytearray(blob)
        damaged[-1] ^= 1
        for bad in (blob[:body], bytes(damaged), blob[:-3]):
            with self.assertRaises(WrongKey):
                DecryptingReader(BytesIO(bad), 'ABCD').readall()

    def test_backup_is_encrypted_checked_and_copied(self):
        away = self.folder / 'disque'
        away.mkdir()
        self.config.second_folder = str(away)
        self.config.save()
        self.client.post(reverse('system:backup_now'))
        backup = Backup.objects.get()
        self.assertEqual((backup.status, backup.copy_status, backup.patients, backup.files), ('ok', 'ok', 1, 1))
        content = backup.path.read_bytes()
        self.assertNotIn(b'Fictif', content)
        self.assertEqual((away / backup.file_name).read_bytes(), content)
        self.assertFalse(list((self.folder / 'sauvegardes').glob('*.part')))
        self.assertContains(self.client.get(reverse('system:backups')), 'Réussie et vérifiée')
        self.client.post(reverse('system:backup_test', args=[backup.pk]))
        backup.refresh_from_db()
        self.assertTrue(backup.test_ok)
        download = self.client.get(reverse('system:backup_download', args=[backup.pk]))
        self.assertEqual(b''.join(download.streaming_content), content)
        self.assertTrue(AccessLog.objects.filter(patient_name__contains='téléchargée').exists())
        backup.path.write_bytes(content[:-20])
        self.assertFalse(backups.run_test(backup))

    def test_missing_second_disk_is_reported(self):
        self.config.second_folder = str(self.folder / 'absent')
        self.config.save()
        backup = backups.make_backup()
        self.assertEqual((backup.status, backup.copy_status), ('ok', 'failed'))
        self.assertFalse((self.folder / 'absent').exists())
        self.assertEqual(backups.backup_state()['level'], 'warning')

    def test_restored_content_is_identical(self):
        backup = backups.make_backup()
        target = self.folder / 'retour'
        content = backups.read_archive(backup.path, self.config.key, target)
        self.assertEqual((target / 'media' / self.photo).read_bytes(), b'contenu' * 1000)
        with sqlite_database(target / 'db.sqlite3') as alias:
            patient = Patient.objects.using(alias).get()
            self.assertEqual((patient.first_name, patient.updated_at), ('Zoé', self.patient.updated_at))
            self.assertEqual(count_rows(alias), content['rows'])

    def test_restore_replaces_everything_and_keeps_the_old_data(self):
        backup = backups.make_backup()
        default_storage.save('patient_images/b.txt', ContentFile(b'plus tard'))
        with mock.patch.object(backups, 'connections') as fake, mock.patch.object(backups, 'dump_to_sqlite') as dump, \
                mock.patch.object(backups, 'copy_all') as copy:
            fake.__getitem__.return_value.vendor = 'postgresql'
            _, saved = backups.restore(backup.path, self.config.key)
        self.assertTrue(copy.called and dump.called)
        self.assertEqual(sorted(p.name for p in (self.folder / 'media/patient_images').iterdir()), ['a.txt'])
        self.assertTrue((saved[0] / 'patient_images/b.txt').exists())
        with self.assertRaises(backups.BackupError):
            backups.restore(backup.path, 'FAUX')
        self.assertTrue((self.folder / 'media/patient_images/a.txt').exists())

    def test_restore_of_a_sqlite_file(self):
        backup = backups.make_backup()
        current = self.folder / 'db.sqlite3'
        current.write_bytes(b'ancienne base')
        databases = {'default': {'NAME': current}}
        with mock.patch.object(backups, 'connections') as fake, override_settings():
            fake.__getitem__.return_value.vendor = 'sqlite'
            with mock.patch.object(backups, 'settings') as settings:
                settings.MEDIA_ROOT, settings.DATABASES = str(self.folder / 'media'), databases
                _, saved = backups.restore(backup.path, self.config.key)
        self.assertEqual(saved[-1].read_bytes(), b'ancienne base')
        with sqlite_database(current) as alias:
            self.assertEqual(Patient.objects.using(alias).get().last_name, 'Fictif')
            self.assertFalse(Backup.objects.using(alias).filter(status='running').exists())

    def test_copy_between_databases(self):
        """Le chemin de PostgreSQL : préparer une base vide sans toucher à la vraie, puis tout copier."""
        before = count_rows('default')
        with sqlite_database(self.folder / 'copie.sqlite3') as alias:
            migrate(alias)
            self.assertEqual(count_rows('default'), before)
            copy_all('default', alias)
            for model in all_models():
                fields = [field.attname for field in model._meta.local_concrete_fields]
                self.assertEqual(list(model._base_manager.using(alias).order_by('pk').values_list(*fields)),
                                 list(model._base_manager.order_by('pk').values_list(*fields)), model)

    def test_too_long_text_is_named(self):
        path = self.folder / 'longue.sqlite3'
        with sqlite_database(path) as alias:
            migrate(alias)
            Patient.objects.using(alias).bulk_create([Patient(
                first_name='x' * 150, last_name='y', date_of_birth=date(1970, 1, 1), gender='male')])
            with self.assertRaisesMessage(CopyError, 'prénom'):
                copy_all(alias, 'default')
        self.assertEqual(Patient.objects.get(), self.patient)

    def test_failure_is_recorded(self):
        with mock.patch.object(backups, 'write_archive', side_effect=OSError('disque plein')), \
                self.assertLogs('system.backup', 'ERROR'):
            backup = backups.make_backup()
        self.assertEqual((backup.status, backup.message), ('failed', 'disque plein'))
        self.assertFalse(list((self.folder / 'sauvegardes').iterdir()))

    def test_when_a_backup_is_due(self):
        now = timezone.localtime().replace(hour=19, minute=0)
        self.config.hour = clock(18, 0)
        self.config.save()
        self.assertTrue(backups.backup_is_due(now))
        done = Backup.objects.create(status='ok')

        def last(moment):
            Backup.objects.filter(pk=done.pk).update(started_at=moment)
        last(now.replace(hour=10))
        self.assertTrue(backups.backup_is_due(now))
        self.assertFalse(backups.backup_is_due(now.replace(hour=12)))
        last(now.replace(hour=18, minute=5))
        self.assertFalse(backups.backup_is_due(now))
        last(now - timedelta(days=3))
        self.assertTrue(backups.backup_is_due(now.replace(hour=8)))
        failed = Backup.objects.create(status='failed', automatic=True)
        Backup.objects.filter(pk=failed.pk).update(started_at=now - timedelta(minutes=10))
        self.assertFalse(backups.backup_is_due(now))
        BackupSettings.objects.update(automatic=False)
        self.assertFalse(backups.backup_is_due(now + timedelta(hours=2)))

    def test_old_backups_are_thinned_but_foreign_files_stay(self):
        folder = self.folder / 'sauvegardes'
        folder.mkdir()
        (folder / 'medical_soft_autre.msauv').write_bytes(b'x')
        for age in range(0, 500):
            item = Backup.objects.create(status='ok', folder=str(folder), file_name=f'f{age}.msauv')
            Backup.objects.filter(pk=item.pk).update(started_at=timezone.now() - timedelta(days=age))
            (folder / item.file_name).write_bytes(b'x')
        backups.remove_old_backups()
        left = Backup.objects.count()
        self.assertTrue(14 + 6 <= left <= 14 + 8 + 12, left)
        self.assertEqual(len(list(folder.iterdir())), left + 1)
        self.assertTrue((folder / 'medical_soft_autre.msauv').exists())

    def test_key_page(self):
        BackupSettings.objects.all().delete()
        page = reverse('system:backups')
        self.client.post(reverse('system:backup_now'))
        self.assertFalse(Backup.objects.exists())
        shown = self.client.post(reverse('system:key_create'))
        key = BackupSettings.load().key
        self.assertContains(shown, key)
        self.client.post(reverse('system:key_create'))
        self.assertEqual(BackupSettings.load().key, key)
        self.assertNotContains(self.client.get(page), key)
        self.assertNotContains(self.client.post(reverse('system:key_show'), {'password': 'faux'}, follow=True), key)
        self.assertContains(self.client.post(reverse('system:key_show'), {'password': 'x'}), key)
        self.client.post(reverse('system:key_confirm'), {'key': 'faux'})
        self.assertFalse(BackupSettings.load().key_confirmed)
        self.client.post(reverse('system:key_confirm'), {'key': key.lower().replace('-', ' ')})
        self.assertTrue(BackupSettings.load().key_confirmed)

    def test_settings_refuse_bad_folders(self):
        page = reverse('system:backups')
        (self.folder / 'media' / 'x').mkdir()
        for bad in ('relatif', str(self.folder / 'rien'), str(self.folder / 'media' / 'x')):
            self.client.post(page, {'automatic': 'on', 'hour': '18:00', 'second_folder': bad})
            self.assertEqual(BackupSettings.load().second_folder, '')
        self.client.post(page, {'automatic': 'on', 'hour': '18:00', 'second_folder': str(self.folder)})
        self.assertEqual(BackupSettings.load().second_folder, str(self.folder.resolve()))

    def test_only_administrators(self):
        for user in (self.doctor, self.secretary):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('system:backups')).status_code, 403)
            for name in ('backup_now', 'key_create', 'key_show', 'key_confirm'):
                self.assertEqual(self.client.post(reverse(f'system:{name}')).status_code, 403)
            for name in ('backup_test', 'backup_download'):
                self.assertEqual(self.client.post(reverse(f'system:{name}', args=[1])).status_code, 403)
            self.assertNotContains(self.client.get('/'), 'home-backup')
        self.client.force_login(self.admin)
        BackupSettings.objects.all().delete()
        self.assertContains(self.client.get('/'), 'Les sauvegardes ne sont pas réglées')

    def test_lock(self):
        with lock('a') as first, lock('a') as second:
            self.assertEqual((first, second), (True, False))
        with lock('a') as again:
            self.assertTrue(again)

    def test_one_broken_job_does_not_stop_the_others(self):
        with mock.patch('system.jobs.backup_is_due', side_effect=ValueError), \
                mock.patch('lab_import.services.read_inbox') as inbox, self.assertLogs('system.jobs', 'ERROR'):
            run_due_jobs()
        self.assertTrue(inbox.called)


class TwoFactorTests(Base):
    setup, check = '/accounts/two-factor/', '/accounts/two-factor/check/'

    def device(self, user):
        return TwoFactor.objects.create(
            user=user, secret=two_factor.new_secret(), confirmed_at=timezone.now(),
            recovery_codes=[two_factor.recovery_hash('AAAABBBBCCCC')])

    def code(self, device, shift=0):
        return two_factor.code_at(device.secret, int(time.time() // 30) + shift)

    def test_published_vectors(self):
        """RFC 6238, annexe B (SHA-1), six derniers chiffres."""
        secret = base64.b32encode(b'12345678901234567890').decode()
        for moment, code in ((59, '287082'), (1111111109, '081804'), (1234567890, '005924'), (2000000000, '279037')):
            self.assertEqual(two_factor.code_at(secret, moment // 30), code)

    def test_setup_then_login(self):
        self.client.force_login(self.doctor)
        self.assertContains(self.client.get('/'), 'home-two-factor')
        self.assertContains(self.client.get(self.setup), '<svg')
        device = TwoFactor.objects.get()
        self.client.post(self.setup, {'code': '000000' if self.code(device) != '000000' else '111111'})
        self.assertIsNone(two_factor.active_device(self.doctor))
        page = self.client.post(self.setup, {'code': self.code(device)})
        self.assertEqual(len(page.context['codes']), 8)
        self.assertEqual(self.client.get('/').status_code, 200)
        self.client.logout()
        login = self.client.post(reverse('accounts:login'), {'username': 'doctor', 'password': 'x'})
        self.assertRedirects(login, '/', fetch_redirect_response=False)
        for url in ('/', reverse('medical_records:patient_list'), '/admin/', self.setup, '/accounts/keep-alive/', '/media/patient_images/a.txt'):
            self.assertRedirects(self.client.get(url), f'{self.check}?next={url}', fetch_redirect_response=False)
        device.refresh_from_db()
        self.assertContains(self.client.post(self.check, {'code': self.code(device)}), 'déjà utilisé')
        done = self.client.post(self.check, {'code': page.context['codes'][0].lower(), 'next': '/medical/'})
        self.assertRedirects(done, '/medical/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_codes_serve_once_and_guessing_is_blocked(self):
        device = self.device(self.doctor)
        self.assertTrue(two_factor.check(device, 'aaaa-bbbb-cccc'))
        self.assertFalse(two_factor.check(device, 'aaaa-bbbb-cccc'))
        self.assertTrue(two_factor.check(device, self.code(device)))
        self.assertFalse(two_factor.check(device, self.code(device)))
        self.client.force_login(self.doctor)
        for _ in range(5):
            self.client.post(self.check, {'code': 'zzz'})
        self.client.logout()
        self.client.post(reverse('accounts:login'), {'username': 'doctor', 'password': 'x'})
        self.assertContains(self.client.post(self.check, {'code': self.code(device, 1)}), 'Trop de codes faux')

    def test_known_computer(self):
        device = self.device(self.doctor)
        self.client.force_login(self.doctor)
        response = self.client.post(self.check, {'code': self.code(device), 'remember': 'on'})
        self.assertTrue(response.cookies[two_factor.COOKIE]['httponly'])
        self.client.post(reverse('logout'))
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.get('/').status_code, 200)
        other = self.device(self.admin)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/').status_code, 302)
        other.delete()
        TwoFactor.objects.filter(pk=device.pk).update(secret=two_factor.new_secret())
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_external_next_is_ignored(self):
        device = self.device(self.doctor)
        self.client.force_login(self.doctor)
        response = self.client.post(self.check, {'code': self.code(device), 'next': 'https://ailleurs.example/'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_mandatory_for_doctors_and_administrators(self):
        clinic = ClinicSettings.load()
        clinic.require_two_factor = True
        clinic.save()
        for user, status in ((self.doctor, 302), (self.admin, 302), (self.secretary, 200)):
            self.client.force_login(user)
            self.assertEqual(self.client.get('/').status_code, status)
        self.client.force_login(self.doctor)
        self.assertContains(self.client.get(self.setup), 'Le cabinet demande')
        device = self.device_from_setup()
        self.client.post(reverse('accounts:two_factor_disable'), {'password': 'x'})
        self.assertTrue(TwoFactor.objects.filter(pk=device.pk).exists())

    def device_from_setup(self):
        device = TwoFactor.objects.get(user=self.doctor)
        self.client.post(self.setup, {'code': self.code(device)})
        return device

    def test_lost_phone(self):
        self.device(self.doctor)
        reset = reverse('accounts:two_factor_reset', args=[self.doctor.pk])
        self.client.force_login(self.secretary)
        self.assertEqual(self.client.post(reset).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('accounts:profile_detail', args=[self.doctor.pk])), 'Téléphone perdu')
        self.client.post(reset)
        self.assertFalse(TwoFactor.objects.exists())
        self.device(self.admin)
        call_command('reset_two_factor', 'admin', stdout=mock.Mock())
        self.assertFalse(TwoFactor.objects.exists())


TWILIO = {'ACCOUNT_SID': 'ACx', 'API_KEY': 'k', 'API_SECRET': 's', 'SMS_FROM': '+1555', 'WHATSAPP_FROM': '+1555',
          'WHATSAPP_CONTENT_SID': 'HXx'}


@override_settings(REMINDER_PROVIDER='twilio', TWILIO=TWILIO)
class ReminderTests(Base):
    def setUp(self):
        super().setUp()
        self.day = timezone.localdate() + timedelta(days=1)
        self.item = self.appointment()
        self.noon = timezone.localtime().replace(hour=12, minute=0)
        self.config = ReminderSettings.load()
        self.config.automatic = True
        self.config.save()

    def appointment(self, **values):
        return Appointment.objects.create(**{
            'patient': self.patient, 'date': self.day, 'start_time': clock(10, 30), 'end_time': clock(10, 50),
            'notes': 'secret médical', **values})

    def agree(self, decision='granted'):
        return Consent.objects.create(patient=self.patient, subject='reminder', text='x', decision=decision,
                                      decided_on=timezone.localdate())

    def test_phone_numbers(self):
        for text, expected in (('0550 12 34 56', '+213550123456'), ('00213550123456', '+213550123456'),
                               ('+213 (0)550123456', '+213550123456'), ('213550123456', '+213550123456'),
                               ('+33 6 12 34 56 78', '+33612345678'), ('550123456', ''), ('0550', ''), ('', ''),
                               ('0550123456 / 0660123456', ''), ('0550123456 (fils)', ''), (None, '')):
            self.assertEqual(international(text, '213'), expected, text)

    def test_message_has_no_medical_content(self):
        text = message_for(self.item)
        self.assertIn('10:30', text)
        self.assertNotIn('secret', text)
        self.assertNotIn('Fictif', text)

    @mock.patch('reminders.providers._post', return_value=b'{"sid": "SM1"}')
    def test_only_with_consent_and_only_once(self, post):
        self.assertEqual(send_due_reminders(self.noon), 0)
        consent = self.agree()
        self.assertEqual(send_due_reminders(self.noon.replace(hour=22)), 0)
        self.assertEqual(send_due_reminders(self.noon.replace(hour=8)), 0)
        self.assertEqual(send_due_reminders(self.noon), 1)
        self.assertEqual(send_due_reminders(self.noon), 0)
        self.assertIsNone(send_reminder(self.item, again=True))
        self.assertEqual(post.call_count, 1)
        self.assertIn(b'To=%2B213550123456', post.call_args[0][1])
        self.assertEqual(Reminder.objects.get().provider_id, 'SM1')
        self.item.start_time, self.item.end_time = clock(15, 0), clock(15, 20)
        self.item.save()
        self.assertEqual(send_due_reminders(self.noon), 1)
        self.appointment(start_time=clock(16, 0), end_time=clock(16, 20))
        consent.withdrawn_on = timezone.localdate()
        consent.save()
        self.assertEqual(send_due_reminders(self.noon), 0)

    def test_refused_consent_and_cancelled_appointment(self):
        self.agree()
        self.agree('refused')
        with mock.patch('reminders.providers._post') as post:
            send_due_reminders(self.noon)
            Consent.objects.filter(decision='refused').delete()
            Appointment.objects.update(status='cancelled')
            send_due_reminders(self.noon)
        self.assertFalse(post.called)

    def test_no_answer_is_never_sent_again_alone(self):
        self.agree()
        with mock.patch('reminders.providers._post', side_effect=providers.NoAnswer('silence')) as post:
            send_due_reminders(self.noon)
            send_due_reminders(self.noon)
            self.assertEqual((post.call_count, Reminder.objects.get().status), (1, 'unknown'))

    def test_refusal_is_retried_three_times(self):
        self.agree()
        with mock.patch('reminders.providers._post', side_effect=providers.Refused('non')) as post:
            for _ in range(6):
                send_due_reminders(self.noon)
                Reminder.objects.update(updated_at=timezone.now() - timedelta(days=1))
            self.assertEqual((post.call_count, Reminder.objects.get().status), (3, 'failed'))

    @override_settings(REMINDER_PROVIDER='http', SMS_HTTP={
        'URL': 'https://sms.example/send', 'AUTHORIZATION': 'Bearer z', 'BODY': '{"n": ["{digits}"], "m": "{text}"}'})
    def test_other_provider(self):
        with mock.patch('reminders.providers._post', return_value=b'ok') as post:
            providers.send('sms', '+213550', 'Bonjour "vous"', {})
        self.assertEqual(json.loads(post.call_args[0][1]), {'n': ['213550'], 'm': 'Bonjour "vous"'})
        self.assertFalse(providers.configured('whatsapp'))
        with override_settings(SMS_HTTP={'URL': 'http://sms.example', 'AUTHORIZATION': '', 'BODY': '{}'}):
            self.assertFalse(providers.configured('sms'))

    @override_settings(REMINDER_PROVIDER='')
    def test_by_hand_without_provider(self):
        self.client.force_login(self.secretary)
        page = f"{reverse('reminders:list')}?day={self.day}"
        self.assertContains(self.client.get(page), 'le demander')
        self.client.post(reverse('reminders:whatsapp', args=[self.item.pk]))
        self.assertFalse(Reminder.objects.exists())
        self.agree()
        response = self.client.post(reverse('reminders:whatsapp', args=[self.item.pk]))
        self.assertTrue(response['Location'].startswith('https://wa.me/213550123456?text=Rappel'))
        self.assertContains(self.client.get(page), 'Fait par le cabinet')
        self.assertEqual(self.client.get(reverse('reminders:settings')).status_code, 403)
        self.client.force_login(self.admin)
        data = {'automatic': 'on', 'channel': 'sms', 'days_before': 1, 'hour': '10:00', 'country_code': '213',
                'text': 'Le {date} à {heure}'}
        self.assertContains(self.client.post(reverse('reminders:settings'), data), 'Réglez d&#x27;abord')
        data.pop('automatic')
        self.assertContains(self.client.post(reverse('reminders:settings'), {**data, 'text': '{date} {heure} {nom}'}), 'Seuls')
        self.assertRedirects(self.client.post(reverse('reminders:settings'), data), reverse('reminders:list'))


PDF = base64.b64encode(b'%PDF-1.4 essai').decode()


class LabTests(Base):
    def setUp(self):
        super().setUp()
        self.visit = Consultation.objects.create(patient=self.patient, doctor=self.doctor, status='in_progress')
        self.glucose = MedicalTest.objects.create(name_fr='Glycémie test', unit='g/L')
        ReferenceRange.objects.create(medical_test=self.glucose, low='0.7', high='1.1', critical_high='4')
        self.potassium = MedicalTest.objects.create(name_fr='Kaliémie test', unit='mmol/L')
        self.order = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit)
        for test in (self.glucose, self.potassium):
            MedicalTestResult.objects.create(analyses_test=self.order, medical_test=test)
        self.client.force_login(self.secretary)

    def hl7(self, lines=None, order=None, name='FICTIF^ZOE', born='19700520', extra='', number='1'):
        lines = lines or ['NM|GLU^Glycémie test^LOCAL||1.30|g/L|0.7-1.1|H|||F', 'NM|K^Kaliémie test^LOCAL||4.1|mmol/L||N|||F']
        order = f'A{self.order.pk}' if order is None else order
        return '\r'.join([
            f'MSH|^~\\&|LIS|LABO X|||20260105||ORU^R01|M{number}|P|2.5', f'PID|1||77||{name}||{born}|F',
            f'OBR|1|{order}||BIO', *(f'OBX|{n}|{line}' for n, line in enumerate(lines, 1)), extra]).encode()

    def know(self):
        for code, test in (('LOCAL|GLU', self.glucose), ('LOCAL|K', self.potassium)):
            LabCode.objects.create(laboratory='LABO X', code=code, medical_test=test)

    def value(self, test):
        return self.order.test_results.get(medical_test=test)

    def waiting(self, content):
        message = receive(content)[0][0]
        message.refresh_from_db()
        self.assertEqual(message.status, 'pending')
        return message

    def test_certain_result_is_attached_alone(self):
        self.know()
        message = receive(self.hl7(extra=f'OBX|3|ED|CR^Compte rendu||^application^pdf^Base64^{PDF}||||||F'))[0][0]
        message.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual((message.status, message.automatic, message.order), ('attached', True, self.order))
        glucose = self.value(self.glucose)
        self.assertEqual((float(glucose.value), glucose.flag, glucose.unit), (1.3, 'high', 'g/L'))
        self.assertTrue(self.order.to_read)
        self.assertEqual(self.order.documents.count(), 1)
        self.assertEqual(receive(self.hl7(extra=f'OBX|3|ED|CR^Compte rendu||^application^pdf^Base64^{PDF}||||||F')), ([], 1))

    def test_any_doubt_waits_for_a_person(self):
        self.know()
        cases = [
            ({'name': 'AUTRE^ZOE'}, 'nom'), ({'born': '19700521'}, 'nom'), ({'order': ''}, 'numéro'), ({'order': '12'}, 'numéro'),
            ({'lines': ['NM|NA^Sodium^LOCAL||140|mmol/L|||||F']}, 'Sodium'),
            ({'lines': ['NM|GLU^G^LOCAL||1.3|g/L|||||P']}, 'définitif'),
            ({'lines': ['NM|GLU^G^LOCAL||1.3|g/L|||||F', 'NM|K^K^LOCAL||4|mmol/L|||||X']}, 'annule'),
            ({'lines': ['NM|GLU^G^LOCAL||1.3|g/L|||||F', 'NM|GLU^G^LOCAL||1.5|g/L|||||F']}, 'Deux résultats')]
        for number, (values, reason) in enumerate(cases):
            message = self.waiting(self.hl7(**values, number=str(number)))
            self.assertIn(reason, message.reason)
        self.assertFalse(self.order.test_results.filter(test_result__gt='').exists())
        receive(self.hl7(number='bon'))
        message = self.waiting(self.hl7(['NM|GLU^G^LOCAL||1.9|g/L|||||C'], number='corrige'))
        self.assertIn('a déjà un autre résultat', message.reason)

    def test_other_units_and_laboratory_alerts(self):
        self.know()
        receive(self.hl7(['NM|GLU^G^LOCAL||7.2|mmol/L|||||F', 'NM|K^K^LOCAL||7.1|mmol/L||HH|||F']))
        glucose, potassium = self.value(self.glucose), self.value(self.potassium)
        self.assertEqual((glucose.value, glucose.test_result), (None, '7.2 mmol/L'))
        self.assertEqual(potassium.flag, 'critical_high')
        self.assertIn("g/L", LabMessage.objects.get().comments)

    def test_person_attaches_and_codes_are_remembered(self):
        message = self.waiting(self.hl7())
        page = reverse('lab_import:detail', args=[message.pk])
        self.assertContains(self.client.get('/'), '1 compte rendu du laboratoire')
        self.assertContains(self.client.get(page), 'Proposée d')
        self.client.post(page, {'order': self.order.pk, 'test_0': self.glucose.pk, 'test_1': ''})
        message.refresh_from_db()
        self.assertEqual((message.status, message.handled_by), ('attached', self.secretary))
        self.assertIn('non repris', message.comments)
        self.assertFalse(self.value(self.potassium).test_result)
        self.assertEqual(LabCode.objects.get().medical_test, self.glucose)
        self.assertContains(self.client.get(reverse('analyses:analyses_test_detail', args=[self.order.pk])), 'non repris')
        self.assertTrue(AccessLog.objects.filter(page='lab_import:detail', patient_id=self.patient.pk).exists())

    def test_announced_order_is_proposed_first(self):
        other = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=self.visit)
        AnalysesTest.objects.filter(pk=self.order.pk).update(received_at=timezone.now())
        message = self.waiting(self.hl7())
        page = self.client.get(reverse('lab_import:detail', args=[message.pk]))
        self.assertEqual(page.context['order'], self.order)
        self.assertIn(other, page.context['orders'])

    def test_wrong_identity_needs_confirmation(self):
        message = self.waiting(self.hl7(name='AUTRE^NOM'))
        page = reverse('lab_import:detail', args=[message.pk])
        data = {'order': f'A{self.order.pk}', 'test_0': self.glucose.pk}
        self.client.post(page, data)
        message.refresh_from_db()
        self.assertEqual(message.status, 'pending')
        self.client.post(page, {**data, 'confirm_patient': 'on'})
        message.refresh_from_db()
        self.assertEqual(message.status, 'attached')

    def test_deleted_order_gives_the_message_back(self):
        self.know()
        message = receive(self.hl7())[0][0]
        self.client.force_login(self.doctor)
        self.client.post(reverse('analyses:analyses_test_delete', args=[self.order.pk]))
        message.refresh_from_db()
        self.assertEqual((message.status, message.order), ('pending', None))
        self.assertEqual(self.client.get(reverse('lab_import:detail', args=[message.pk])).status_code, 200)

    def test_deleted_patient_takes_the_messages_away(self):
        from medical_records.services import delete_patient_permanently
        self.know()
        message = receive(self.hl7())[0][0]
        storage, name = message.file.storage, message.file.name
        with self.captureOnCommitCallbacks(execute=True):
            delete_patient_permanently(self.patient)
        self.assertFalse(LabMessage.objects.exists())
        self.assertFalse(storage.exists(name))

    def test_reject_and_reopen(self):
        message = self.waiting(self.hl7())
        self.client.post(reverse('lab_import:reject', args=[message.pk]))
        self.client.post(reverse('lab_import:reopen', args=[message.pk]))
        message.refresh_from_db()
        self.assertEqual(message.status, 'pending')

    def test_hl7_details(self):
        report = lab.parse_hl7(self.hl7([
            'SN|A^CRP||<^5|mg/L|||||F', 'NM|B^Plaquettes||250|10^9/L|||||F', 'FT|C^Texte||ligne 1\\.br\\a \\T\\ b|||||F',
        ], extra='NTE|1||hémolysé').decode())
        self.assertEqual([line.text for line in report.lines[:2]], ['<5 mg/L', '250 10^9/L'])
        self.assertEqual(report.lines[2].value, 'ligne 1\na & b')
        self.assertEqual(report.lines[2].comment, 'hémolysé')
        self.assertEqual(lab.read_file(self.hl7(name='BÉNI^ZOÉ').decode().encode('cp1252'))[0][3].last_name, 'BÉNI')
        self.assertEqual(len(lab.read_file(self.hl7() + b'\r' + self.hl7(number='2'))), 2)
        for bad in (b'bonjour', b'{"a": 1}', b'{', b'[]', b'{"resourceType": "Bundle", "entry": 3}', b'MSH',
                    self.hl7().replace(b'ORU^R01', b'ADT^A01'), self.hl7().replace(b'PID|', b'ZZZ|')):
            with self.assertRaises(lab.UnreadableMessage):
                lab.read_file(bad)

    def fhir(self, **report):
        code = {'coding': [{'system': 'http://loinc.org', 'code': '2345-7'}], 'text': 'Glycémie test'}
        return json.dumps({'resourceType': 'Bundle', 'entry': [
            {'resource': {'resourceType': 'Patient', 'id': 'p', 'gender': 'female', 'birthDate': '1970-05-20',
                          'name': [{'family': 'Fictif', 'given': ['Zoé']}]}},
            {'resource': {'resourceType': 'Observation', 'id': 'o', 'status': 'final', 'code': code,
                          'interpretation': [{'coding': [{'code': 'H'}]}],
                          'valueQuantity': {'value': 1.30, 'unit': 'g/L'}}},
            {'resource': {'resourceType': 'DiagnosticReport', 'id': 'r', 'status': 'final',
                          'subject': {'reference': 'Patient/p'}, 'result': [{'reference': 'Observation/o'}],
                          'basedOn': [{'identifier': {'value': f'A{self.order.pk}'}}],
                          'performer': [{'display': 'LABO Y'}],
                          'presentedForm': [{'contentType': 'application/pdf', 'data': PDF}], **report}}]}).encode()

    def test_fhir(self):
        LabCode.objects.create(laboratory='LABO Y', code='http://loinc.org|2345-7', medical_test=self.glucose)
        message = receive(self.fhir())[0][0]
        message.refresh_from_db()
        self.assertEqual(message.status, 'attached', message.reason)
        self.assertEqual((self.value(self.glucose).flag, self.order.documents.count()), ('high', 1))
        self.waiting(self.fhir(status='preliminary'))
        self.waiting(self.fhir(result=[{'reference': 'Observation/absent'}]))

    def test_inbox_folder(self):
        self.know()
        inbox = self.folder / 'labo'
        inbox.mkdir()
        for name, content, age in (('a.hl7', self.hl7(), 60), ('b.txt', b'rien', 60), ('c.hl7', self.hl7(number='9'), 0)):
            (inbox / name).write_bytes(content)
            os.utime(inbox / name, (time.time() - age,) * 2)
        with override_settings(LAB_INBOX=str(inbox)), self.assertLogs('lab_import.services', 'WARNING'):
            self.assertEqual(read_inbox(), 1)
            self.assertContains(self.client.get(reverse('lab_import:list')), 'b.txt')
        self.assertTrue((inbox / 'traites/a.hl7').exists() and (inbox / 'illisibles/b.txt').exists() and (inbox / 'c.hl7').exists())

    def test_upload_page_and_roles(self):
        page = reverse('lab_import:list')
        self.client.post(page, {'files': [SimpleUploadedFile('a.hl7', self.hl7()), SimpleUploadedFile('b.hl7', b'x')]})
        message = LabMessage.objects.get()
        request = RequestFactory().get('/')
        request.user = self.secretary
        response = patient_file(request, message.file.name, self.folder / 'media')
        self.assertEqual(response['Content-Disposition'], 'attachment')
        response.file_to_stream.close()
        self.assertEqual(self.client.get(reverse('lab_import:codes')).status_code, 403)
        accountant = UserProfile.objects.create_user('accountant', password='x', user_type='accountant')
        self.client.force_login(accountant)
        for url in (page, reverse('lab_import:detail', args=[message.pk]), message.file.url, reverse('reminders:list')):
            self.assertEqual(self.client.get(url).status_code, 403)


class OnlineTests(Base):
    def test_installable_application(self):
        self.client.logout()
        manifest = self.client.get('/manifest.webmanifest').json()
        self.assertEqual((manifest['display'], manifest['start_url']), ('standalone', '/'))
        worker = self.client.get('/sw.js')
        self.assertTrue(worker['Content-Type'].startswith('text/javascript'))
        self.assertNotIn(b'%(', worker.content)
        self.assertEqual(self.client.get('/offline/').status_code, 200)
        self.assertContains(self.client.get(reverse('accounts:login')), 'manifest.webmanifest')

    def test_printed_request_carries_its_number(self):
        from documents.engine import build
        visit = Consultation.objects.create(patient=self.patient, doctor=self.doctor)
        order = AnalysesTest.objects.create(doctor=self.doctor, patient=self.patient, consultation=visit)
        document = build('analysis', order, self.doctor)
        self.assertTrue(any(f'A{order.pk},' in (block.text or '') for block in document.blocks))


class DumpTests(AllowFiles, TransactionTestCase):
    """Copie réelle de la base, hors transaction, comme en production."""

    def test_dump_of_the_real_engine(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        Patient.objects.create(first_name='Zoé', last_name='F', date_of_birth=date(1970, 5, 20), gender='female')
        path = Path(folder) / 'copie.sqlite3'
        self.assertEqual(dump_to_sqlite(path)['medical_records_patient'], 1)
        with sqlite_database(path) as alias:
            self.assertEqual(Patient.objects.using(alias).get().first_name, 'Zoé')
        self.assertIn(connection.vendor, ('sqlite', 'postgresql'))
