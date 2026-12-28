"""Menu de l'application : le seul endroit à modifier pour ajouter ou déplacer une page.

Chacun ne voit que les pages que son rôle peut ouvrir (accounts/permissions.py).
"""
from datetime import datetime, timedelta

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from accounts.permissions import NURSE, NURSE_FORBIDDEN_ACTIONS, can_open, can_prescribe, is_admin, is_care_staff
from analyses.services import unread_orders
from appointments.models import Appointment
from appointments.services import Hours
from billing.services import consultation_total
from medical_records.models import Consultation, WaitingList

# (code, nom, nom court, icône, page, applications de cette partie, pages dessous)
SECTIONS = [
    ('home', 'Accueil', 'Accueil', 'fa-house', 'home', (), []),
    ('patients', 'Patients', 'Patients', 'fa-user-group', 'medical_records:patient_list',
     ('medical_records', 'documents', 'orientations', 'prescriptions', 'riskcalculation'), [
         ('Liste des patients', 'medical_records:patient_list'),
         ('Nouveau patient', 'medical_records:patient_add'),
         ('Réponses attendues', 'orientations:waiting_replies'),
         ('Carnet de confrères', 'orientations:colleague_list'),
         ('Vérifier un document', 'documents:verify_form'),
     ]),
    ('agenda', 'Agenda', 'Agenda', 'fa-calendar-days', 'appointments:appointment_list', ('appointments', 'reminders'), [
        ('Agenda', 'appointments:appointment_list'),
        ('Nouveau rendez-vous', 'appointments:appointment_add'),
        ('Rendez-vous manqués', 'appointments:missed_appointments_list'),
        ('Rappels aux patients', 'reminders:list'),
    ]),
    ('results', 'Résultats', 'Résultats', 'fa-flask', 'analyses:unread_list', ('analyses', 'lab_import'), [
        ('Résultats à lire', 'analyses:unread_list'),
        ('Reçus du laboratoire', 'lab_import:list'),
    ]),
    ('billing', 'Facturation', 'Factures', 'fa-receipt', 'billing:invoice_list', ('billing',), [
        ('Factures', 'billing:invoice_list'),
        ('Impayés', 'billing:unpaid_invoice_list'),
        ('Caisse du jour', 'billing:cash_day'),
        ('Dépenses', 'billing:expense_list'),
        ('Revenus', 'billing:revenue_report'),
    ]),
    ('messages', 'Messages', 'Messages', 'fa-envelope', 'messaging:inbox', ('messaging',), [
        ('Messagerie', 'messaging:inbox'),
        ('Nouveau message', 'messaging:start_conversation'),
        ('Tâches', 'messaging:task_list'),
    ]),
    ('catalogues', 'Catalogues', 'Catalogues', 'fa-book-medical', 'dashboard:medicine_list', ('dashboard',), [
        ('Médicaments', 'dashboard:medicine_list'),
        ('Importer les médicaments', 'dashboard:medicine_import'),
        ('Interactions', 'dashboard:safety_rules'),
        ('Analyses', 'dashboard:medicaltest_list'),
        ('Actes médicaux', 'dashboard:medicalact_list'),
        ('Modèles de consultation', 'medical_records:consultation_template_list'),
        ("Modèles d'ordonnance", 'prescriptions:template_list'),
        ('Modèles de certificat', 'orientations:certificate_template_list'),
    ]),
    ('settings', 'Réglages', 'Réglages', 'fa-sliders', 'dashboard:clinic_settings', ('system', 'accounts'), [
        ('Réglages du cabinet', 'dashboard:clinic_settings'),
        ('En-tête et pied de page', 'dashboard:letterhead'),
        ('Motifs, salles et assurances', 'appointments:setup'),
        ('Réglages des rappels', 'reminders:settings'),
        ('Codes du laboratoire', 'lab_import:codes'),
        ('Comptes', 'accounts:profile_list'),
        ('Sauvegardes', 'system:backups'),
        ("Journal d'accès", 'admin:accounts_accesslog_changelist'),
    ]),
]
PHONE_LINKS = 4  # en bas du téléphone, avant « Plus »
PHONE_ORDER = ['home', 'patients', 'agenda', 'messages', 'billing', 'settings']

