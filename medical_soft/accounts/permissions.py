"""Droits par rôle : le seul endroit à modifier pour changer qui peut faire quoi."""

DOCTOR, REPLACEMENT, NURSE, SECRETARY, ACCOUNTANT = (
    'doctor', 'replacement', 'nurse', 'secretary', 'accountant')

PRESCRIBERS = {DOCTOR, REPLACEMENT}
CARE_STAFF = PRESCRIBERS | {NURSE, SECRETARY}
STAFF_USER_TYPES = CARE_STAFF | {ACCOUNTANT}
REVENUE_READERS = {DOCTOR, ACCOUNTANT}

# Pages ouvertes aussi au comptable. Tout le reste est réservé à l'équipe soignante et au secrétariat.
SHARED_APPS = {'accounts', 'billing', 'messaging'}

# Pages réservées à certains rôles, y compris pour un administrateur qui n'a pas ce rôle.
VIEW_ROLES = {
    'billing:cash_day': PRESCRIBERS | {SECRETARY, ACCOUNTANT},
    'billing:expense_add': REVENUE_READERS | {SECRETARY},
    'medical_records:patient_export': {DOCTOR},
    'medical_records:start_consultation': PRESCRIBERS,
    'medical_records:consultation_delete': PRESCRIBERS,
    'medical_records:patient_archive': PRESCRIBERS | {SECRETARY},
    'medical_records:patient_restore': PRESCRIBERS | {SECRETARY},
    'medical_records:allergy_delete': PRESCRIBERS | {NURSE},
    'medical_records:declare_no_allergies': PRESCRIBERS | {NURSE},
    'medical_records:problem_add': PRESCRIBERS,
    'medical_records:problem_edit': PRESCRIBERS,
    'medical_records:problem_delete': PRESCRIBERS,
    'medical_records:vaccination_add': PRESCRIBERS | {NURSE},
    'medical_records:vaccination_edit': PRESCRIBERS | {NURSE},
    'medical_records:vaccination_delete': PRESCRIBERS | {NURSE},
    'medical_records:consultation_draft': PRESCRIBERS | {SECRETARY},
    'medical_records:addendum_add': PRESCRIBERS,
    'medical_records:consultation_template_list': PRESCRIBERS,
    'medical_records:consultation_template_add': PRESCRIBERS,
    'medical_records:consultation_template_edit': PRESCRIBERS,
    'medical_records:consultation_template_delete': PRESCRIBERS,
    'prescriptions:create_prescription': PRESCRIBERS,
    'prescriptions:prescription_renew': PRESCRIBERS,
    'prescriptions:template_list': PRESCRIBERS,
    'prescriptions:template_save': PRESCRIBERS,
    'prescriptions:template_delete': PRESCRIBERS,
    'prescriptions:template_favorite': PRESCRIBERS,
    'prescriptions:special_prescription_form': PRESCRIBERS,
    'prescriptions:create_or_update_special_prescription': PRESCRIBERS,
    'prescriptions:special_prescription_form_delete_item': PRESCRIBERS,
    'prescriptions:delete_prescription_item': PRESCRIBERS,
    'prescriptions:prescription_cancel': PRESCRIBERS,
    'analyses:analyses_test_delete': PRESCRIBERS,
    'analyses:analyses_test_read': PRESCRIBERS,
    'analyses:document_delete': PRESCRIBERS,
    'riskcalculation:assessment_delete': PRESCRIBERS,
    'dashboard:install_common_tests': PRESCRIBERS,
    'orientations:medical_certificate_create': PRESCRIBERS,
    'orientations:medical_certificate_update': PRESCRIBERS,
    'orientations:medical_certificate_cancel': PRESCRIBERS,
    'orientations:certificate_template_list': PRESCRIBERS,
    'orientations:certificate_template_add': {DOCTOR},
    'orientations:certificate_template_edit': {DOCTOR},
}

# Pages ouvertes à ceux qui voient les revenus (voir can_see_revenue).
REVENUE_VIEWS = {'billing:revenue_report', 'billing:invoice_export', 'billing:expense_list', 'billing:expense_cancel'}

# Pages réservées à l'administrateur.
ADMIN_VIEWS = {
    'appointments:setup', 'dashboard:clinic_settings', 'dashboard:letterhead', 'dashboard:medicine_import', 'dashboard:safety_rules',
    'system:backups', 'system:backup_now', 'system:key_create', 'system:key_show', 'system:key_confirm',
    'system:backup_test', 'system:backup_download', 'reminders:settings', 'lab_import:codes', 'lab_import:code_delete',
}

# Actions de la page de consultation interdites à l'infirmier.
NURSE_FORBIDDEN_ACTIONS = {'save_examination', 'remove_act', 'end_consultation'}


def is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def is_clinic_staff(user):
    return user.is_authenticated and (user.user_type in STAFF_USER_TYPES or is_admin(user))


def is_care_staff(user):
    """Peut ouvrir les dossiers des patients."""
    return user.is_authenticated and user.user_type in CARE_STAFF


def can_prescribe(user):
    return user.is_authenticated and user.user_type in PRESCRIBERS


def has_free_discount(user):
    """Peut accorder n'importe quelle remise. Les autres suivent la limite des réglages du cabinet."""
    return can_prescribe(user) or is_admin(user)


def can_see_revenue(user):
    return user.is_authenticated and (user.user_type in REVENUE_READERS or user.is_superuser)


def can_open(user, view_name, app_name):
    """Le rôle de cet utilisateur lui permet-il d'ouvrir cette page ?"""
    if not is_clinic_staff(user):
        return False
    if view_name in REVENUE_VIEWS:
        return can_see_revenue(user)
    if view_name in ADMIN_VIEWS:
        return is_admin(user)
    if view_name in VIEW_ROLES:
        return user.user_type in VIEW_ROLES[view_name]
    if app_name in SHARED_APPS or view_name == 'media':  # la vue media filtre elle-même les fichiers
        return True
    return is_care_staff(user) or is_admin(user)


def role_flags(request):
    """Processeur de contexte : droits utilisés par les menus et les boutons."""
    user = getattr(request, 'user', None)
    if user is None:
        return {}
    return {
        'can_prescribe': can_prescribe(user),
        'can_see_revenue': can_see_revenue(user),
        'can_hold_cash': user.is_authenticated and user.user_type in VIEW_ROLES['billing:cash_day'],
        'can_add_expense': user.is_authenticated and user.user_type in VIEW_ROLES['billing:expense_add'],
        'can_export_patients': user.is_authenticated and user.user_type in VIEW_ROLES['medical_records:patient_export'],
        'is_care_staff': is_care_staff(user),
        'is_clinic_admin': is_admin(user),
        'can_archive_patient': (
            user.is_authenticated and user.user_type in VIEW_ROLES['medical_records:patient_archive']),
        'can_vaccinate': (
            user.is_authenticated and user.user_type in VIEW_ROLES['medical_records:vaccination_add']),
        'can_edit_certificate_models': (
            user.is_authenticated and user.user_type in VIEW_ROLES['orientations:certificate_template_edit']),
        'is_nurse': user.is_authenticated and user.user_type == NURSE,
    }
