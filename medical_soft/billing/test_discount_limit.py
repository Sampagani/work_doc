"""Remise limitée pour ceux qui ne sont ni médecin ni administrateur."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import ClinicSettings
from medical_records.models import Consultation, Patient

from .models import Invoice


class DiscountLimitTests(TestCase):
    def setUp(self):
        create = get_user_model().objects.create_user
        self.users = {role: create(role, password='x', user_type=role)
                      for role in ('doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        self.users['admin'] = create('admin', password='x', user_type='secretary', is_staff=True)
        patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=date(1950, 1, 1), gender='male')
        visit = Consultation.objects.create(patient=patient, doctor=self.users['doctor'], status='completed')
        self.invoice = Invoice.objects.create(consultation=visit, patient=patient, total_amount=2000)
        self.page = reverse('billing:invoice_detail', args=[self.invoice.pk])

    def give(self, role, amount, unit='amount'):
        """Remise de la facture après la demande de cette personne."""
        self.client.force_login(self.users[role])
        self.response = self.client.post(self.page, {
            'action': 'discount', 'discount_amount': amount, 'discount_unit': unit, 'reason': 'Famille'}, follow=True)
        self.invoice.refresh_from_db()
        return self.invoice.discount_amount

    def limit(self, percent):
        ClinicSettings.objects.update_or_create(pk=1, defaults={'staff_discount_percent': percent})

    def test_staff_stops_at_the_limit_in_dinars_and_percent(self):
        for role in ('secretary', 'nurse', 'accountant'):
            self.assertEqual(self.give(role, '200'), 200)
            self.assertEqual(self.give(role, '200,01'), 200)
            self.assertContains(self.response, 'demandez au médecin. Rien')
            self.assertEqual(self.give(role, '11', 'percent'), 200)
            self.assertEqual(self.give(role, '0'), 0)
            self.assertEqual(self.give(role, '10', 'percent'), 200)

    def test_doctors_and_administrator_have_no_limit(self):
        self.limit(0)
        for role in ('doctor', 'replacement', 'admin'):
            self.assertEqual(self.give(role, '100', 'percent'), 2000)
            self.assertNotContains(self.response, 'data-limit')
            self.assertEqual(self.give(role, '0'), 0)

    def test_higher_discount_of_the_doctor_can_only_go_down(self):
        self.give('doctor', '1000')
        self.assertEqual(self.give('secretary', '1001'), 1000)
        self.assertEqual(self.give('secretary', '900'), 900)
        self.assertEqual(self.give('secretary', '1000'), 900)

    def test_zero_closes_the_form_and_hundred_opens_everything(self):
        self.limit(0)
        self.assertEqual(self.give('secretary', '1'), 0)
        self.assertContains(self.response, 'Seul le médecin peut accorder une remise.')
        self.assertNotContains(self.response, 'id="discount-form"')
        self.limit(100)
        self.assertEqual(self.give('secretary', '2000'), 2000)

    def test_setting_is_saved_by_the_administrator(self):
        self.client.force_login(self.users['admin'])
        page = reverse('dashboard:clinic_settings')
        form = self.client.get(page).context['form']
        data = {name: value for name, value in form.initial.items() if value not in (None, False)}
        data.update(opening_time='09:00', closing_time='17:00')
        for value, kept in (('25', 25), ('101', 25)):
            self.client.post(page, {**data, 'staff_discount_percent': value})
            self.assertEqual(ClinicSettings.load().staff_discount_percent, kept)