# Menu d'une consultation : (titre, replié, [(nom, icône, page, paramètre, onglets)])
PATIENT_MENU = [
    ('Dossier', False, [
        ('Consultation', 'fa-stethoscope', 'medical_records:consultation_page', 'consultation', {'consultation_page'}),
        ('Dossier complet', 'fa-timeline', 'medical_records:patient_timeline', 'patient', set()),
        ('Ordonnances', 'fa-prescription-bottle', 'prescriptions:prescription_list', 'consultation', {'prescription_list'}),
        ('Analyses et imagerie', 'fa-vials', 'analyses:patient_analyses_list', 'consultation',
         {'analyses_list', 'analyses_detail', 'analyses_update'}),
        ('Documents', 'fa-folder-open', 'documents:patient_documents', 'patient', {'documents'}),
    ]),
    ('Créer', False, [
        ('Ordonnance', 'fa-prescription', 'prescriptions:create_prescription', 'query', {'prescription'}),
        ('Ordonnance spéciale', 'fa-pills', 'prescriptions:special_prescription_form', 'query', {'special_prescription'}),
        ("Demande d'analyses", 'fa-vial', 'analyses:analyses_test_create', 'consultation', {'analyses'}),
        ('Lettre', 'fa-envelope-open-text', 'orientations:orientation_letter_create', 'consultation', {'orientation'}),
        ('Certificat', 'fa-certificate', 'orientations:medical_certificate_create', 'consultation', {'certificate'}),
    ]),
    ('Historique et rapport', True, [
        ('Historique', 'fa-clock-rotate-left', 'medical_records:consultation_history', 'consultation', {'consultation_history'}),
        ('Comparer deux visites', 'fa-code-compare', 'medical_records:compare_consultations', 'patient', set()),
        ('Rapport patient', 'fa-chart-line', 'medical_records:patient_report', 'patient', {'patient_report'}),
    ]),
    ('Calculs de risque', True, [
        ('SCORE2', 'fa-calculator', 'riskcalculation:calculate_score2', 'consultation', {'score2'}),
        ('SCORE2-OP', 'fa-calculator', 'riskcalculation:calculate_score2_op', 'consultation', {'score2_op'}),
        ('SCORE2-Diabetes', 'fa-calculator', 'riskcalculation:calculate_score2_diabetes', 'consultation', {'score2_diabetes'}),
        ('CHA₂DS₂-VASc', 'fa-calculator', 'riskcalculation:cha2ds2_vasc', 'consultation', {'cha2ds2_vasc'}),
        ('HAS-BLED', 'fa-calculator', 'riskcalculation:has_bled', 'consultation', {'has_bled'}),
        ('DFG estimé', 'fa-calculator', 'riskcalculation:egfr', 'consultation', {'egfr'}),
    ]),
]

# Onglets du dossier, sous le nom du patient : (code, nom, page, paramètre). Une page les montre avec « record_tab ».
RECORD_TABS = [
    ('summary', 'Résumé', 'medical_records:patient_detail', 'patient'),
    ('consultation', 'Consultation', 'medical_records:consultation_page', 'consultation'),
    ('timeline', 'Dossier complet', 'medical_records:patient_timeline', 'patient'),
    ('prescriptions', 'Ordonnances', 'prescriptions:prescription_list', 'consultation'),
    ('analyses', 'Analyses', 'analyses:patient_analyses_list', 'consultation'),
    ('documents', 'Documents', 'documents:patient_documents', 'patient'),
    ('billing', 'Factures', 'billing:patient_invoice_list', 'patient'),
]

# Pages que leur vue réserve aux soignants : un administrateur sans rôle de soin y serait renvoyé à l'accueil.
CARE_ONLY = {
    'medical_records:patient_list', 'medical_records:patient_add', 'appointments:appointment_list',
    'appointments:appointment_add', 'appointments:missed_appointments_list'}

DAY_LINES = 8
DAY_DONE = 2  # patients déjà vus encore affichés


