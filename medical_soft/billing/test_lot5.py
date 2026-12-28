"""Tests du lot 5 : agenda, caisse et gestion du cabinet."""
import importlib
import io
import zipfile
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest import mock

from django.apps import apps
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccessLog, UserProfile
from appointments.models import Appointment, AppointmentType, DoctorLeave, DoctorSchedule, Room
from appointments.services import first_free_slot, free_slots, mark_missed, missed_rates, repeat_appointment
from dashboard.models import ClinicSettings
from medical_records.models import (
    Consultation, ConsultationAct, Insurer, InsurerPrice, MedicalAct, Patient, WaitingList)
from medical_records.services import delete_patient_permanently, patient_contents
from messaging.models import Conversation, Message, Task

from .models import CashClosing, Expense, Invoice, Payment
from .reports import home_figures, period_report
from .services import (
    BillingError, add_payment, cancel_payment, cash_day, close_cash, close_consultation, debt_by_age)
from .words import amount_words


class Lot5Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        create = UserProfile.objects.create_user
        cls.users = {role: create(role, user_type=role) for role in (
            'doctor', 'replacement', 'nurse', 'secretary', 'accountant')}
        cls.users['admin'] = create('admin', is_staff=True)
        cls.doctor = cls.users['doctor']
        cls.patient = cls.make_patient('Zoé', 'Fictif')
        cls.act = MedicalAct.objects.create(name='Consultation', price=2000)

    @staticmethod
    def make_patient(first, last, **fields):
        return Patient.objects.create(
            first_name=first, last_name=last, date_of_birth=date(1970, 1, 1), gender='female', **fields)

    def setUp(self):
        self.today = timezone.localdate()
        self.login('doctor')

    def login(self, role):
        self.client.force_login(self.users[role])

    def text(self, response):
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def invoice(self, *acts, patient=None, days_ago=0, doctor=None):
        consultation = Consultation.objects.create(patient=patient or self.patient, doctor=doctor or self.doctor)
        for act in acts or [self.act]:
            ConsultationAct.objects.create(
                consultation=consultation, medical_act=act, price=act.price_for(consultation.patient))
        invoice = close_consultation(consultation)[0]
        if days_ago:
            Invoice.objects.filter(pk=invoice.pk).update(invoice_date=self.today - timedelta(days=days_ago))
            invoice.refresh_from_db()
        return invoice

    def act_on(self, invoice, **data):
        response = self.client.post(reverse('billing:invoice_detail', args=[invoice.pk]), data)
        invoice.refresh_from_db()
        return response

    def sheet(self, response):
        """Texte du classeur ; vérifie au passage que c'est bien un fichier Excel."""
        with zipfile.ZipFile(io.BytesIO(response.content)) as book:
            self.assertIsNone(book.testzip())
            return book.read('xl/worksheets/sheet1.xml').decode()


