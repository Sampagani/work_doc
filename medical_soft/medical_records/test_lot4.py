"""Lot 4 : analyses, alertes, scores et catalogues."""
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module

from django.apps import apps
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.audit import _find_by_file
from accounts.models import UserProfile
from analyses.common import install_common_tests
from analyses.models import AnalysesTest, LabDocument, MedicalTest, MedicalTestResult, ReferenceRange, TestPanel
from analyses.services import (
    ckd_epi_2021, kidney_function, latest_value, read_number, result_series, save_results, unread_orders)
from prescriptions.models import Prescription, PrescriptionItem, SafetyRule
from prescriptions.safety import find_alerts, import_rules
from riskcalculation.models import RiskAssessment
from riskcalculation.risk_calculators import calculate_score2, calculate_score2_diabetes, cha2ds2_vasc

from .medicine_import import import_medicines
from .models import ECG, Consultation, Medicine, Patient, Problem
from .services import delete_patient_permanently
from .tables import TableError

PDF = b'%PDF-1.4\n%test\n'
RULES = ('type;dci;autre;niveau;message\n'
         'Interaction;warfarine;aspirine;Contre-indiqué;Risque de saignement.\n'
         'Interaction;warfarine;paracetamol;Précaution;Surveiller INR.\n'
         'Contre-indication;propranolol;J45;Déconseillé;Bronchospasme.\n').encode()


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.doctor = UserProfile.objects.create_user('doc', password='x', user_type='doctor')
        cls.nurse = UserProfile.objects.create_user('inf', password='x', user_type='nurse')
        cls.admin = UserProfile.objects.create_user('chef', password='x', user_type='doctor', is_staff=True)
        cls.patient = Patient.objects.create(
            first_name='Test', last_name='Fictif', gender='male', smoking='current',
            date_of_birth=timezone.localdate().replace(day=1) - timedelta(days=365 * 55))
        cls.consultation = Consultation.objects.create(
            patient=cls.patient, doctor=cls.doctor, status='in_progress', blood_pressure='150/90')

    def setUp(self):
        self.client.force_login(self.doctor)

    def order(self, *tests, patient=None, **fields):
        order = AnalysesTest.objects.create(
            doctor=self.doctor, patient=patient or self.patient, consultation=self.consultation, **fields)
        return order, [MedicalTestResult.objects.create(analyses_test=order, medical_test=test) for test in tests]

    def result(self, test, text, **fields):
        order, (result,) = self.order(test, **fields)
        save_results(order, {result.pk: text})
        result.refresh_from_db()
        return result

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class AnalysesTests(Base):
    def make_test(self, **ranges):
        test = MedicalTest.objects.create(name_fr='Potassium', unit='mmol/L')
        ReferenceRange.objects.create(medical_test=test, **{
            'critical_low': 2.8, 'low': 3.5, 'high': 5.1, 'critical_high': 6.2, **ranges})
        return test

    def test_numbers_are_read_and_foreign_units_are_refused(self):
        for text, expected in (('4,2', Decimal('4.2')), ('4.2 mmol/l', Decimal('4.2')), ('1 250', Decimal('1250'))):
            self.assertEqual(read_number(text, 'mmol/L'), (expected, ''), text)
        for text in ('négatif', '< 0,5', '', None, '4/5', '1,2,3'):
            self.assertIsNone(read_number(text, 'mmol/L')[0], text)
        self.assertEqual(read_number('4,2 mg/L', 'mmol/L'), (None, 'mg/L'))

    def test_flags_at_the_limits(self):
        test = self.make_test()
        for text, flag in (('2,79', 'critical_low'), ('2,8', 'low'), ('3,49', 'low'), ('3,5', 'normal'),
                           ('5,1', 'normal'), ('5,2', 'high'), ('6,2', 'high'), ('6,3', 'critical_high')):
            self.assertEqual(self.result(test, text).flag, flag, text)
        self.assertEqual(self.result(test, 'hémolysé').flag, '')

    def test_range_follows_sex_and_age(self):
        test = MedicalTest.objects.create(name_fr='Hémoglobine', unit='g/dL')
        for sex, low in (('', 11), ('male', 13), ('female', 12)):
            ReferenceRange.objects.create(medical_test=test, sex=sex, age_min=18, low=low)
        self.assertEqual(self.result(test, '12,5').flag, 'low')
        Patient.objects.filter(pk=self.patient.pk).update(gender='female')
        self.patient.refresh_from_db()
        self.assertEqual(self.result(test, '12,5').flag, 'normal')
        Patient.objects.filter(pk=self.patient.pk).update(date_of_birth=timezone.localdate() - timedelta(days=3000))
        self.patient.refresh_from_db()
        self.assertEqual(self.result(test, '12,5').flag, '')  # aucune borne pour un enfant

    def test_changing_the_catalogue_keeps_old_results(self):
        test = self.make_test()
        result = self.result(test, '5')
        test.ranges.update(high=4)
        test.unit = 'mEq/L'
        test.save()
        result.refresh_from_db()
        self.assertEqual((result.flag, result.display, result.normal_text), ('normal', '5 mmol/L', '3,5 à 5,1 mmol/L'))

    def test_statuses_and_reading(self):
        test, other = self.make_test(), MedicalTest.objects.create(name_fr='CRP')
        order, (first, second) = self.order(test, other)
        get = lambda: AnalysesTest.objects.get(pk=order.pk)
        self.assertEqual(get().status, 'requested')
        url = reverse('analyses:analyses_test_update_results', args=[order.pk])
        self.client.force_login(self.nurse)
        page = self.client.post(url, {f'test_result_{first.pk}': '7', 'mark_read': '1'})
        self.assertIn('Valeur critique', self.messages_of(page))
        self.assertEqual(get().status, 'partial')  # l'infirmier ne marque pas comme lu
        read = reverse('analyses:analyses_test_read', args=[order.pk])
        self.assertEqual(self.client.post(read).status_code, 403)
        self.assertEqual(list(unread_orders()), [order])

        self.client.force_login(self.doctor)
        stale = get().received_at.isoformat()
        self.client.post(url, {f'test_result_{second.pk}': '3'})
        self.assertEqual(get().status, 'received')
        self.client.post(read, {'received_at': stale})
        self.assertEqual(get().status, 'received')  # un résultat est arrivé entre-temps
        self.client.post(read, {'received_at': get().received_at.isoformat()})
        self.assertEqual((get().status, get().read_by), ('read', self.doctor))
        self.assertEqual(list(unread_orders()), [])
        self.client.post(url, {f'test_result_{first.pk}': '7', f'test_result_{second.pk}': '3'})
        self.assertEqual(get().status, 'read')  # rien n'a changé
        self.client.post(url, {f'test_result_{first.pk}': '4'})
        self.assertEqual(get().status, 'received')  # corrigé : à relire

    def test_home_puts_critical_results_first(self):
        test = self.make_test()
        normal, urgent = self.result(test, '4'), self.result(test, '4', urgent=True)
        critical = self.result(test, '9')
        orders = [r.analyses_test_id for r in (critical, urgent, normal)]
        self.assertEqual([order.pk for order in self.client.get(reverse('home')).context['results']], orders)
        self.assertContains(self.client.get(reverse('analyses:unread_list')), 'Critique')

    def test_lab_and_imaging_become_two_orders(self):
        lab = self.make_test()
        echo = MedicalTest.objects.create(name_fr='Échocardiographie', category='imaging')
        url = reverse('analyses:analyses_test_create', args=[self.consultation.pk])
        self.assertContains(self.client.post(url, {}), 'Cochez au moins')
        self.client.post(url, {'medical_tests': [lab.pk, echo.pk], 'urgent': 'on', 'notes': 'Souffle ?'})
        orders = {order.kind: order for order in AnalysesTest.objects.all()}
        self.assertEqual(set(orders), {'lab', 'imaging'})
        page = self.client.get(reverse('analyses:print_analyses_test', args=[orders['imaging'].pk]))
        for text in ('IMAGERIE - URGENT', 'Échocardiographie', 'Souffle ?'):
            self.assertContains(page, text)
        self.assertNotContains(page, 'Potassium')

    def test_lab_document(self):
        order, (result,) = self.order(self.make_test())
        url = reverse('analyses:analyses_test_update_results', args=[order.pk])
        self.client.post(url, {'documents': SimpleUploadedFile('x.exe', b'MZ')})
        self.assertFalse(LabDocument.objects.exists())
        self.client.post(url, {'documents': SimpleUploadedFile('labo.pdf', PDF, 'application/pdf')})
        document = LabDocument.objects.get()
        order = AnalysesTest.objects.get(pk=order.pk)
        self.assertEqual(order.status, 'received')
        self.assertEqual(_find_by_file(document.file.name), self.patient)  # l'ouverture est notée au journal
        path, storage = document.file.name, document.file.storage
        self.client.force_login(self.nurse)
        delete = reverse('analyses:document_delete', args=[document.pk])
        self.assertEqual(self.client.post(delete).status_code, 403)
        self.client.force_login(self.doctor)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(delete)
        self.assertFalse(storage.exists(path))
        self.assertEqual(AnalysesTest.objects.get(pk=order.pk).status, 'requested')

    def test_deleting_the_patient_leaves_nothing(self):
        result = self.result(self.make_test(), '4')
        document = LabDocument.objects.create(
            analyses_test=result.analyses_test, file=SimpleUploadedFile('labo.pdf', PDF))
        RiskAssessment.objects.create(patient=self.patient, consultation=self.consultation, kind='egfr', result=80)
        path, storage = document.file.name, document.file.storage
        with self.captureOnCommitCallbacks(execute=True):
            delete_patient_permanently(self.patient)
        self.assertFalse(storage.exists(path))
        for manager in (RiskAssessment.objects, AnalysesTest.history, MedicalTestResult.history):
            self.assertFalse(manager.exists())

    def test_common_tests_never_replace_the_catalogue(self):
        mine = MedicalTest.objects.create(name_fr='CREATININE', normal_range='60 - 110 µmol/L')
        empty = MedicalTest.objects.create(name_fr='Urée')
        self.client.post(reverse('dashboard:install_common_tests'))
        mine.refresh_from_db()
        empty.refresh_from_db()
        self.assertEqual((mine.unit, mine.role, mine.normal_range, mine.category),
                         ('', '', '60 - 110 µmol/L', 'biochemistry'))
        self.assertEqual((empty.unit, empty.ranges.count()), ('g/L', 1))
        self.assertIn(mine, TestPanel.objects.get(name='Bilan rénal').tests.all())
        before = MedicalTest.objects.count(), ReferenceRange.objects.count(), TestPanel.objects.count()
        self.assertEqual(install_common_tests()[0], [])
        self.assertEqual((MedicalTest.objects.count(), ReferenceRange.objects.count(), TestPanel.objects.count()), before)
        for limits in ReferenceRange.objects.all():
            limits.clean()
        self.assertContains(self.client.get(
            reverse('analyses:analyses_test_create', args=[self.consultation.pk])), 'Bilan lipidique')

    def test_catalogue_form_saves_ranges(self):
        test = MedicalTest.objects.create(name_fr='Sodium')
        url = reverse('dashboard:medicaltest_update', args=[test.pk])
        data = {'name_fr': 'Sodium', 'unit': 'mmol/L', 'ranges-TOTAL_FORMS': 1, 'ranges-INITIAL_FORMS': 0,
                'ranges-0-low': '145', 'ranges-0-high': '136'}
        self.assertContains(self.client.post(url, data), 'de la plus basse à la plus haute')
        self.client.post(url, {**data, 'ranges-0-low': '136', 'ranges-0-high': '145'})
        self.assertEqual(test.ranges.get().high, 145)
        self.assertContains(self.client.get(reverse('dashboard:medicaltest_list')), '136 à 145')
        self.client.post(url, {'name_fr': 'Sodium'})
        self.assertEqual(test.ranges.count(), 1)

    def test_existing_results_after_the_update(self):
        test = MedicalTest.objects.create(name_fr='Urée')
        old, (first,) = self.order(test)
        new, (second,) = self.order(test)
        MedicalTestResult.objects.filter(pk=first.pk).update(
            test_result='0,35', updated_at=timezone.now() - timedelta(days=60))
        MedicalTestResult.objects.filter(pk=second.pk).update(test_result='trace')
        import_module('analyses.migrations.0008_existing_results').read_existing(apps, None)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.value, first.flag, second.value), (Decimal('0.35'), '', None))
        self.assertEqual(AnalysesTest.objects.get(pk=old.pk).status, 'legacy')
        self.assertEqual(list(unread_orders()), [new])

    def test_curves_never_mix_units(self):
        test = self.make_test()
        self.result(test, '4')
        self.result(test, 'hémolysé')
        test.unit = 'mg/L'
        test.save()
        self.result(test, '156')
        self.assertEqual([(s['unit'], s['values']) for s in result_series(self.patient)],
                         [('mg/L', [156.0]), ('mmol/L', [4.0])])
        page = self.client.get(reverse('medical_records:patient_report', args=[self.patient.pk]))
        self.assertEqual(page.context['vitals_data']['blood_pressure'], [{'systolic': 150, 'diastolic': 90}])

    def test_quick_entry_on_the_patient_page(self):
        order, (result,) = self.order(self.make_test())
        url = reverse('medical_records:patient_detail', args=[self.patient.pk])
        self.assertContains(self.client.get(url), f'test_result_{result.pk}')
        self.client.post(url, {'analyses_results_form_submitted': '1', f'test_result_{result.pk}': '9'})
        result.refresh_from_db()
        self.assertEqual(result.flag, 'critical_high')
        self.assertEqual(list(unread_orders()), [order])