def _allowed(user, view):
    app = view.rpartition(':')[0]
    if view in CARE_ONLY and not is_care_staff(user):
        return False
    return is_admin(user) if app == 'admin' else can_open(user, view, app)


def sections(request):
    """Parties du menu ouvertes à cet utilisateur, avec celle de la page affichée."""
    match, user = request.resolver_match, request.user
    here, app = (match.view_name, match.app_name) if match else ('', '')
    listed = next((code for code, *_, pages in SECTIONS if here in [view for _, view in pages]), None)
    current = listed or next((code for code, *_, apps, _ in SECTIONS if app and app in apps), here)
    unread_results = unread_orders().count() if can_prescribe(user) or user.user_type == NURSE else 0
    # Les réglages restent hors du menu du comptable, qui n'a que la page des comptes à y voir.
    hidden = set() if is_care_staff(user) or is_admin(user) else {'settings'}
    found = []
    for code, label, short, icon, view, _, pages in SECTIONS:
        opened = [(name, page) for name, page in pages if _allowed(user, page)]
        if code in hidden or not (opened or view == 'home'):
            continue
        main = view == 'home' or _allowed(user, view)
        if not main and len(opened) == 1:  # une seule page ouverte à ce rôle : la partie porte son nom
            label = short = opened[0][0]
        found.append({
            'code': code, 'label': label, 'short': short, 'icon': icon, 'active': code == current, 'main': main,
            'url': reverse(view if main else opened[0][1]), 'count': unread_results if code == 'results' else 0,
            'pages': [{'label': name, 'url': reverse(page), 'active': page == here} for name, page in opened],
        })
    return found


def phone_sections(found):
    by_code = {section['code']: section for section in found if section['main']}
    return [by_code[code] for code in PHONE_ORDER if code in by_code][:PHONE_LINKS]


def patient_groups(user, consultation, tab):
    """Menu affiché pendant une consultation."""
    groups = []
    for title, folded, links in PATIENT_MENU:
        shown = []
        for label, icon, view, target, tabs in links:
            if not _allowed(user, view):
                continue
            if target == 'query':
                url = f'{reverse(view)}?consultation_id={consultation.pk}'
            else:
                url = reverse(view, args=[consultation.patient_id if target == 'patient' else consultation.pk])
            shown.append({'label': label, 'icon': icon, 'url': url, 'active': tab in tabs})
        if shown:
            groups.append({'title': title, 'folded': folded, 'open': any(link['active'] for link in shown), 'links': shown})
    return groups


def record_head(user, patient, tab, visit=None):
    """Nom du patient, actions et onglets, en haut des pages de son dossier."""
    open_visit = visit if visit and visit.status == 'in_progress' else patient.patient_consultations.filter(
        status='in_progress').order_by('-started_at').first()
    visit = visit or open_visit or patient.patient_consultations.order_by('-started_at').first()
    tabs = [{'label': label, 'active': code == tab,
             'url': reverse(view, args=[patient.pk if target == 'patient' else visit.pk])}
            for code, label, view, target in RECORD_TABS if (target == 'patient' or visit) and _allowed(user, view)]
    create = []
    if not patient.archived_at:
        if open_visit:
            create = [link for group in patient_groups(user, open_visit, None) if group['title'] == 'Créer'
                      for link in group['links']]
        create = [*create, {'label': 'Rendez-vous', 'icon': 'fa-calendar-plus',
                            'url': f"{reverse('appointments:appointment_add')}?patient={patient.pk}"}]
    create += [
        {'label': 'Tâche', 'icon': 'fa-list-check', 'url': f"{reverse('messaging:task_list')}?patient={patient.pk}"},
        {'label': 'Message à un collègue', 'icon': 'fa-envelope',
         'url': f"{reverse('messaging:start_conversation')}?patient={patient.pk}"},
    ]
    can_end = bool(tab == 'consultation' and open_visit and open_visit == visit) and not (
        user.user_type == NURSE and 'end_consultation' in NURSE_FORBIDDEN_ACTIONS)
    return {
        'tabs': tabs, 'create': create, 'open_visit': open_visit,
        'here': tab == 'consultation', 'resume': can_prescribe(user),
        'can_end': can_end, 'total': consultation_total(open_visit) if can_end else None,
        'can_start': not open_visit and not patient.archived_at and can_prescribe(user),
    }


