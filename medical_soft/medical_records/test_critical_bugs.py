"""Un test au moins pour chacun des 7 bugs critiques (C1 à C7)."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from analyses.models import AnalysesTest, MedicalTest, MedicalTestResult
from billing.models import Invoice, InvoiceItem
from billing.services import add_payment
from medical_records.models import Consultation, ConsultationAct, MedicalAct, MedicalHistory, Medicine, Patient


class CriticalBugsTests(TestCase):
    def setUp(self):
        self.doctor = UserProfile.objects.create_user('doc', password='x', user_type='doctor')
        self.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=date(1950, 1, 1), gender='male')
        self.act = MedicalAct.objects.create(name='ECG', price=2000)
        self.free = MedicalAct.objects.create(name='Sans prix')
        self.client.force_login(self.doctor)

    def consultation(self, *acts):
        consultation = Consultation.objects.create(
            patient=self.patient, doctor=self.doctor, status='in_progress')
        for act in acts:
            ConsultationAct.objects.create(consultation=consultation, medical_act=act, price=act.price)
        return consultation

    def end(self, consultation):
        return self.client.post(
            reverse('medical_records:consultation_page', args=[consultation.pk]), {'action': 'end_consultation'})

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    # C1
    def test_score2_op_is_disabled(self):
        url = reverse('riskcalculation:calculate_score2_op', args=[self.consultation().pk])
        data = {'age': 75, 'sex': 'male', 'sbp': 120, 'region': 'high'}
        for response in (self.client.get(url), self.client.post(url, data)):
            self.assertContains(response, 'Calculateur désactivé')
            self.assertNotContains(response, '10-Year CVD Risk')

    # C2
    def test_medical_history_tab_saves_and_updates(self):
        url = reverse('medical_records:patient_edit', args=[self.patient.pk])
        for value in ('Pénicilline', 'Aspirine'):
            response = self.client.post(url, {'medical_history_form_submitted': '1', 'allergies': value})
            self.assertRedirects(response, reverse('medical_records:patient_detail', args=[self.patient.pk]))
            self.assertEqual(MedicalHistory.objects.get().allergies, value)

    def test_profile_tab_still_saves(self):
        MedicalHistory.objects.create(patient=self.patient, allergies='Aspirine')
        self.client.post(reverse('medical_records:patient_edit', args=[self.patient.pk]), {
            'first_name': 'Nouveau', 'last_name': 'Fictif', 'date_of_birth': '1950-01-01', 'gender': 'male'})
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.first_name, 'Nouveau')
        self.assertEqual(MedicalHistory.objects.get().allergies, 'Aspirine')

    # C3
    def test_revenue_counts_discount_once(self):
        invoice = Invoice.objects.create(
            consultation=self.consultation(), patient=self.patient, total_amount=2000, discount_amount=500)
        add_payment(invoice, 1500, 'cash', self.doctor)
        context = self.client.get(reverse('billing:revenue_report')).context
        for name in ('daily_revenue_list', 'weekly_revenue_list', 'monthly_revenue_list'):
            self.assertEqual(sum(row['total_revenue'] for row in context[name]), Decimal(1500), name)

    # C4
    def test_ending_twice_keeps_one_invoice(self):
        consultation = self.consultation(self.act)
        self.end(consultation)
        ended_at = Consultation.objects.get(pk=consultation.pk).ended_at
        response = self.end(consultation)
        self.assertEqual(response.status_code, 302)
        self.assertIn('déjà terminée', self.messages_of(response))
        self.assertEqual(Invoice.objects.get().total_amount, 2000)
        self.assertEqual(InvoiceItem.objects.count(), 1)
        self.assertEqual(Consultation.objects.get(pk=consultation.pk).ended_at, ended_at)

    # C5
    def test_unpriced_act_blocks_ending_until_price_is_set(self):
        consultation = self.consultation(self.act, self.free)
        response = self.end(consultation)
        self.assertIn('Sans prix', self.messages_of(response))
        consultation.refresh_from_db()
        self.assertEqual(consultation.status, 'in_progress')
        self.assertFalse(Invoice.objects.exists())

        MedicalAct.objects.filter(pk=self.free.pk).update(price=0)
        self.end(consultation)
        consultation.refresh_from_db()
        self.assertEqual(consultation.status, 'completed')
        self.assertEqual(Invoice.objects.get().total_amount, 2000)
        self.assertEqual(InvoiceItem.objects.count(), 2)

    def test_failure_leaves_nothing_half_saved(self):
        consultation = self.consultation(self.act)
        with patch('billing.services.InvoiceItem.objects.bulk_create', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.end(consultation)
        consultation.refresh_from_db()
        self.assertEqual(consultation.status, 'in_progress')
        self.assertFalse(Invoice.objects.exists())

    def test_catalogue_requires_a_price(self):
        url = reverse('dashboard:medicalact_create')
        for price in ('', '-5'):
            self.client.post(url, {'name': 'Echo', 'price': price})
            self.assertFalse(MedicalAct.objects.filter(name='Echo').exists())
        self.client.post(url, {'name': 'Echo', 'price': '0'})
        self.assertTrue(MedicalAct.objects.filter(name='Echo', price=0).exists())

    # C6
    def test_starting_a_new_consultation_bills_the_open_one(self):
        previous = self.consultation(self.act)
        response = self.client.post(reverse('medical_records:start_consultation', args=[self.patient.pk]))
        self.assertIn('facture', self.messages_of(response))
        previous.refresh_from_db()
        self.assertEqual(previous.status, 'completed')
        self.assertEqual(previous.invoice.total_amount, 2000)
        self.assertEqual(Consultation.objects.filter(status='in_progress').count(), 1)

    def test_starting_over_an_empty_consultation_creates_no_invoice(self):
        self.consultation()
        self.client.post(reverse('medical_records:start_consultation', args=[self.patient.pk]))
        self.assertFalse(Invoice.objects.exists())

    def test_starting_over_an_unpriced_consultation_goes_back_to_it(self):
        previous = self.consultation(self.free)
        response = self.client.post(reverse('medical_records:start_consultation', args=[self.patient.pk]))
        self.assertRedirects(response, reverse('medical_records:consultation_page', args=[previous.pk]))
        self.assertEqual(Consultation.objects.count(), 1)

    # C7
    def test_used_analysis_cannot_be_deleted(self):
        used, unused = MedicalTest.objects.create(name_fr='Urée'), MedicalTest.objects.create(name_fr='TSH')
        order = AnalysesTest.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation())
        MedicalTestResult.objects.create(analyses_test=order, medical_test=used, test_result='0.3')
        response = self.client.post(reverse('dashboard:medicaltest_delete', args=[used.pk]))
        self.assertRedirects(response, reverse('dashboard:medicaltest_list'))
        self.assertIn('suppression impossible', self.messages_of(response))
        self.assertEqual(MedicalTestResult.objects.get().test_result, '0.3')
        response = self.client.post(reverse('dashboard:medicaltest_delete', args=[unused.pk]))
        self.assertIn('Analyse supprimée.', self.messages_of(response))
        self.assertFalse(MedicalTest.objects.filter(pk=unused.pk).exists())
        # Supprimer la demande elle-même reste possible.
        order.delete()
        self.assertFalse(MedicalTestResult.objects.exists())

    def test_invoiced_act_cannot_be_deleted(self):
        self.end(self.consultation(self.act))
        response = self.client.post(reverse('dashboard:medicalact_delete', args=[self.act.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(MedicalAct.objects.filter(pk=self.act.pk).exists())

    def test_medicine_deletion_still_works(self):
        medicine = Medicine.objects.create(Nom='Test')
        self.client.post(reverse('dashboard:medicine_delete', args=[medicine.pk]))
        self.assertFalse(Medicine.objects.exists())