class KidneyTests(Base):
    def creatinine(self, text, unit='mg/L'):
        test = MedicalTest.objects.create(name_fr='Créatinine', unit=unit, role='creatinine')
        return self.result(test, text)

    def test_ckd_epi_by_hand(self):
        # 142 × (1,2/0,9)^−1,2 × 0,9938^60 = 69,2 ; femme : 142 × (1,2/0,7)^−1,2 × 0,9938^60 × 1,012 = 51,8
        self.assertAlmostEqual(ckd_epi_2021(1.2, 60, 'male'), 69.2, delta=.2)
        self.assertAlmostEqual(ckd_epi_2021(1.2, 60, 'female'), 51.8, delta=.2)
        self.assertGreater(ckd_epi_2021(.6, 60, 'male'), 100)

    def test_same_creatinine_in_each_unit(self):
        values = set()
        for text, unit in (('20', 'mg/L'), ('2', 'mg/dL'), ('176,84', 'µmol/L')):
            self.creatinine(text, unit)
            values.add(kidney_function(self.patient)['value'])
        self.assertEqual(len(values), 1)

    def test_unknown_unit_or_child_gives_nothing(self):
        self.creatinine('20', 'U')
        self.assertIsNone(kidney_function(self.patient))
        self.creatinine('20')
        Patient.objects.filter(pk=self.patient.pk).update(date_of_birth=timezone.localdate() - timedelta(days=3000))
        self.assertIsNone(kidney_function(Patient.objects.get(pk=self.patient.pk)))

    def test_reminder_on_the_prescription_page(self):
        url = reverse('prescriptions:create_prescription') + f'?consultation_id={self.consultation.pk}'
        self.assertNotContains(self.client.get(url), 'kidney-reminder')
        self.creatinine('25')
        self.assertContains(self.client.get(url), 'Vérifiez les doses')