def _minutes_label(delta):
    hours, minutes = divmod(max(0, int(delta.total_seconds() // 60)), 60)
    return f'{hours} h {minutes:02d}' if hours else f'{minutes} min'


def my_day(user):
    """Rendez-vous du jour, patients qui attendent et temps libre. Un médecin ne voit que les siens."""
    now = timezone.localtime()
    today = now.date()
    midnight = timezone.make_aware(datetime.combine(today, datetime.min.time()))
    appointments = Appointment.objects.filter(date=today).exclude(status__in=('cancelled', 'missed'))
    visits = Consultation.objects.filter(status='in_progress', started_at__gte=midnight)
    if can_prescribe(user):
        appointments = appointments.filter(Q(doctor=user) | Q(doctor=None))
        visits = visits.filter(doctor=user)
    appointments = list(appointments.select_related('patient').order_by('start_time', 'pk'))
    visits = {visit.patient_id: visit for visit in visits.select_related('patient')}
    waiting = {entry.patient_id: entry
               for entry in WaitingList.objects.filter(added_at__gte=midnight).select_related('patient')}

    def line(time, patient, state, detail='', url=None):
        return {'time': time, 'patient': patient, 'state': state, 'detail': detail,
                'url': url or reverse('medical_records:patient_detail', args=[patient.pk])}

    def present(time, patient):
        """Ligne d'un patient en consultation ou en salle d'attente, une seule fois."""
        visit, entry = visits.pop(patient.pk, None), waiting.pop(patient.pk, None)
        if visit:
            return line(time, patient, 'now', f'En cours, {_minutes_label(now - visit.started_at)}',
                        reverse('medical_records:consultation_page', args=[visit.pk]))
        return line(time, patient, 'waiting', f'Attend, {entry.wait_label}') if entry else None

    lines = []
    for item in appointments:
        found = None if item.status == 'completed' else present(item.start_time, item.patient)
        if found is None:
            state, detail = {
                'completed': ('done', ''), 'arrived': ('waiting', 'Arrivé'), 'in_consultation': ('now', 'En cours'),
            }.get(item.status, ('next', 'Pas encore arrivé' if item.start_time < now.time() else ''))
            found = line(item.start_time, item.patient, state, detail)
        lines.append(found)
    # Venus sans rendez-vous
    for record, moment in [(visit, visit.started_at) for visit in visits.values()] + [
            (entry, entry.added_at) for entry in waiting.values()]:
        lines.append(present(timezone.localtime(moment).time(), record.patient))
    if can_prescribe(user):
        lines += _free_time(user, appointments, now)
    lines = sorted((item for item in lines if item), key=lambda item: item['time'])
    done = [item for item in lines if item['state'] == 'done']
    lines = [item for item in lines if item['state'] != 'done' or item in done[-DAY_DONE:]]
    return {'lines': lines[:DAY_LINES], 'more': len(lines) > DAY_LINES}


def _free_time(doctor, appointments, now):
    """Trous entre deux rendez-vous à venir, assez longs pour un patient."""
    today, busy = now.date(), [item for item in appointments if item.status in Appointment.ACTIVE]
    if len(busy) < 2:
        return []
    hours = Hours(doctor)
    ranges, shortest = hours.on(today), hours.clinic.appointment_duration
    lines, end = [], None
    for item in busy:
        if end and item.start_time > max(end, now.time()):
            for opening, closing in ranges:
                start, stop = max(end, now.time(), opening), min(item.start_time, closing)
                length = datetime.combine(today, stop) - datetime.combine(today, start)
                if length >= max(shortest, timedelta(minutes=1)):
                    lines.append({
                        'time': start, 'state': 'free', 'detail': f'Libre {_minutes_label(length)}', 'patient': None,
                        'url': f"{reverse('appointments:appointment_add')}?date={today:%Y-%m-%d}&start={start:%H:%M}"})
        end = max(end, item.end_time) if end else item.end_time
    return lines