class BillingTests(Lot5Base):
    def test_payments_add_up_and_keep_their_details(self):
        invoice = self.invoice()
        self.login('secretary')
        self.act_on(invoice, action='pay', amount='500', method='cash')
        self.act_on(invoice, action='pay', amount='700,50', method='cheque', note='n° 12')
        self.assertEqual((invoice.amount_paid, invoice.status), (Decimal('1200.50'), 'partially_paid'))
        self.assertEqual([(p.amount, p.method, p.received_by, p.paid_on) for p in invoice.payments.order_by('pk')], [
            (500, 'cash', self.users['secretary'], self.today),
            (Decimal('700.50'), 'cheque', self.users['secretary'], self.today)])
        tomorrow = (self.today + timedelta(days=1)).isoformat()
        for bad in ({'amount': '800'}, {'amount': '10', 'method': 'unknown'}, {'amount': '10', 'paid_on': tomorrow},
                    {'amount': '10', 'paid_on': 'hier'}):
            self.act_on(invoice, **{'action': 'pay', 'method': 'cash', **bad})
        self.assertEqual(invoice.payments.count(), 2)

    def test_numbers_are_continuous_and_never_reused(self):
        numbers = [self.invoice().number for _ in range(3)]
        self.assertEqual(numbers, list(range(numbers[0], numbers[0] + 3)))
        Invoice.objects.order_by('pk').last().delete()
        self.assertEqual(self.invoice().number, numbers[-1] + 1)
        first, second = (add_payment(self.invoice(), 10, 'cash', self.doctor) for _ in range(2))
        self.assertEqual(second.number, first.number + 1)

    def test_discount_cancel_and_restore_keep_author_and_reason(self):
        invoice = self.invoice()
        for data in ({'action': 'discount', 'discount_amount': '100'}, {'action': 'cancel'}):
            self.act_on(invoice, **data)
        self.assertEqual((invoice.discount_amount, invoice.status), (0, 'pending'))
        self.act_on(invoice, action='discount', discount_amount='100', reason='Famille')
        self.act_on(invoice, action='cancel', reason='Doublon')
        self.assertEqual(invoice.status, 'cancelled')
        self.act_on(invoice, action='pay', amount='10', method='cash')
        self.assertFalse(invoice.payments.exists())
        self.act_on(invoice, action='restore', reason='Erreur')
        self.assertEqual(invoice.status, 'pending')
        self.assertEqual(
            list(invoice.events.order_by('pk').values_list('kind', 'reason', 'author')),
            [('discount', 'Famille', self.doctor.pk), ('cancelled', 'Doublon', self.doctor.pk),
             ('restored', 'Erreur', self.doctor.pk)])
        self.assertContains(self.client.get(reverse('billing:invoice_detail', args=[invoice.pk])), 'Doublon')

    def test_discount_in_percent(self):
        invoice = self.invoice()
        total = invoice.total_amount
        page = reverse('billing:invoice_detail', args=[invoice.pk])
        self.assertContains(self.client.get(page), 'id="discount-form"')
        self.act_on(invoice, action='discount', discount_amount='12,5', discount_unit='percent', reason='Famille')
        self.assertEqual(invoice.discount_amount, (total * Decimal('0.125')).quantize(Decimal('0.01')))
        self.assertEqual(invoice.events.get().reason, '12,5 % : Famille')
        kept = invoice.discount_amount
        for bad in ({'discount_amount': '101', 'reason': 'x'}, {'discount_amount': '10'}):
            self.act_on(invoice, action='discount', discount_unit='percent', **bad)
        self.assertEqual((invoice.discount_amount, invoice.events.count()), (kept, 1))
        self.act_on(invoice, action='discount', discount_amount='100', discount_unit='percent', reason='Gratuit')
        self.assertEqual((invoice.discount_amount, invoice.unpaid_amount, invoice.status), (total, 0, 'paid'))

    def test_paid_invoice_is_cancelled_only_after_its_payments(self):
        invoice = self.invoice()
        payment = add_payment(invoice, 2000, 'cash', self.doctor)
        self.act_on(invoice, action='cancel', reason='Erreur')
        self.assertEqual(invoice.status, 'paid')
        url = reverse('billing:payment_cancel', args=[payment.pk])
        self.client.post(url, {'reason': ''})
        payment.refresh_from_db()
        self.assertIsNone(payment.cancelled_at)
        self.client.post(url, {'reason': 'Mauvaise facture'})
        self.act_on(invoice, action='cancel', reason='Erreur')
        self.assertEqual((invoice.status, invoice.amount_paid), ('cancelled', 0))

    def test_act_added_after_the_consultation(self):
        invoice, ecg = self.invoice(), MedicalAct.objects.create(name='ECG', price=1500)
        add_payment(invoice, 2000, 'cash', self.doctor)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, 'paid')
        self.login('accountant')
        self.assertEqual(self.act_on(invoice, action='add_act', medical_act=ecg.pk, reason='Oubli').status_code, 403)
        self.login('secretary')
        self.act_on(invoice, action='add_act', medical_act=ecg.pk, reason='Oubli')
        self.assertEqual((invoice.total_amount, invoice.status), (3500, 'partially_paid'))
        self.assertTrue(ConsultationAct.objects.filter(consultation=invoice.consultation, medical_act=ecg).exists())
        self.assertEqual(invoice.events.get().kind, 'act_added')

    def test_insurer_price_and_snapshot(self):
        cnas = Insurer.objects.create(name='CNAS')
        InsurerPrice.objects.create(medical_act=self.act, insurer=cnas, price=1200)
        insured = self.make_patient('Ali', 'Test', insurer=cnas, insurance_number='A1', coverage_rate=80)
        invoice = self.invoice(patient=insured)
        self.assertEqual((invoice.total_amount, invoice.insurance_share, invoice.patient_share), (1200, 960, 240))
        insured.coverage_rate = 50
        insured.save()
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).coverage_rate, 80)
        self.assertEqual(self.invoice().total_amount, 2000)

    def test_filters_totals_and_export(self):
        old, new = self.invoice(days_ago=40), self.invoice(doctor=self.users['replacement'])
        cancelled = self.invoice()
        self.act_on(cancelled, action='cancel', reason='x')
        add_payment(new, 500, 'card', self.doctor)
        url = reverse('billing:invoice_list')

        def found(**query):
            return {invoice.pk for invoice in self.client.get(url, query).context['page_obj']}

        self.assertEqual(found(), {old.pk, new.pk, cancelled.pk})
        self.assertEqual(found(**{'from': (self.today - timedelta(days=5)).isoformat()}), {new.pk, cancelled.pk})
        self.assertEqual(found(status='partially_paid'), {new.pk})
        self.assertEqual(found(doctor=self.users['replacement'].pk), {new.pk})
        self.assertEqual(found(q=str(old.number)), {old.pk})
        self.assertEqual(found(q='fictif zoé'), {old.pk, new.pk, cancelled.pk})
        totals = self.client.get(url, {'q': 'Fictif'}).context['totals']
        self.assertEqual((totals['amount'], totals['paid'], totals['unpaid']), (4000, 500, 3500))

        page = self.sheet(self.client.get(reverse('billing:invoice_export'), {'status': 'partially_paid'}))
        self.assertEqual(page.count('<row'), 2)
        self.assertIn('Fictif', page)
        self.assertEqual(AccessLog.objects.filter(action='export').count(), 1)

    def test_statement_and_printed_pages(self):
        invoice = self.invoice()
        payment = add_payment(invoice, 500, 'cash', self.doctor)
        other = self.invoice()
        page = self.client.get(reverse('billing:patient_statement_print', args=[self.patient.pk]))
        self.assertEqual((page.context['balance'], len(page.context['rows'])), (3500, 3))
        self.assertEqual(self.client.get(
            reverse('billing:patient_invoice_list', args=[self.patient.pk])).context['balance'], 3500)
        receipt = self.client.get(reverse('billing:receipt_print', args=[payment.pk]))
        self.assertContains(receipt, 'cinq cents dinars')
        self.assertEqual(receipt.context['remaining'], 1500)
        add_payment(invoice, 1500, 'cash', self.doctor)
        self.assertEqual(self.client.get(
            reverse('billing:receipt_print', args=[payment.pk])).context['remaining'], 1500)
        self.assertContains(self.client.get(reverse('billing:invoice_print', args=[other.pk])), 'deux mille dinars')
        self.assertEqual(amount_words(Decimal('1280.50')), 'mille deux cent quatre-vingts dinars et cinquante centimes')

    def test_unpaid_ages_total_and_reminders(self):
        late = self.make_patient('Vieux', 'Compte')
        self.invoice(patient=late, days_ago=100)
        self.invoice()
        self.login('secretary')
        page = self.client.get(reverse('billing:unpaid_invoice_list'))
        self.assertEqual([p.pk for p in page.context['page_obj']], [late.pk, self.patient.pk])
        self.assertEqual(page.context['grand_total'], 4000)
        self.assertEqual(sum(band[2] for band in debt_by_age()), 4000)
        self.client.post(reverse('billing:debt_reminder_add', args=[late.pk]),
                         {'channel': 'phone', 'note': 'Passera lundi', 'back': 'unpaid'})
        self.assertContains(self.client.get(reverse('billing:unpaid_invoice_list')), 'Passera lundi')


