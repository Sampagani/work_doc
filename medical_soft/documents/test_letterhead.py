"""En-tête et pied de page communs à toutes les impressions."""
import re

from django.urls import reverse

from accounts.models import UserProfile
from billing.models import Invoice
from dashboard.models import ClinicSettings
from documents.letterhead import letterhead
from documents.models import DocumentPrint

from .test_lot6 import Base, picture


class LetterheadTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = UserProfile.objects.create_user('chef', is_staff=True)
        self.url = reverse('dashboard:letterhead')

    def data(self, **values):
        return {'print_header': 'on', 'print_footer': 'on', 'logo_position': 'left', 'header_left': '{cabinet}',
                'header_right': 'Dr {medecin}', 'footer_text': 'Sur rendez-vous\nTél. {telephone}', **values}

    def invoice(self):
        return Invoice.objects.create(consultation=self.visit, patient=self.patient, total_amount=1000)

    def pages(self):
        """Une page de chaque famille d'impression."""
        invoice = self.invoice()
        return {
            'document': reverse('prescriptions:print_prescription_html', args=[self.prescription().pk]),
            'facture': reverse('billing:invoice_print', args=[invoice.pk]),
            'relevé': reverse('billing:patient_statement_print', args=[self.patient.pk])}

    def test_default_text_is_the_previous_header(self):
        self.clinic(name='Cabinet A', address='1 rue B', phone='021')
        self.profile.speciality, self.profile.order_number = 'Cardiologie', ''
        head = letterhead(ClinicSettings.load(), self.doctor)
        self.assertEqual(head.left, ['Cabinet A', '1 rue B', 'Tél. : 021'])
        self.assertEqual(head.right[0], 'Dr Doctor')
        self.assertFalse(any('ordre' in line for line in head.right))
        self.assertFalse(head.has_footer)

    def test_print_without_doctor(self):
        self.clinic(name='Cabinet A', header_left='Dr {medecin}\nDiplômé', header_right='{cabinet}\nDr {medecin}')
        head = letterhead(ClinicSettings.load())
        self.assertEqual((head.left, head.right), ([], ['Cabinet A']))

    def test_saved_text_is_on_every_print(self):
        self.clinic(name='Cabinet A', phone='021')
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.post(self.url, self.data(header_left='{cabinet}\nUrgences 24h')), self.url)
        self.client.force_login(self.doctor)
        for name, url in self.pages().items():
            with self.subTest(name):
                page = self.client.get(url)
                self.assertContains(page, '<strong>Cabinet A</strong>')
                self.assertContains(page, 'Urgences 24h')
                self.assertContains(page, 'Tél. 021')

    def test_only_the_administrator(self):
        for role in self.users:
            self.login(role)
            self.assertEqual(self.client.get(self.url).status_code, 403, role)
            self.assertEqual(self.client.post(self.url, self.data()).status_code, 403, role)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), 'Aperçu')

    def test_preview_saves_nothing(self):
        self.client.force_login(self.admin)
        page = self.client.post(self.url, self.data(header_left='Essai <b>', preview='1'))
        self.assertContains(page, 'Essai &lt;b&gt;')
        self.assertContains(page, 'Prénom NOM')
        self.assertFalse(ClinicSettings.objects.exists())
        self.assertContains(self.client.post(self.url, self.data(header_left='{patient}', preview='1')), 'Mot inconnu')

    def test_refused_texts(self):
        self.client.force_login(self.admin)
        for values in ({'header_left': '{patient}'}, {'header_right': 'a\n' * 9 + 'b'}, {'footer_text': 'a\nb\nc\nd\ne'}):
            self.assertEqual(self.client.post(self.url, self.data(**values)).status_code, 200, values)
        self.assertFalse(ClinicSettings.objects.exists())

    def test_arabic_text_gives_a_warning(self):
        self.client.force_login(self.admin)
        page = self.client.post(self.url, self.data(header_right='الدكتور'), follow=True)
        self.assertContains(page, "s&#x27;imprimeront depuis le navigateur")

    def test_images_replace_the_texts(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, self.data(
            header_left='الدكتور', header_image=picture('haut.png', (900, 200)), footer_image=picture('bas.png', (900, 60))))
        head = letterhead(ClinicSettings.load(), self.doctor)
        self.assertEqual((head.left, head.right, head.footer), ([], [], []))
        self.client.force_login(self.doctor)
        # L'image remplace aussi un texte que le PDF ne sait pas écrire.
        response = self.client.get(self.issue('prescription', self.prescription().pk, header='on', footer='on').url)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertGreaterEqual(response.content.count(b'/Subtype /Image'), 2)
        self.assertTrue(self.may_open('accountant', ClinicSettings.load().header_image))

    def test_legal_ids_once_on_invoices(self):
        self.clinic(legal_ids='NIF 123')
        url = reverse('billing:invoice_print', args=[self.invoice().pk])
        self.assertContains(self.client.get(url), 'NIF 123', count=1)
        self.clinic(footer_text='{identifiants}', print_footer=True)
        self.assertNotContains(self.client.get(url), 'paper-ids')
        self.clinic(print_footer=False)
        self.assertContains(self.client.get(url), 'NIF 123', count=1)

    def test_pdf_keeps_room_for_long_texts(self):
        self.clinic(header_left='\n'.join(['Une ligne assez longue pour la moitié de la feuille'] * 5), header_right='',
                    footer_text='\n'.join(['Pied de page'] * 4), logo=picture('logo.png', (200, 200)))
        for position in ('left', 'center'):
            self.clinic(logo_position=position)
            for paper in ('A5', 'A4'):
                response = self.client.get(self.issue(
                    'prescription', self.prescription(12).pk, paper=paper, header='on', footer='on').url)
                self.assertEqual(response['Content-Type'], 'application/pdf')

    def test_old_copy_stays_without_footer(self):
        self.clinic(footer_text='Nouveau pied')
        item = self.prescription()
        url = self.issue('prescription', item.pk, footer='on').url
        self.assertContains(self.client.get(url + '?html=1'), 'Nouveau pied')
        copy = DocumentPrint.objects.get()
        del copy.options['footer']
        copy.save()
        self.assertNotContains(self.client.get(url + '?html=1'), 'Nouveau pied')
        self.assertEqual(self.client.get(url)['Content-Type'], 'application/pdf')