class ScoreTests(Base):
    DATA = {'age': 50, 'sex': 'male', 'smoker': 'on', 'region': 'very_high', 'sbp': 140,
            'total_cholesterol': '5.5', 'hdl': '1.3', 'target_sbp': 130}

    def url(self, name):
        return reverse(f'riskcalculation:{name}', args=[self.consultation.pk])

    def test_score2_matches_the_published_examples(self):
        # Résumé de la publication : fumeur de 50 ans, TA 140, cholestérol 5,5, HDL 1,3.
        for sex, region, risk in (('male', 'low', 5.9), ('male', 'very_high', 14.0),
                                  ('female', 'low', 4.2), ('female', 'very_high', 13.7)):
            self.assertAlmostEqual(calculate_score2(50, sex, 1, 140, 5.5, 1.3, region), risk, delta=.06)

    def test_result_is_kept_once_with_simulations(self):
        page = self.client.post(self.url('calculate_score2'), self.DATA)
        simulations = page.context['outcome']['simulations']
        self.assertEqual([item['label'] for item in simulations],
                         ['Sans tabac', 'Tension à 130 mmHg', 'Sans tabac et tension à 130 mmHg'])
        self.assertTrue(simulations[2]['risk'] < min(simulations[0]['risk'], simulations[1]['risk'])
                        < page.context['outcome']['result'])
        self.client.post(self.url('calculate_score2'), self.DATA)
        saved = RiskAssessment.objects.get()
        self.assertEqual((saved.result, saved.level, saved.author), (Decimal('14.05'), 'Très élevé', self.doctor))
        self.client.post(self.url('calculate_score2'), {**self.DATA, 'sbp': 120})
        page = self.client.get(self.url('calculate_score2'))
        self.assertEqual(page.context['chart'][0]['values'][0], 14.05)
        self.assertEqual(page.context['form'].initial['region'], 'very_high')
        self.assertEqual(self.client.post(self.url('calculate_score2'), {}).context['outcome'], None)

    def test_prefill_converts_and_shows_the_source(self):
        test = MedicalTest.objects.create(name_fr='Cholestérol total', unit='g/L', role='total_cholesterol')
        self.result(test, '2')
        page = self.client.get(self.url('calculate_score2'))
        initial = page.context['form'].initial
        self.assertEqual((initial['total_cholesterol'], initial['sbp'], initial['smoker']), (5.17, 150, True))
        self.assertContains(page, 'Cholestérol total 2 g/L')
        self.assertNotIn('region', initial)  # jamais choisie en silence
        Problem.objects.create(patient=self.patient, code='E11.9', label='Diabète')
        self.assertContains(self.client.get(self.url('calculate_score2')), 'utilisez SCORE2-Diabetes')

    def test_diabetes_levels_and_age_limits(self):
        data = {**self.DATA, 'diabetes_age': 45, 'hba1c': 53, 'egfr': 90}
        page = self.client.post(self.url('calculate_score2_diabetes'), data)
        risk = calculate_score2_diabetes(50, 45, 'male', 1, 140, 5.5, 1.3, 53, 90, 'very_high')
        self.assertEqual(page.context['outcome']['result'], risk)
        page = self.client.post(self.url('calculate_score2_diabetes'), {**data, 'diabetes_age': 60})
        self.assertContains(page, 'dépasse')
        Patient.objects.filter(pk=self.patient.pk).update(date_of_birth=date(1920, 1, 1))
        self.assertContains(self.client.get(self.url('calculate_score2_diabetes')), "pas adapté")

    def test_cha2ds2_vasc(self):
        self.assertEqual(cha2ds2_vasc(60, 'male'), (0, 0))
        self.assertEqual(cha2ds2_vasc(65, 'female'), (2, 1))
        everything = dict.fromkeys(('heart_failure', 'hypertension', 'diabetes', 'stroke', 'vascular'), True)
        self.assertEqual(cha2ds2_vasc(75, 'female', **everything), (9, 8))
        Problem.objects.create(patient=self.patient, code='I63.9', label='AVC', status='resolved')
        Problem.objects.create(patient=self.patient, code='I10', label='HTA', status='resolved')
        initial = self.client.get(self.url('cha2ds2_vasc')).context['form'].initial
        self.assertTrue(initial['stroke'])
        self.assertNotIn('hypertension', initial)

    def test_has_bled_and_egfr_pages(self):
        page = self.client.post(self.url('has_bled'), {'kidney': 'on', 'elderly': 'on', 'drugs': 'on'})
        self.assertEqual((page.context['outcome']['result'], page.context['outcome']['level']),
                         (3, 'Risque élevé de saignement'))
        data = {'age': 60, 'sex': 'male', 'creatinine': '12', 'unit': 'mg/L'}
        self.assertEqual(self.client.post(self.url('egfr'), data).context['outcome']['result'], 69)
        self.assertContains(self.client.post(self.url('egfr'), {**data, 'unit': 'µmol/L', 'creatinine': '2'}), "vérifiez l&#x27;unité")
        self.assertEqual(kidney_function(self.patient)['value'], 69)

    def test_only_a_prescriber_deletes(self):
        item = RiskAssessment.objects.create(
            patient=self.patient, consultation=self.consultation, kind='egfr', result=80)
        url = reverse('riskcalculation:assessment_delete', args=[item.pk])
        self.client.force_login(self.nurse)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.doctor)
        self.client.post(url)
        self.assertFalse(RiskAssessment.objects.exists())