class CashTests(Lot5Base):
    def test_day_closing_locks_the_day(self):
        invoice = self.invoice()
        payment = add_payment(invoice, 600, 'cash', self.doctor)
        add_payment(invoice, 400, 'card', self.doctor)
        self.login('secretary')
        self.client.post(reverse('billing:expense_add'), {
            'spent_on': self.today, 'label': 'Gants', 'category': 'supplies', 'amount': '100', 'method': 'cash'})
        day = cash_day(self.today)
        self.assertEqual((day['total_received'], day['total_spent'], day['expected_cash']), (1000, 100, 500))
        url = reverse('billing:cash_day')
        self.client.post(url, {'counted_cash': '450'})
        self.assertFalse(CashClosing.objects.exists())
        self.client.post(url, {'counted_cash': '450', 'note': 'Monnaie rendue en trop'})
        closing = CashClosing.objects.get()
        self.assertEqual((closing.expected_cash, closing.difference, closing.closed_by), (500, -50, self.users['secretary']))
        with self.assertRaises(BillingError):
            add_payment(invoice, 10, 'cash', self.doctor)
        with self.assertRaises(BillingError):
            close_cash(self.today, 450, self.doctor, 'encore')
        self.assertEqual(self.client.post(url, {'action': 'reopen', 'reason': 'x'}).status_code, 403)
        self.login('doctor')
        self.client.post(url, {'action': 'reopen', 'reason': 'Oubli'})
        add_payment(invoice, 10, 'cash', self.doctor)
        self.assertEqual(payment.invoice.payments.count(), 3)

    def test_cancelling_after_closing_becomes_a_refund(self):
        yesterday = self.today - timedelta(days=1)
        invoice = self.invoice(days_ago=1)
        payment = add_payment(invoice, 600, 'cash', self.doctor, yesterday)
        close_cash(yesterday, 600, self.doctor, '')
        self.assertEqual(cancel_payment(payment, self.doctor, 'Erreur'), 'refund')
        self.assertEqual(cash_day(yesterday)['total_received'], 600)
        self.assertEqual(cash_day(self.today)['total_received'], -600)
        invoice.refresh_from_db()
        self.assertEqual((invoice.amount_paid, invoice.status), (0, 'pending'))
        with self.assertRaises(BillingError):
            cancel_payment(payment, self.doctor, 'Encore')
        for item in Payment.objects.all():
            self.assertEqual(self.client.get(reverse('billing:receipt_print', args=[item.pk])).status_code, 200)

    def test_who_opens_the_cash_pages(self):
        cash, old = reverse('billing:cash_day'), {'date': (self.today - timedelta(days=20)).isoformat()}
        for role, allowed, past in (('doctor', 200, 200), ('accountant', 200, 200), ('secretary', 200, 403),
                                    ('replacement', 200, 403), ('nurse', 403, 403), ('admin', 403, 403)):
            self.login(role)
            self.assertEqual(self.client.get(cash).status_code, allowed, role)
            self.assertEqual(self.client.get(cash, old).status_code, past, role)
        for name in ('expense_list', 'invoice_export', 'revenue_report'):
            for role, status in (('doctor', 200), ('accountant', 200), ('secretary', 403), ('nurse', 403)):
                self.login(role)
                self.assertEqual(self.client.get(reverse(f'billing:{name}')).status_code, status, (name, role))

    def test_report_and_home_figures(self):
        invoice = self.invoice()
        add_payment(invoice, 1500, 'cash', self.doctor)
        expense = Expense.objects.create(
            spent_on=self.today, label='Loyer', category='rent', amount=400, method='transfer', created_by=self.doctor)
        report = period_report(self.today, self.today)
        self.assertEqual((report['income'], report['spent'], report['profit']), (1500, 400, 1100))
        self.assertEqual(report['by_doctor'][0][1], 1500)
        self.assertEqual(report['by_act'], [('Consultation', 1, 2000)])
        self.client.post(reverse('billing:expense_cancel', args=[expense.pk]), {'reason': 'Doublon'})
        self.assertEqual(period_report(self.today, self.today)['spent'], 0)
        figures = home_figures()
        self.assertEqual((figures['today_income'], figures['month_income'], figures['today_visits']), (1500, 1500, 1))
        self.assertContains(self.client.get(reverse('home')), 'id="home-revenue"')

    def test_old_payments_are_moved_to_the_new_table(self):
        def visit():
            return Consultation.objects.create(patient=self.patient, doctor=self.doctor, status='completed')

        paid = Invoice.objects.create(
            consultation=visit(), patient=self.patient, total_amount=2000, amount_paid=700,
            discount_amount=100, status='partially_paid')
        cancelled = Invoice.objects.create(
            consultation=visit(), patient=self.patient, total_amount=900, amount_paid=900,
            status='cancelled')
        migration = importlib.import_module('billing.migrations.0005_existing_payments').Migration
        forward = next(step for step in migration.operations if hasattr(step, 'code'))
        Invoice.objects.update(number=None)
        forward.code(apps, mock.Mock())
        paid.refresh_from_db()
        cancelled.refresh_from_db()
        payment = paid.payments.get()
        self.assertEqual((paid.number, paid.amount_paid, paid.status), (paid.pk, 700, 'partially_paid'))
        self.assertEqual((payment.amount, payment.method, payment.paid_on), (700, 'unknown', paid.invoice_date))
        self.assertEqual((cancelled.amount_paid, cancelled.payments.filter(cancelled_at=None).count()), (0, 0))


