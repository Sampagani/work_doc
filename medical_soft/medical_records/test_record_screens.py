"""Accueil, en-tête du dossier et page de consultation."""
from datetime import date, timedelta
from types import SimpleNamespace

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from dashboard.home import todo_list
from medical_records.models import Consultation, Patient
from messaging.models import Task


class RecordScreensTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create = UserProfile.objects.create_user
        cls.users = {role: create(role, user_type=role) for role in ('doctor', 'nurse', 'secretary', 'accountant')}
        cls.doctor = cls.users['doctor']
        cls.patient = Patient.objects.create(
            first_name='Zoé', last_name='Fictif', date_of_birth=date(1970, 1, 1), gender='female', height=170)
        cls.detail = reverse('medical_records:patient_detail', args=[cls.patient.pk])

    def setUp(self):
        self.client.force_login(self.doctor)

    def visit(self, days=0, status='completed', **fields):
        visit = Consultation.objects.create(patient=self.patient, doctor=self.doctor, status=status, **fields)
        Consultation.objects.filter(pk=visit.pk).update(started_at=timezone.now() - timedelta(days=days))
        return visit

    def page(self, visit):
        return reverse('medical_records:consultation_page', args=[visit.pk])

    # En-tête et onglets
    def test_start_or_resume_but_never_both(self):
        start = reverse('medical_records:start_consultation', args=[self.patient.pk])
        self.assertContains(self.client.get(self.detail), f'action="{start}"')
        visit = self.visit(status='in_progress')
        # Commencer une autre visite terminerait et facturerait celle-ci.
        page = self.client.get(self.detail)
        self.assertNotContains(page, f'action="{start}"')
        self.assertContains(page, 'Reprendre la consultation')
        self.assertContains(page, self.page(visit))

    def test_nobody_starts_a_visit_of_an_archived_patient(self):
        Patient.objects.filter(pk=self.patient.pk).update(archived_at=timezone.now())
        self.assertNotContains(self.client.get(self.detail), 'Commencer une consultation')

    def test_only_the_doctor_ends_an_open_visit(self):
        visit = self.visit(status='in_progress')
        end = 'value="end_consultation"'
        self.assertContains(self.client.get(self.page(visit)), end, count=1)
        self.client.force_login(self.users['nurse'])
        self.assertNotContains(self.client.get(self.page(visit)), end)
        self.client.force_login(self.doctor)
        self.assertNotContains(self.client.get(self.page(self.visit(days=2))), end)

    def test_same_tabs_on_every_page_of_the_record(self):
        visit = self.visit()
        pages = {
            'Résumé': self.detail, 'Consultation': self.page(visit),
            'Dossier complet': reverse('medical_records:patient_timeline', args=[self.patient.pk]),
            'Ordonnances': reverse('prescriptions:prescription_list', args=[visit.pk]),
            'Analyses': reverse('analyses:patient_analyses_list', args=[visit.pk]),
            'Documents': reverse('documents:patient_documents', args=[self.patient.pk]),
            'Factures': reverse('billing:patient_invoice_list', args=[self.patient.pk])}
        for label, url in pages.items():
            with self.subTest(label):
                page = self.client.get(url)
                self.assertContains(page, f'<a href="{url}" aria-current="page">{label}</a>', html=True)
                for other in pages.values():
                    self.assertContains(page, f'<a href="{other}"')

    def test_accountant_sees_no_medical_link(self):
        self.visit()
        self.client.force_login(self.users['accountant'])
        page = self.client.get(reverse('billing:patient_invoice_list', args=[self.patient.pk]))
        self.assertNotContains(page, 'record-tabs')
        self.assertNotContains(page, '/medical/')

    # Constantes
    def test_last_known_value_is_shown_even_if_a_visit_skipped_it(self):
        self.visit(days=30, blood_pressure='142/88', weight='80')
        self.visit(days=10, weight='79')
        visit = self.visit(status='in_progress', weight='76')
        self.visit(days=-1, blood_pressure='99/60')  # après cette visite : ne compte pas
        rows = {row['name']: row for row in self.client.get(self.page(visit)).context['vitals']}
        self.assertEqual((rows['blood_pressure']['last'], rows['weight']['last']), ('142/88', '79'))
        self.assertIsNone(rows['spo2']['last'])

    def test_bmi_category_is_for_adults_only(self):
        visit = self.visit(weight='76')
        self.assertContains(self.client.get(self.page(visit)), 'IMC 26,3, surpoids.')
        Patient.objects.filter(pk=self.patient.pk).update(date_of_birth=timezone.localdate() - timedelta(days=3650))
        page = self.client.get(self.page(visit))
        self.assertEqual(page.context['bmi'], {'value': 26.3, 'category': ''})

    # Accueil
    def test_most_serious_first(self):
        now, today = timezone.now(), timezone.localdate()

        def order(pk, critical=False, urgent=False):
            return SimpleNamespace(pk=pk, has_critical=critical, urgent=urgent, patient=self.patient, received_at=now,
                                   test_results=SimpleNamespace(all=list), get_kind_display=lambda: 'Analyses')

        def task(day):
            return Task.objects.create(title='Rappeler', assigned_to=self.doctor, created_by=self.doctor, due_on=day)

        items = todo_list({
            'results': [order(1), order(2, urgent=True), order(3, critical=True)],
            'my_tasks': [task(today), task(today - timedelta(days=1))],
            'ending_treatments': [SimpleNamespace(pk=1, treatment_until=today + timedelta(days=3))]}, today)
        self.assertEqual([item['pill'] for item in items], [
            'Critique', 'En retard', 'Urgent', f'Avant le {today + timedelta(days=3):%d/%m}', "Aujourd'hui", 'À lire'])

    def test_home_shows_my_visit_and_the_forgotten_ones(self):
        self.visit(days=3, status='in_progress')
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'Aucune consultation en cours')
        self.assertContains(home, 'jamais terminée')
        mine = self.visit(status='in_progress')
        home = self.client.get(reverse('home'))
        self.assertEqual(home.context['main_visit'], mine)
        self.assertContains(home, 'Reprendre la consultation')

    def test_long_list_is_folded_not_cut(self):
        for number in range(10):
            Task.objects.create(title=f'Tâche {number}', assigned_to=self.doctor, created_by=self.doctor,
                                due_on=timezone.localdate())
        home = self.client.get(reverse('home'))
        self.assertContains(home, 'Voir les 2 suivants')
        self.assertContains(home, 'Marquer comme fait', count=10)