class EcgTests(Base):
    def save(self, **data):
        url = reverse('medical_records:consultation_page', args=[self.consultation.pk])
        return self.client.post(url, {'action': 'save_ecg', **data})

    def test_measures_and_qtc(self):
        self.save(rhythm='sinus', rate=60, axis='left', pr=220, qrs=90, qt=400, notes='RAS')
        ecg = ECG.objects.get()
        self.assertEqual(ecg.qtc, 400)  # à 60/min, le QTc est le QT
        self.assertIn('PR 220 ms (long)', ecg.summary)
        self.save(rate=100, qt=400)
        ecg.refresh_from_db()
        self.assertEqual((ecg.qtc, ecg.rhythm, ecg.notes), (474, 'sinus', 'RAS'))
        self.assertIn('allongé', ecg.summary)
        page = self.client.get(reverse('medical_records:consultation_page', args=[self.consultation.pk]))
        self.assertContains(page, '474 ms')

    def test_impossible_value_is_refused(self):
        self.assertContains(self.save(rate=1000, notes='texte'), 'Valeur impossible')
        self.assertFalse(ECG.objects.exists())


class SafetyTests(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        make = Medicine.objects.create
        cls.warfarin = make(Nom='COUMATEST', Dci='WARFARINE SODIQUE')
        cls.aspirin = make(Nom='ASPITEST', Dci='Aspirine')
        cls.paracetamol = make(Nom='PARATEST', Dci='Paracétamol')
        cls.propranolol = make(Nom='PROPRATEST', Dci='Propranolol')

    def post(self, *medicines, **extra):
        data = {'form-TOTAL_FORMS': len(medicines), 'form-INITIAL_FORMS': 0, 'treatment_until': '', **extra}
        for index, medicine in enumerate(medicines):
            data.update({f'form-{index}-medicine': medicine.pk, f'form-{index}-dosage': 1, f'form-{index}-form': 'comprime',
                         f'form-{index}-frequency': 'jour', f'form-{index}-quantity': '3mois'})
        return self.client.post(
            reverse('prescriptions:create_prescription') + f'?consultation_id={self.consultation.pk}', data)

    def test_without_a_base_the_page_says_so(self):
        url = reverse('prescriptions:create_prescription') + f'?consultation_id={self.consultation.pk}'
        self.assertContains(self.client.get(url), 'non vérifiées')
        self.post(self.warfarin, self.aspirin)
        self.assertEqual(Prescription.objects.count(), 1)
        import_rules(RULES, 'Base de test')
        self.assertContains(self.client.get(url), 'Base de test')

    def test_interaction_blocks_until_confirmed(self):
        import_rules(RULES, 'Base de test')
        page = self.post(self.warfarin, self.aspirin)
        self.assertContains(page, 'ASPITEST')
        self.assertFalse(Prescription.objects.exists())
        self.post(self.warfarin, self.aspirin, confirmed_safety='autre')
        self.assertFalse(Prescription.objects.exists())
        self.post(self.warfarin, self.aspirin, confirmed_safety=page.context['safety_alerts'][0]['key'])
        self.assertIn('Risque de saignement', Prescription.objects.get().safety_confirmation)

    def test_current_treatment_counts_and_caution_does_not_block(self):
        import_rules(RULES, 'Base de test')
        self.assertIn('Surveiller INR', self.messages_of(self.post(self.warfarin, self.paracetamol)))
        self.assertContains(self.post(self.aspirin), 'safety-alert')
        self.assertEqual(find_alerts(self.patient, [self.propranolol]), [])

    def test_special_prescription_replaces_the_previous_one(self):
        import_rules(RULES, 'Base de test')
        special = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation, type=True)
        PrescriptionItem.objects.create(prescription=special, medicine=self.warfarin)
        self.assertEqual(find_alerts(self.patient, [self.aspirin], True), [])
        self.assertEqual(len(find_alerts(self.patient, [self.aspirin])), 1)

    def test_contraindication_follows_the_problems(self):
        import_rules(RULES, 'Base de test')
        problem = Problem.objects.create(patient=self.patient, code='J45.9', label='Asthme')
        self.assertEqual([a['label'] for a in find_alerts(self.patient, [self.propranolol])], ['Déconseillé'])
        problem.status = 'resolved'
        problem.save()
        self.assertEqual(find_alerts(self.patient, [self.propranolol]), [])

    def test_renewal_stops_on_a_new_alert(self):
        self.post(self.warfarin, self.aspirin)
        prescription = Prescription.objects.get()
        import_rules(RULES, 'Base de test')
        self.client.post(reverse('prescriptions:prescription_renew', args=[prescription.pk]))
        self.assertEqual(Prescription.objects.count(), 1)

    def test_a_bad_file_keeps_the_loaded_base(self):
        import_rules(RULES, 'Base de test')
        for bad in (b'a;b\n1;2\n', b'type;dci;autre;niveau;message\nInteraction;a;b;bizarre;m\n',
                    b'type;dci;autre;niveau;message\n', b'PK\x03\x04'):
            with self.assertRaises(TableError):
                import_rules(bad, 'x')
        self.assertEqual(SafetyRule.objects.count(), 3)

    def test_import_page_is_for_the_administrator(self):
        url = reverse('dashboard:safety_rules')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(url, {'file': SimpleUploadedFile('r.csv', RULES), 'source': 'ANSM'})
        self.assertContains(self.client.get(url), 'ANSM')