class AgendaTests(Lot5Base):
    def setUp(self):
        super().setUp()
        # Un lundi à venir : jour ouvert avec les réglages d'origine.
        self.monday = self.today + timedelta(days=7 - self.today.weekday() + 7)

    def book(self, day=None, start=time(10), minutes=20, **fields):
        end = (datetime.combine(self.today, start) + timedelta(minutes=minutes)).time()
        return Appointment.objects.create(**{
            'patient': self.patient, 'date': day or self.monday, 'start_time': start, 'end_time': end,
            'doctor': self.doctor, **fields})

    def test_three_views_with_filters(self):
        room = Room.objects.create(name='Salle 1')
        mine = self.book(room=room)
        other = self.book(start=time(11), doctor=self.users['replacement'])
        orphan = self.book(start=time(12), doctor=None)
        url = reverse('appointments:appointment_list')
        for view in ('day', 'week', 'month', 'nimporte'):
            page = self.client.get(url, {'view': view, 'date': self.monday.isoformat()})
            for item in (mine, other, orphan):
                self.assertContains(page, reverse('appointments:appointment_detail', args=[item.pk]))

        def shown(**query):
            context = self.client.get(url, {'view': 'day', 'date': self.monday.isoformat(), **query}).context
            return {item['appointment'].pk for column in context['grid']['columns'] for item in column['items']}

        self.assertEqual(shown(), {mine.pk, other.pk, orphan.pk})
        self.assertEqual(shown(by='room'), {mine.pk, other.pk, orphan.pk})
        self.assertEqual(shown(doctor=self.doctor.pk), {mine.pk})
        self.assertEqual(shown(room=room.pk), {mine.pk})
        for bad in ({'date': '9999-12-31'}, {'date': 'x'}, {'week': '99999999999'}, {'doctor': 'x'}, {'room': '9' * 30}):
            self.assertEqual(self.client.get(url, {'view': 'month', **bad}).status_code, 200, bad)

    def test_overlapping_appointments_are_side_by_side(self):
        for minute in (0, 10):
            self.book(start=time(10, minute))
        self.book(start=time(15))
        page = self.client.get(reverse('appointments:appointment_list'), {
            'view': 'day', 'date': self.monday.isoformat(), 'doctor': self.doctor.pk})
        items = page.context['grid']['columns'][0]['items']
        self.assertEqual([(item['left'], item['width']) for item in items], [(0, 50), (50, 50), (0, 100)])

    def move(self, appointment, **data):
        response = self.client.post(reverse('appointments:appointment_move', args=[appointment.pk]), {
            'date': self.monday.isoformat(), 'start': '15:00', **data})
        appointment.refresh_from_db()
        return response

    def test_move_with_the_mouse(self):
        item, other = self.book(minutes=45), self.book(start=time(14))
        self.assertEqual(self.move(item, doctor=self.users['replacement'].pk).json(), {'ok': True})
        self.assertEqual((item.start_time, item.end_time, item.doctor), (time(15), time(15, 45), self.users['replacement']))
        refused = self.move(item, start='14:00', doctor=self.doctor.pk)
        self.assertEqual(refused.status_code, 409)
        self.assertIn('chevauche', refused.json()['confirm'])
        self.assertEqual(item.start_time, time(15))
        self.assertEqual(self.move(item, start='14:00', doctor=self.doctor.pk, force='1').status_code, 200)
        past = self.move(item, date=(self.today - timedelta(days=1)).isoformat(), force='1')
        self.assertEqual((past.status_code, item.date), (409, self.monday))
        self.assertEqual(self.move(item, start='23:50', force='1').status_code, 409)
        self.assertEqual(self.move(item, date='x').status_code, 400)
        day = (self.monday + timedelta(days=1)).isoformat()
        self.move(item, date=day, start='')
        self.assertEqual((item.date.isoformat(), item.start_time), (day, time(14)))
        Appointment.objects.filter(pk=other.pk).update(status='completed')
        self.assertEqual(self.move(other, force='1').status_code, 409)
        self.login('accountant')
        self.assertEqual(self.move(item).status_code, 403)

    def test_hours_leave_and_free_slots(self):
        self.login('nurse')
        url = reverse('appointments:doctor_schedule', args=[self.doctor.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.login('doctor')
        hours = {'minutes': 30, 'start1_0': '08:00', 'end1_0': '09:00', 'start2_0': '14:00', 'end2_0': '14:30'}
        for bad in ({'end1_0': ''}, {'end1_0': '07:00'}, {'start2_0': '08:30'}):
            self.assertEqual(self.client.post(url, {**hours, **bad}).status_code, 200, bad)
        self.assertEqual(self.client.post(url, hours).status_code, 302)
        self.assertEqual(DoctorSchedule.objects.get().hours, {'0': [['08:00', '09:00'], ['14:00', '14:30']]})
        starts = [(day, start) for day, start, _ in free_slots(self.monday, self.doctor, limit=4)]
        week = self.monday + timedelta(days=7)
        self.assertEqual(starts, [(self.monday, time(8)), (self.monday, time(8, 30)), (self.monday, time(14)), (week, time(8))])
        self.book()
        self.assertEqual(self.client.post(
            url, {'action': 'leave', 'first_day': self.monday, 'last_day': self.monday}).status_code, 302)
        self.assertEqual(first_free_slot(self.monday, self.doctor)[0], week)
        self.client.post(reverse('appointments:leave_delete', args=[DoctorLeave.objects.get().pk]))
        self.assertEqual(first_free_slot(self.monday, self.doctor)[0], self.monday)
        slots = self.client.get(reverse('appointments:free_slots'), {
            'date': self.monday.isoformat(), 'doctor': self.doctor.pk}).json()['slots']
        self.assertEqual((slots[0]['date'], slots[0]['start'], slots[0]['end']), (self.monday.isoformat(), '08:00', '08:30'))
        self.assertEqual(self.client.get(reverse('appointments:free_slots'), {'date': 'x', 'kind': 'x'}).status_code, 200)

    def add(self, query='', **data):
        return self.client.post(reverse('appointments:appointment_add') + query, {
            'patient': self.patient.pk, 'doctor': self.doctor.pk, 'date': self.monday.isoformat(), 'start_time': '10:00', **data})

    def test_kind_gives_the_duration(self):
        kind = AppointmentType.objects.create(name='Bilan', minutes=45)
        self.add(kind=kind.pk)
        item = Appointment.objects.get()
        self.assertEqual((item.kind, item.end_time), (kind, time(10, 45)))

    def test_repeated_appointments(self):
        self.book(self.monday + timedelta(days=7))
        self.assertEqual(self.add(repeat='1w').status_code, 200)
        response = self.add(repeat='1w', count='3')
        self.assertEqual(response.status_code, 302)
        first = Appointment.objects.exclude(series=None).order_by('date').first()
        series = Appointment.objects.filter(series=first.series).order_by('date', 'start_time')
        self.assertEqual([item.date for item in series], [self.monday + timedelta(days=7 * n) for n in range(3)])
        self.assertNotEqual(series[1].start_time, time(10))  # le créneau était pris
        self.client.post(reverse('appointments:series_cancel', args=[first.pk]))
        self.assertEqual([item.status for item in series.all()], ['scheduled', 'cancelled', 'cancelled'])

    def test_monthly_repeat_keeps_the_day(self):
        self.assertEqual(len(repeat_appointment(self.book(), '1m', 4)[0]), 3)

    def test_status_follows_the_patient(self):
        item = self.book(self.today)
        for status in ('confirmed', 'arrived'):
            self.client.post(reverse('appointments:appointment_status_update', args=[item.pk, status]))
        self.assertTrue(WaitingList.objects.filter(patient=self.patient).exists())
        self.client.post(reverse('medical_records:start_consultation', args=[self.patient.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, 'in_consultation')
        close_consultation(Consultation.objects.get(status='in_progress'))
        item.refresh_from_db()
        self.assertEqual(item.status, 'completed')

    def test_status_change_never_leaves_the_application(self):
        item = self.book()
        response = self.client.post(
            reverse('appointments:appointment_status_update', args=[item.pk, 'confirmed']), {'next': 'https://exemple.test/'})
        self.assertRedirects(response, reverse('appointments:appointment_list'))

    def test_missed_automatically_then_rescheduled(self):
        yesterday = self.today - timedelta(days=1)
        item = self.book(yesterday)
        ClinicSettings.objects.update_or_create(pk=ClinicSettings.load().pk or 1, defaults={'auto_missed': False})
        mark_missed()
        item.refresh_from_db()
        self.assertEqual(item.status, 'scheduled')
        ClinicSettings.objects.update(auto_missed=True)
        url = reverse('appointments:missed_appointments_list')
        page = self.client.get(url)
        self.assertEqual([a.pk for a in page.context['page_obj']], [item.pk])
        self.assertContains(page, 'Reprogrammer')
        self.assertEqual(missed_rates()[0][1:], (1, 1, 100))
        self.client.post(reverse('appointments:missed_reminder_add', args=[item.pk]), {'channel': 'phone', 'note': 'Ne répond pas'})
        self.assertContains(self.client.get(url), 'Ne répond pas')
        self.add(f'?patient={self.patient.pk}&from={item.pk}')
        self.assertEqual(Appointment.objects.get(date=self.monday).rescheduled_from, item)
        self.assertEqual(len(self.client.get(url).context['page_obj']), 0)
        self.assertEqual(len(self.client.get(url, {'all': 1}).context['page_obj']), 1)

    def test_seen_patient_is_not_marked_missed(self):
        yesterday = self.today - timedelta(days=1)
        item = self.book(yesterday)
        visit = Consultation.objects.create(patient=self.patient, doctor=self.doctor, status='completed')
        Consultation.objects.filter(pk=visit.pk).update(started_at=timezone.now() - timedelta(days=1))
        mark_missed()
        item.refresh_from_db()
        self.assertNotEqual(item.status, 'missed')

    def test_setup_is_for_the_administrator(self):
        url = reverse('appointments:setup')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.login('admin')
        page = self.client.get(url)
        data = {}
        for prefix in ('kind', 'room', 'insurer'):
            data.update({f'{prefix}-TOTAL_FORMS': 1, f'{prefix}-INITIAL_FORMS': 0, f'{prefix}-0-active': 'on',
                         f'{prefix}-0-name': f'Nouveau {prefix}'})
        data['kind-0-minutes'] = 40
        kinds = AppointmentType.objects.count()
        self.assertEqual(page.status_code, 200)
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual((AppointmentType.objects.count(), Room.objects.count(), Insurer.objects.count()), (kinds + 1, 1, 1))
        self.assertEqual(self.client.get(reverse('dashboard:clinic_settings')).status_code, 200)


class OfficeTests(Lot5Base):
    def test_waiting_list_order_and_priority(self):
        other = self.make_patient('Ali', 'Urgent')
        for patient in (self.patient, other):
            self.client.post(reverse('medical_records:add_to_waiting_list', args=[patient.pk]))
        url = reverse('medical_records:waiting_priority', args=[other.pk])
        self.client.post(url, {'priority': '9'})
        self.client.post(url, {'priority': '2'})
        page = self.client.get(reverse('medical_records:patient_list'))
        self.assertEqual([entry.patient for entry in page.context['waiting_list']], [other, self.patient])
        self.assertContains(page, 'attend depuis')
        self.assertContains(self.client.get(reverse('home')), 'Urgent')

    def test_patient_export_is_for_the_doctor_and_logged(self):
        self.make_patient('=1+1', 'Formule')
        url = reverse('medical_records:patient_export')
        for role in ('secretary', 'nurse', 'accountant', 'replacement', 'admin'):
            self.login(role)
            self.assertEqual(self.client.get(url).status_code, 403, role)
        self.login('doctor')
        page = self.sheet(self.client.get(url, {'q': 'Formule'}))
        self.assertEqual(page.count('<row'), 2)
        self.assertNotIn('<f>', page)
        log = AccessLog.objects.get(action='export')
        self.assertEqual((log.user, log.patient_id), (self.doctor, 0))

    def test_patient_page_shows_balance_and_insurance(self):
        cnas = Insurer.objects.create(name='CNAS')
        Patient.objects.filter(pk=self.patient.pk).update(insurer=cnas, insurance_number='77', coverage_rate=80)
        self.invoice()
        page = self.client.get(reverse('medical_records:patient_detail', args=[self.patient.pk]))
        self.assertContains(page, 'Reste à payer : 2\xa0000,00 DA')
        self.assertContains(page, 'CNAS, n° 77, 80 %')
        self.assertContains(page, reverse('billing:patient_invoice_list', args=[self.patient.pk]))

    def test_act_prices_by_insurer_with_history(self):
        cnas = Insurer.objects.create(name='CNAS')
        url = reverse('dashboard:medicalact_update', args=[self.act.pk])
        data = {'name': 'Consultation', 'category': 'consultation', 'duration_minutes': 20, 'price': '2500',
                'prices-TOTAL_FORMS': 1, 'prices-INITIAL_FORMS': 0, 'prices-0-insurer': cnas.pk, 'prices-0-price': '1500'}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.act.refresh_from_db()
        self.assertEqual((self.act.price, self.act.duration_minutes, self.act.insurer_prices.get().price), (2500, 20, 1500))
        changes = self.client.get(url).context['changes']
        self.assertIn(('CNAS', None, 1500), [(c['label'], c['old'], c['new']) for c in changes])
        self.assertIn(('Prix du catalogue', 2000, 2500), [(c['label'], c['old'], c['new']) for c in changes])
        self.assertEqual(changes[0]['user'], self.doctor)
        self.assertContains(self.client.get(reverse('dashboard:medicalact_list')), 'CNAS : 1500')

    def talk(self):
        conversation = Conversation.objects.create()
        conversation.participants.add(self.doctor, self.users['secretary'])
        return conversation

    def test_messages_arrive_without_reloading(self):
        conversation = self.talk()
        first = Message.objects.create(conversation=conversation, sender=self.doctor, content='Bonjour')
        self.login('secretary')
        self.assertEqual(self.client.get(reverse('messaging:unread_count')).json(), {'unread': 1})
        self.assertEqual(self.client.get(
            reverse('messaging:conversation_detail', args=[conversation.pk])).context['last_id'], first.pk)
        Message.objects.create(
            conversation=conversation, sender=self.doctor, content='<script>x</script>', patient=self.patient)
        url = reverse('messaging:new_messages', args=[conversation.pk])
        answer = self.client.get(url, {'after': first.pk}).json()
        self.assertNotIn('<script>', answer['html'])
        self.assertNotIn('Bonjour', answer['html'])
        self.assertIn(reverse('medical_records:patient_detail', args=[self.patient.pk]), answer['html'])
        self.assertEqual(answer['unread'], 0)
        self.assertEqual(self.client.get(url, {'after': answer['last']}).json()['html'], '')
        self.login('doctor')
        self.assertEqual(self.client.get(url, {'after': answer['last']}).json()['read_until'], answer['last'])
        self.login('nurse')
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_message_about_a_patient(self):
        page = self.client.get(reverse('messaging:start_conversation'), {'patient': self.patient.pk})
        self.assertContains(page, 'value="Zoé Fictif"')
        self.client.post(reverse('messaging:start_conversation'), {
            'recipient_username': 'secretary', 'recipient': self.users['secretary'].pk,
            'initial_message': 'Voir', 'patient': self.patient.pk})
        self.assertEqual(Message.objects.get().patient, self.patient)

    def test_tasks(self):
        url, secretary = reverse('messaging:task_list'), self.users['secretary']
        self.assertContains(self.client.get(url, {'patient': self.patient.pk}), 'Rappeler ce patient')
        data = {'title': 'Rappeler', 'due_on': self.today, 'assigned_to': secretary.pk, 'patient': self.patient.pk}
        self.client.post(url, {**data, 'due_on': self.today - timedelta(days=1)})
        self.assertFalse(Task.objects.exists())
        self.client.post(url, data)
        task = Task.objects.get()
        self.login('accountant')
        self.assertEqual(self.client.post(reverse('messaging:task_toggle', args=[task.pk])).status_code, 404)
        self.login('secretary')
        self.assertContains(self.client.get(reverse('home')), 'Marquer comme fait')
        self.assertEqual(self.client.post(reverse('messaging:task_delete', args=[task.pk])).status_code, 403)
        self.client.post(reverse('messaging:task_toggle', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.done_by, secretary)
        self.assertNotContains(self.client.get(reverse('home')), 'Marquer comme fait')

    def test_permanent_deletion_takes_payments_and_tasks(self):
        add_payment(self.invoice(), 100, 'cash', self.doctor)
        Task.objects.create(title='x', patient=self.patient, assigned_to=self.doctor)
        contents = dict(patient_contents(self.patient))
        self.assertEqual((contents['paiements'], contents['tâches']), (1, 1))
        delete_patient_permanently(self.patient)
        self.assertFalse(Payment.objects.exists() or Task.objects.exists() or Invoice.objects.exists())

    def test_every_new_link_is_protected(self):
        self.client.logout()
        for name in ('billing:cash_day', 'billing:expense_list', 'billing:invoice_export', 'appointments:free_slots',
                     'appointments:setup', 'medical_records:patient_export', 'messaging:task_list', 'messaging:unread_count'):
            self.assertIn(self.client.get(reverse(name)).status_code, (302, 401, 403), name)
