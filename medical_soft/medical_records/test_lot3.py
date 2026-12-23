"""Lot 3 : dossier structuré, CIM-10, verrouillage, brouillon, ordonnances et renouvellement."""
import json
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.messages import get_messages
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessLog, UserProfile
from dashboard.models import ClinicSettings
from prescriptions.models import Prescription, PrescriptionItem, PrescriptionTemplate
from prescriptions.services import add_months, current_treatment, ending_treatments, line_end

from .cim10 import COMMON_CODES, read_codes
from .dossier import due_vaccinations, timeline
from .models import (
    Allergy, Consultation, ConsultationAddendum, ConsultationDraft, ConsultationTemplate, DiagnosisCode,
    MedicalHistory, Medicine, Patient, Problem, Vaccination)
from .search import diagnosis_search
from .services import delete_patient_permanently


class Lot3Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create = UserProfile.objects.create_user
        cls.doctor = create('doctor', user_type='doctor', first_name='Lina', last_name='Test')
        cls.nurse = create('nurse', user_type='nurse')
        cls.secretary = create('secretary', user_type='secretary')
        cls.patient = Patient.objects.create(
            first_name='Zoé', last_name='Fictif', date_of_birth=date(1970, 1, 1), gender='female')
        cls.old = Consultation.objects.create(
            patient=cls.patient, doctor=cls.doctor, status='completed', chief_complaint='Toux',
            physical_examination='Râles', clinical_notes='Notes anciennes', diagnosis='Bronchite')
        Consultation.objects.filter(pk=cls.old.pk).update(started_at=timezone.now() - timedelta(days=60))
        cls.visit = Consultation.objects.create(patient=cls.patient, doctor=cls.doctor, status='in_progress')
        cls.amox = Medicine.objects.create(Nom='CLAMOXYL', Dci='AMOXICILLINE')
        cls.bisop = Medicine.objects.create(Nom='CARDENSIEL', Dci='BISOPROLOL')

    def setUp(self):
        self.client.force_login(self.doctor)
        self.page = reverse('medical_records:consultation_page', args=[self.visit.pk])

    def url(self, name, *args):
        return reverse(name if ':' in name else f'medical_records:{name}', args=args)

    def messages_of(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def prescribe(self, consultation=None, special=True, medicines=None, **line):
        prescription = Prescription.objects.create(
            doctor=self.doctor, patient=self.patient, consultation=consultation or self.old, type=special)
        for medicine in medicines or [self.bisop]:
            PrescriptionItem.objects.create(prescription=prescription, medicine=medicine, **line)
        return prescription

    def lines(self, *lines, **extra):
        data = {'form-TOTAL_FORMS': len(lines), 'form-INITIAL_FORMS': 0, **extra}
        for number, line in enumerate(lines):
            line = {'form': 'comprime', 'frequency': 'jour', 'quantity': '1mois', 'dosage': '1', **line}
            data.update({f'form-{number}-{name}': value for name, value in line.items()})
        return data

    # Patient et antécédents
    def test_new_patient_fields_are_saved_and_shown(self):
        self.client.post(self.url('patient_edit', self.patient.pk), {
            'first_name': 'Zoé', 'last_name': 'Fictif', 'date_of_birth': '1970-01-01', 'gender': 'female',
            'blood_group': 'O-', 'occupation': 'Institutrice', 'smoking': 'former', 'pack_years': '7.5',
            'emergency_contact_name': 'Ali Fictif', 'emergency_contact_phone': '0550000000',
            'treating_doctor': 'Dr. Exemple', 'allergy-TOTAL_FORMS': 0, 'allergy-INITIAL_FORMS': 0})
        page = self.client.get(self.url('patient_detail', self.patient.pk))
        for text in ('O-', 'Institutrice', 'Ancien fumeur', 'Ali Fictif', 'Dr. Exemple'):
            self.assertContains(page, text)

    def test_obstetrics_follow_the_patient_and_the_setting(self):
        history = MedicalHistory.objects.create(patient=self.patient, pregnancies=2)
        edit = self.url('medical_history_edit', self.patient.pk)
        self.assertContains(self.client.get(edit), 'name="pregnancies"')
        ClinicSettings(show_obstetrics=False).save()
        self.assertNotContains(self.client.get(edit), 'name="pregnancies"')
        self.client.post(edit, {'alcohol': 'Jamais', 'past_illnesses': ''})
        history.refresh_from_db()
        self.assertEqual((history.alcohol, history.pregnancies), ('Jamais', 2))  # caché, jamais effacé
        ClinicSettings(show_obstetrics=True).save()
        Patient.objects.update(gender='male')
        self.assertNotContains(self.client.get(edit), 'name="pregnancies"')

    def test_a_field_missing_from_the_form_is_not_erased(self):
        MedicalHistory.objects.create(patient=self.patient, surgeries='Appendicite')
        self.client.post(self.url('save_medical_history', self.patient.pk), {'alcohol': 'Non'})
        self.assertEqual(MedicalHistory.objects.get().surgeries, 'Appendicite')

    # Maladies suivies
    def test_problem_dates_keep_their_precision(self):
        for text, shown in (('2015', '2015'), ('05/2015', '05/2015'), ('12/05/2015', '12/05/2015')):
            self.client.post(self.url('problem_add', self.patient.pk), {
                'label': 'Diabète de type 2', 'code': 'E11', 'started': text, 'status': 'active'})
            problem = Problem.objects.latest('pk')
            self.assertEqual((problem.started_display, problem.code, problem.created_by), (shown, 'E11', self.doctor))
        for text in ('hier', '13/2015', '31/02/2015', str(timezone.localdate().year + 1)):
            response = self.client.post(self.url('problem_add', self.patient.pk), {
                'label': 'X', 'started': text, 'status': 'active'})
            self.assertTrue(response.context['form'].errors['started'], text)
        self.assertEqual(Problem.objects.count(), 3)
        self.client.post(self.url('problem_add', self.patient.pk), {'label': 'X', 'code': 'ZZZ', 'status': 'active'})
        self.assertEqual(Problem.objects.count(), 3)

    def test_problem_is_edited_and_removed_with_its_history(self):
        problem = Problem.objects.create(patient=self.patient, label='HTA', code='I10')
        self.client.post(self.url('problem_edit', problem.pk), {'label': 'HTA', 'code': 'I10', 'status': 'resolved'})
        self.assertContains(self.client.get(self.url('patient_detail', self.patient.pk)), 'Guéries (1)')
        self.client.post(self.url('problem_delete', problem.pk))
        self.assertEqual(Problem.history.filter(patient_id=self.patient.pk).count(), 3)
        self.assertGreaterEqual(AccessLog.objects.filter(patient_id=self.patient.pk).count(), 3)

    # Vaccins
    def test_vaccine_reminder_stops_once_done(self):
        today = timezone.localdate()
        add = self.url('vaccination_add', self.patient.pk)
        self.client.force_login(self.nurse)
        self.client.post(add, {'vaccine': 'Tétanos', 'given_on': today - timedelta(days=400),
                               'next_due_on': today - timedelta(days=5)})
        self.assertEqual(due_vaccinations().count(), 1)
        self.assertContains(self.client.get(reverse('home')), 'Tétanos')
        self.client.post(add, {'vaccine': 'tétanos', 'given_on': today})
        self.assertFalse(due_vaccinations().exists())
        for bad in ({'given_on': today + timedelta(days=1)}, {'given_on': today, 'next_due_on': today}):
            self.client.post(add, {'vaccine': 'Grippe', **bad})
        self.assertFalse(Vaccination.objects.filter(vaccine='Grippe').exists())

    # Constantes
    def test_new_vitals(self):
        post = lambda **values: self.client.post(self.page, {'action': 'save_vitals', **values})
        post(spo2='91 %', glycemia='1,30 g/L', respiratory_rate='16 /min', waist='95 cm', pain='0', weight='70')
        self.visit.refresh_from_db()
        self.assertEqual((self.visit.spo2, self.visit.glycemia, self.visit.respiratory_rate, self.visit.waist,
                          self.visit.pain), (91, '1.30', 16, '95', 0))
        page = self.client.get(self.page)
        self.assertEqual(page.context['abnormal_vitals'], {'spo2': 'low', 'glycemia': 'high'})
        self.assertEqual(page.context['vitals_data']['pain'], [0.0])
        for bad in ({'glycemia': '110'}, {'spo2': '101'}, {'pain': '11'}, {'respiratory_rate': '16,5'}):
            self.assertTrue(post(**bad).context['vitals_form'].errors, bad)
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.weight, '70')

    # CIM-10
    def test_code_catalogue(self):
        self.assertEqual(DiagnosisCode.objects.count(), len(read_codes(COMMON_CODES)))
        found = lambda text: [item.code for item in diagnosis_search(text)]
        self.assertIn('I10', found('hypertension arterielle'))
        self.assertIn('E11.9', found('diabète 2 complication'))
        self.assertEqual(found('i 10'), ['I10'])
        self.assertEqual(found('xyz'), [])
        self.assertIn({'code': 'I10', 'label': 'Hypertension artérielle essentielle'},
                      self.client.get(self.url('search_diagnosis_codes'), {'q': 'I10'}).json())

    def test_code_import(self):
        def load(text):
            with tempfile.NamedTemporaryFile('w', suffix='.csv', encoding='utf-8') as source:
                source.write(text)
                source.flush()
                call_command('import_cim10', source.name, stdout=StringIO())
        total = DiagnosisCode.objects.count()
        load('code;libelle\nI10;Hypertension\nI100;Essai\n')
        self.assertEqual(DiagnosisCode.objects.get(code='I10').label, 'Hypertension')
        self.assertTrue(DiagnosisCode.objects.filter(code='I10.0').exists())
        with self.assertRaises(CommandError):
            load('B99;Bon\nmauvais\n')
        self.assertEqual(DiagnosisCode.objects.count(), total + 1)

    def test_coded_diagnoses_keep_their_label(self):
        save = lambda *codes: self.client.post(self.page, {
            'action': 'save_examination', 'diagnosis': 'HTA', 'diagnosis_codes_present': '1', 'diagnosis_code': codes})
        response = save('I10', 'E11', 'I10', 'NUL')
        self.assertIn('NUL', self.messages_of(response))
        DiagnosisCode.objects.filter(code='I10').delete()
        save('E11', 'I10')
        self.assertEqual([str(d) for d in self.visit.coded_diagnoses.all()],
                         ['E11 Diabète de type 2', 'I10 Hypertension artérielle essentielle'])
        save()
        self.assertFalse(self.visit.coded_diagnoses.exists())

    # Brouillon
    def test_draft_is_kept_and_blocks_the_end(self):
        draft = self.url('consultation_draft', self.visit.pk)
        self.client.post(draft, {'chief_complaint': 'Fièvre', 'diagnosis_code': ['I10']})
        self.visit.refresh_from_db()
        self.assertFalse(self.visit.chief_complaint)
        page = self.client.get(self.page)
        self.assertContains(page, 'Fièvre')
        self.assertEqual(page.context['diagnoses'][0]['code'], 'I10')
        self.client.post(self.page, {'action': 'end_consultation'})
        self.client.post(self.url('start_consultation', self.patient.pk))
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, 'in_progress')
        self.client.post(self.page, {'action': 'save_examination', 'chief_complaint': 'Fièvre',
                                     'diagnosis_codes_present': '1', 'diagnosis_code': ['I10']})
        self.assertFalse(ConsultationDraft.objects.exists())
        self.client.post(self.page, {'action': 'end_consultation'})
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, 'completed')
        self.assertEqual(self.client.post(draft, {'chief_complaint': 'X'}).status_code, 409)

    def test_doctor_can_erase_the_draft_of_someone_else(self):
        draft = self.url('consultation_draft', self.visit.pk)
        self.client.force_login(self.secretary)
        self.client.post(draft, {'chief_complaint': 'Saisi au secrétariat'})
        self.client.force_login(self.doctor)
        self.assertContains(self.client.get(self.page), 'Saisi au secrétariat')
        self.client.post(draft, {'discard': '1', 'author': self.secretary.pk})
        self.assertFalse(ConsultationDraft.objects.exists())
        self.client.force_login(self.nurse)
        self.assertEqual(self.client.post(draft, {'chief_complaint': 'X'}).status_code, 403)

    # Verrouillage
    def test_finished_consultation_is_locked_and_corrected_by_addendum(self):
        page = self.url('consultation_page', self.old.pk)
        before = Consultation.objects.filter(pk=self.old.pk).values().get()
        for action in ('save_vitals', 'save_examination', 'order_test', 'add_act', 'save_ecg'):
            response = self.client.post(page, {'action': action, 'diagnosis': 'Changé', 'weight': '50'})
            self.assertIn('verrouillée', self.messages_of(response), action)
        self.assertEqual(Consultation.objects.filter(pk=self.old.pk).values().get(), before)
        add = self.url('addendum_add', self.old.pk)
        self.client.post(add, {'text': 'Lire « pneumopathie ».'})
        addendum = ConsultationAddendum.objects.get()
        self.assertEqual(addendum.author, self.doctor)
        for shown in (page, self.url('consultation_history', self.visit.pk),
                      self.url('patient_report', self.patient.pk)):
            self.assertContains(self.client.get(shown), 'Correction signée par Lina Test')
        self.client.post(self.url('addendum_add', self.visit.pk), {'text': 'Trop tôt'})
        self.client.post(add, {'text': '  '})
        self.client.force_login(self.nurse)
        self.assertEqual(self.client.post(add, {'text': 'X'}).status_code, 403)
        self.assertEqual(ConsultationAddendum.objects.count(), 1)

    def test_prescription_of_a_finished_consultation_is_not_modified(self):
        old = self.prescribe(medicines=[self.bisop, self.amox])
        response = self.client.post(self.url('prescriptions:delete_prescription_item', old.items.first().pk))
        self.assertIn('ne se modifie plus', self.messages_of(response))
        self.client.post(self.url('prescriptions:create_or_update_special_prescription')
                         + f'?consultation_id={self.old.pk}', self.lines({'medicine': self.bisop.pk}))
        self.assertEqual(old.items.count(), 2)
        self.assertEqual(Prescription.objects.count(), 2)

    # Reprendre, comparer, chercher, ligne de temps
    def test_previous_examination_is_copied_without_saving(self):
        Consultation.objects.filter(pk=self.visit.pk).update(physical_examination='Aujourd’hui')
        form = self.client.get(self.page, {'copy_exam': self.old.pk}).context['examination_form']
        self.assertEqual(form['physical_examination'].value(), 'Aujourd’hui\nRâles')
        self.assertEqual(form['chief_complaint'].value(), '')
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.physical_examination, 'Aujourd’hui')
        other = Consultation.objects.create(doctor=self.doctor, diagnosis='Secret', patient=Patient.objects.create(
            first_name='A', last_name='B', date_of_birth=date(1980, 1, 1), gender='male'))
        self.assertNotContains(self.client.get(self.page, {'copy_exam': other.pk}), 'Secret')

    def test_two_visits_side_by_side(self):
        Consultation.objects.filter(pk=self.visit.pk).update(diagnosis='Asthme', physical_examination='Râles')
        page = self.client.get(self.url('compare_consultations', self.patient.pk))
        rows = {label: (a, b, differs) for label, a, b, differs in page.context['rows']}
        self.assertEqual(rows['Diagnostic'], ('Bronchite', 'Asthme', True))
        self.assertEqual(rows['Examen physique'], ('Râles', 'Râles', False))
        self.assertNotIn('Poids', rows)

    def test_history_search(self):
        self.prescribe(medicines=[self.amox])
        found = lambda **query: [visit.pk for visit in self.client.get(
            self.url('consultation_history', self.visit.pk), query).context['page_obj']]
        self.assertEqual(found(q='amoxicilline'), [self.old.pk])
        self.assertEqual(found(q='BRONCHITE toux'), [self.old.pk])
        self.assertEqual(found(q='grippe'), [])
        self.assertEqual(found(**{'from': str(timezone.localdate() - timedelta(days=5))}), [self.visit.pk])
        self.assertEqual(found(to=str(timezone.localdate() - timedelta(days=5))), [self.old.pk])
        self.assertEqual(len(found(to='nimporte')), 2)

    def test_timeline_mixes_everything(self):
        self.prescribe()
        Vaccination.objects.create(patient=self.patient, vaccine='Grippe', given_on=date(2020, 1, 1))
        kinds = [event['kind'] for event in timeline(self.patient)]
        self.assertEqual((kinds[-1], sorted(set(kinds))), ('vaccine', ['prescription', 'vaccine', 'visit']))
        page = self.client.get(self.url('patient_timeline', self.patient.pk), {'type': 'vaccine'})
        self.assertContains(page, 'Grippe')
        self.assertNotContains(page, 'CARDENSIEL')

    # Modèles de consultation
    def test_consultation_templates(self):
        self.assertEqual(ConsultationTemplate.objects.count(), 5)
        self.client.post(self.url('consultation_template_add'), {'name': 'Asthme', 'physical_examination': 'DEP :'})
        template = ConsultationTemplate.objects.get(name='Asthme')
        self.assertContains(self.client.get(self.page), 'DEP :')
        self.client.post(self.url('consultation_template_delete', template.pk))
        self.assertEqual(ConsultationTemplate.objects.count(), 5)

    # Ordonnances
    def test_intakes_give_a_clear_posology(self):
        create = self.url('prescriptions:create_prescription') + f'?consultation_id={self.visit.pk}'
        self.client.post(create, self.lines(
            {'medicine': self.bisop.pk, 'morning': '1', 'evening': '0.25', 'dosage': '9'},
            {'medicine': self.amox.pk, 'morning': '1', 'frequency': 'semaine'}))
        first, second = PrescriptionItem.objects.order_by('pk')
        self.assertEqual((first.dosage, first.posology), (Decimal('1.25'), 'Comp. : 1 matin, 0,25 soir'))
        self.assertEqual(second.posology, 'Comp. : 1 matin / Semaine')
        printed = self.client.get(self.url('prescriptions:print_prescription_html', first.prescription_id))
        self.assertContains(printed, 'Comp. : 1 matin, 0,25 soir')
        self.assertContains(printed, '1 matin / Semaine')
        for bad in ({'dosage': ''}, {'morning': '-1'}):
            self.client.post(create, self.lines({'medicine': self.bisop.pk, **bad}))
        self.assertEqual(Prescription.objects.count(), 1)

    def test_old_lines_stay_readable(self):
        self.assertEqual(PrescriptionItem(dosage=Decimal('10.0'), form='sirop').posology, '10 Sirop / Jour')
        self.assertEqual(PrescriptionItem(dosage=Decimal('1'), frequency='---', quantity='---').duration, '')

    def test_treatment_end(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 11, 30), 3), date(2027, 2, 28))
        self.assertIsNone(line_end(PrescriptionItem(quantity='boite'), date(2026, 1, 1)))
        submit = self.url('prescriptions:create_or_update_special_prescription') + f'?consultation_id={self.visit.pk}'
        today = timezone.localdate()
        self.client.post(submit, self.lines(
            {'medicine': self.bisop.pk, 'quantity': '3mois'}, {'medicine': self.amox.pk, 'quantity': '7jours'}))
        prescription = Prescription.objects.get()
        self.assertEqual(prescription.treatment_until, today + timedelta(days=7))
        self.assertEqual([p.pk for p in ending_treatments()], [self.patient.pk])
        self.assertContains(self.client.get(reverse('home')), 'Traitement au long cours à renouveler avant')
        self.assertContains(self.client.get(self.url('patient_detail', self.patient.pk)), 'à renouveler avant')
        chosen = today + timedelta(days=40)
        self.client.post(submit, self.lines({'medicine': self.bisop.pk}, treatment_until=str(chosen)))
        prescription.refresh_from_db()
        self.assertEqual((prescription.treatment_until, Prescription.objects.count()), (chosen, 1))
        self.assertFalse(ending_treatments().exists())
        form = self.client.get(self.url('prescriptions:special_prescription_form')
                               + f'?consultation_id={self.visit.pk}').context['form']
        self.assertEqual(form['treatment_until'].value(), chosen)
        self.client.post(submit, self.lines({'medicine': self.bisop.pk}, treatment_until='2020-01-01'))
        prescription.refresh_from_db()
        self.assertEqual(prescription.treatment_until, chosen)

    def test_current_treatment(self):
        self.prescribe(medicines=[self.bisop], quantity='boite')
        self.prescribe(self.visit, special=False, medicines=[self.amox], quantity='7jours')
        finished = self.prescribe(self.old, special=False, medicines=[Medicine.objects.create(Nom='FINI')],
                                  quantity='7jours')
        Prescription.objects.filter(pk=finished.pk).update(created_at=timezone.now() - timedelta(days=30))
        self.assertEqual({entry['line'].medicine.Nom for entry in current_treatment(self.patient)},
                         {'CARDENSIEL', 'CLAMOXYL'})

    def test_renewal_shows_what_changed(self):
        old = self.prescribe(medicines=[self.bisop, self.amox], morning=1, quantity='3mois', instructions='à jeun')
        response = self.client.post(self.url('prescriptions:prescription_renew', old.pk))
        new = Prescription.objects.latest('pk')
        self.assertRedirects(response, self.url('prescriptions:prescription_detail', new.pk))
        self.assertEqual((new.consultation, new.type), (self.visit, True))
        self.assertEqual([line.copied_values() for line in new.items.all()],
                         [line.copied_values() for line in old.items.all()])
        self.assertEqual(new.treatment_until, add_months(timezone.localdate(), 3))
        self.client.post(self.url('prescriptions:prescription_renew', old.pk))  # deuxième clic
        self.assertEqual(Prescription.objects.count(), 2)
        self.client.post(
            self.url('prescriptions:create_or_update_special_prescription') + f'?consultation_id={self.visit.pk}',
            self.lines({'medicine': self.bisop.pk, 'morning': '2', 'quantity': '3mois', 'instructions': 'à jeun'}))
        page = self.client.get(self.url('prescriptions:prescription_detail', new.pk))
        self.assertEqual([change[0] for change in page.context['changes']], ['changed', 'removed'])
        self.assertContains(page, 'avant : Comp. : 1 matin')

    def test_renewal_is_refused_when_it_should_be(self):
        old = self.prescribe(medicines=[self.amox])
        renew = self.url('prescriptions:prescription_renew', old.pk)
        Allergy.objects.create(patient=self.patient, substance='Amoxicilline')
        response = self.client.post(renew, follow=True)
        self.assertContains(response, 'Renouvellement arrêté')
        self.assertEqual(response.context['item_formset'].forms[0].initial['medicine'], self.amox.pk)
        Allergy.objects.all().delete()
        Consultation.objects.filter(pk=self.visit.pk).update(status='completed')
        self.client.post(renew)
        Consultation.objects.filter(pk=self.visit.pk).update(status='in_progress')
        Prescription.objects.filter(pk=old.pk).update(cancelled_at=timezone.now())
        self.client.post(renew)
        self.client.force_login(self.nurse)
        self.assertEqual(self.client.post(renew).status_code, 403)
        self.assertEqual(Prescription.objects.count(), 1)

    def test_all_prescriptions_with_search_and_redo(self):
        for _ in range(23):
            self.prescribe(special=False)
        last = self.prescribe(medicines=[self.amox])
        url = self.url('prescriptions:prescription_list', self.visit.pk)
        page = self.client.get(url)
        self.assertEqual((page.context['page_obj'].paginator.count, len(page.context['prescriptions'])), (24, 20))
        self.assertEqual(list(self.client.get(url, {'q': 'amoxi'}).context['prescriptions']), [last])
        self.assertEqual(self.client.get(url, {'type': 'normal'}).context['page_obj'].paginator.count, 23)
        self.assertContains(self.client.get(url, {'type': 'normal'}), '?type=normal&amp;page=2')
        redo = self.client.get(self.url('prescriptions:create_prescription'), {
            'consultation_id': self.visit.pk, 'copy': last.pk})
        self.assertContains(redo, 'value="CLAMOXYL"')
        self.assertEqual(Prescription.objects.count(), 24)

    def test_prescription_templates_and_favourites(self):
        old = self.prescribe(medicines=[self.bisop], morning=1)
        self.client.post(self.url('prescriptions:template_save', old.pk), {'name': 'Base', 'condition': 'HTA'})
        template = PrescriptionTemplate.objects.get()
        self.assertEqual((template.items.get().morning, template.is_special), (1, True))
        page = self.client.get(self.url('prescriptions:create_prescription'), {'consultation_id': self.visit.pk})
        self.assertContains(page, '★ HTA : Base')
        self.assertEqual(page.context['templates_data'][str(template.pk)][0]['medicine'], str(self.bisop.pk))
        self.client.post(self.url('prescriptions:template_favorite', template.pk))
        self.assertFalse(template.favorite_of.exists())
        self.client.force_login(UserProfile.objects.create_user('other', user_type='doctor'))
        self.client.post(self.url('prescriptions:template_delete', template.pk))
        self.assertTrue(PrescriptionTemplate.objects.exists())
        self.client.force_login(self.doctor)
        self.client.post(self.url('prescriptions:template_delete', template.pk))
        self.assertFalse(PrescriptionTemplate.objects.exists())

    # Suppression définitive
    def test_permanent_deletion_leaves_nothing_behind(self):
        Problem.objects.create(patient=self.patient, label='HTA')
        Vaccination.objects.create(patient=self.patient, vaccine='Grippe', given_on=date(2020, 1, 1))
        ConsultationAddendum.objects.create(consultation=self.old, author=self.doctor, text='X')
        ConsultationDraft.objects.create(consultation=self.visit, author=self.doctor)
        self.prescribe()
        delete_patient_permanently(self.patient)
        for model in (Patient, Problem, Vaccination, ConsultationAddendum, ConsultationDraft, Prescription,
                      Problem.history, Vaccination.history):
            self.assertFalse(getattr(model, 'objects', model).exists(), model)

    def test_phrase_files_are_complete(self):
        from django.conf import settings
        count = 0
        for name in ('chief_complaints', 'physical_examinations', 'clinical_notes', 'diagnoses'):
            self.assertContains(self.client.get(self.page), f'data/{name}')
            count += sum(map(len, json.loads(
                (settings.BASE_DIR / 'static' / 'data' / f'{name}.json').read_text(encoding='utf-8')).values()))
        self.assertEqual(count, 500)