class MedicineImportTests(Base):
    HEADER = 'N°ENREGISTREMENT;DCI;NOM DE MARQUE;FORME;DOSAGE;CONDITIONNEMENT;PRIX\n'

    def test_update_never_duplicates_or_erases(self):
        mine = Medicine.objects.create(Nom='Amlotest', Dosage='5 mg', Fome_galenique='Comp', Conditionnement='B/30',
                                       Laboratoire='Labo')
        rows = ('Nomenclature au 31/12;;;;;;\n' + self.HEADER
                + '01/A;AMLODIPINE;AMLOTEST;COMP;5 MG;B/30;250,00\n02/B;RAMIPRIL;RAMITEST;COMP;5 MG;B/30;\n')
        for encoding in ('utf-8-sig', 'cp1252'):
            trial = import_medicines(rows.encode(encoding), dry_run=True)
            self.assertEqual((trial['added'], trial['updated']), (1, 1), encoding)
        self.assertEqual(Medicine.objects.count(), 1)
        import_medicines(rows.encode())
        mine.refresh_from_db()
        self.assertEqual((mine.registration_number, mine.Dci, mine.Prix, mine.Laboratoire),
                         ('01/A', 'AMLODIPINE', '250,00', 'Labo'))
        again = import_medicines(rows.encode())
        self.assertEqual((again['added'], again['updated'], again['unchanged']), (0, 0, 2))

    def test_complete_list_withdraws_only_official_medicines(self):
        gone = Medicine.objects.create(Nom='ANCIEN', registration_number='09/Z')
        local = Medicine.objects.create(Nom='LOCAL')
        back = Medicine.objects.create(Nom='RETOUR', registration_number='01/A', withdrawn_at=date(2020, 1, 1))
        count = import_medicines((self.HEADER + '01/A;X;RETOUR;;;;\n').encode(), 'complete')
        self.assertEqual((count['withdrawn'], count['missing'], count['restored']), (1, 1, 1))
        for medicine in (gone, local, back):
            medicine.refresh_from_db()
        self.assertEqual([bool(m.withdrawn_at) for m in (gone, local, back)], [True, False, False])
        with self.assertRaises(TableError):
            import_medicines(b'DCI;NOM\nX;Y\n', 'complete')

    def test_withdrawn_medicine_is_hidden_but_stays_in_old_prescriptions(self):
        medicine = Medicine.objects.create(Nom='RETIRETEST')
        prescription = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=self.consultation)
        PrescriptionItem.objects.create(prescription=prescription, medicine=medicine)
        self.client.post(reverse('dashboard:medicine_withdraw', args=[medicine.pk]))
        self.assertEqual(self.client.get(reverse('prescriptions:search_medicines'), {'q': 'RETI'}).json(), [])
        self.assertContains(self.client.get(
            reverse('prescriptions:prescription_detail', args=[prescription.pk])), 'RETIRETEST')
        page = self.client.post(reverse('prescriptions:prescription_renew', args=[prescription.pk]))
        self.assertIn('retiré du marché', self.messages_of(page))
        self.client.post(reverse('dashboard:medicine_withdraw', args=[medicine.pk]))
        self.assertEqual(len(self.client.get(reverse('prescriptions:search_medicines'), {'q': 'RETI'}).json()), 1)

    def test_import_page(self):
        url = reverse('dashboard:medicine_import')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        file = lambda: SimpleUploadedFile('m.csv', (self.HEADER + '01/A;X;NOUVEAU;;;;\n').encode())
        self.assertContains(self.client.post(url, {'file': file(), 'mode': 'update', 'dry_run': 'on'}), 'Ajoutés : 1')
        self.assertFalse(Medicine.objects.exists())
        self.client.post(url, {'file': file(), 'mode': 'update'})
        self.assertEqual(Medicine.objects.get().Nom, 'NOUVEAU')
