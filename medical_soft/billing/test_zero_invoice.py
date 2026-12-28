"""Une consultation ne finit plus à 0 DA par oubli."""
from datetime import date
from importlib import import_module

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from medical_records.models import Consultation, ConsultationAct, Insurer, InsurerPrice, MedicalAct, Patient

from .models import Invoice


class ZeroInvoiceTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.doctor = users.create_user('medecin', password='x', user_type='doctor')
        self.nurse = users.create_user('infirmier', password='x', user_type='nurse')
        self.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', date_of_birth=date(1950, 1, 1), gender='male')
        self.act = MedicalAct.objects.create(name='Consultation', price=2000, add_on_start=True)
        self.ecg = MedicalAct.objects.create(name='ECG', price=1500)
        self.client.force_login(self.doctor)

    def start(self):
        response = self.client.post(reverse('medical_records:start_consultation', args=[self.patient.pk]))
        self.said = ' '.join(str(message) for message in get_messages(response.wsgi_request))
        return Consultation.objects.latest('pk')

    def page(self, visit):
        return reverse('medical_records:consultation_page', args=[visit.pk])

    def send(self, visit, action, **data):
        response = self.client.post(self.page(visit), {'action': action, **data})
        self.said = ' '.join(str(message) for message in get_messages(response.wsgi_request))
        return response

    def test_chosen_act_is_added_and_billed(self):
        visit = self.start()
        self.assertEqual([act.medical_act for act in visit.consultationact_set.all()], [self.act])
        self.assertRegex(self.client.get(self.page(visit)).content.decode(), r'la facture de 2.000,00 DA sera créée')
        self.send(visit, 'end_consultation')
        self.assertEqual(Invoice.objects.get().total_amount, 2000)

    def test_insurer_price_is_used(self):
        self.patient.insurer = Insurer.objects.create(name='Organisme')
        self.patient.save()
        InsurerPrice.objects.create(medical_act=self.act, insurer=self.patient.insurer, price=800)
        self.assertEqual(self.start().consultationact_set.get().price, 800)

    def test_act_without_price_is_not_added(self):
        MedicalAct.objects.update(price=None)
        self.assertFalse(self.start().consultationact_set.exists())

    def test_removed_act_warns_before_and_after_the_end(self):
        visit = self.start()
        self.send(visit, 'remove_act', act=visit.consultationact_set.get().pk)
        self.assertContains(self.client.get(self.page(visit)), 'Terminer avec une facture de 0 DA ?')
        self.send(visit, 'end_consultation')
        self.assertIn('est à 0 DA', self.said)

    def test_act_is_removed_only_by_the_doctor_and_only_before_the_end(self):
        visit = self.start()
        line = visit.consultationact_set.get().pk
        self.client.force_login(self.nurse)
        self.assertNotContains(self.client.get(self.page(visit)), 'value="remove_act"')
        self.assertEqual(self.send(visit, 'remove_act', act=line).status_code, 403)
        self.client.force_login(self.doctor)
        self.send(visit, 'end_consultation')
        self.send(visit, 'remove_act', act=line)
        self.assertTrue(ConsultationAct.objects.filter(pk=line).exists())

    def test_act_of_another_visit_or_bad_number_is_ignored(self):
        other = Consultation.objects.create(patient=self.patient, doctor=self.doctor, status='completed')
        line = ConsultationAct.objects.create(consultation=other, medical_act=self.ecg, price=1500)
        visit = self.start()
        for number in (line.pk, 'x', ''):
            self.assertEqual(self.send(visit, 'remove_act', act=number).status_code, 302)
        self.assertEqual(ConsultationAct.objects.count(), 2)

    def test_visit_opened_by_mistake_is_never_billed(self):
        self.start()
        self.start()
        self.assertFalse(Invoice.objects.exists())
        self.assertIn('était vide', self.said)
        self.assertEqual(Consultation.objects.filter(status='in_progress').count(), 1)

    def test_visit_with_any_work_is_billed_when_another_starts(self):
        work = [
            lambda visit: Consultation.objects.filter(pk=visit.pk).update(glycemia='1.1'),
            lambda visit: Consultation.objects.filter(pk=visit.pk).update(pain=0),
            lambda visit: Consultation.objects.filter(pk=visit.pk).update(diagnosis='Toux'),
            lambda visit: visit.prescriptions.create(patient=self.patient, doctor=self.doctor),
            lambda visit: self.send(visit, 'add_act', medical_act=self.act.pk),
        ]
        for number, do in enumerate(work, 1):
            do(self.start())
            self.start()
            self.assertEqual(Invoice.objects.count(), number)
            Consultation.objects.filter(status='in_progress').delete()

    def test_update_chooses_the_only_priced_consultation_act(self):
        choose = import_module('medical_records.migrations.0022_automatic_acts').choose_consultation_act
        MedicalAct.objects.update(add_on_start=False)
        choose(apps, None)
        self.assertEqual(list(MedicalAct.objects.filter(add_on_start=True)), [self.act])
        MedicalAct.objects.update(add_on_start=False)
        MedicalAct.objects.create(name='consultation', price=500)
        choose(apps, None)
        self.assertFalse(MedicalAct.objects.filter(add_on_start=True).exists())