class DuplexTests(Base):
    def page_count(self, url):
        response = self.client.get(url)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        return int(re.search(rb'/Count (\d+)', response.content)[1])

    def test_long_prescription_is_guided(self):
        url, auto = self.issue('prescription', self.prescription(14).pk, header='on', duplex='on').url.split('?')
        self.assertEqual(auto, 'auto=1')
        page = self.client.get(f'{url}?{auto}')
        self.assertContains(page, 'Imprimer le recto')
        self.assertContains(page, 'Feuille remise, imprimer le verso')
        self.assertEqual([self.page_count(f'{url}?{part}') for part in ('page=1', 'page=2', 'all=1')], [1, 1, 2])
        for wrong in ('0', '3'):
            self.assertEqual(self.client.get(f'{url}?page={wrong}').status_code, 404)
        self.assertEqual(DocumentPrint.objects.count(), 1)

    def test_third_page_needs_a_new_sheet(self):
        page = self.client.get(self.issue('prescription', self.prescription(28).pk, header='on', duplex='on').url)
        self.assertEqual(list(page.context['pages']), [1, 2, 3])
        self.assertContains(page, 'Feuille mise, imprimer la page 3')

    def test_no_guide_when_it_is_useless(self):
        self.assertEqual(self.page_count(self.issue('prescription', self.prescription(2).pk, header='on', duplex='on').url), 1)
        self.assertEqual(self.page_count(self.issue('prescription', self.prescription(14).pk, header='on').url), 2)
        # Une lettre et son ECG ne sont pas concernés.
        self.issue('summary', self.patient.pk, duplex='on')
        self.assertFalse(DocumentPrint.objects.get(document__kind='summary').options['duplex'])
