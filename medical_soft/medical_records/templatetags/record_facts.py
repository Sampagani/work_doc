"""Antécédents et coordonnées : ce qui est rempli, puis la liste de ce qui ne l'est pas."""
from django import template
from django.utils.formats import localize

register = template.Library()


def _split(facts):
    return {'filled': [(label, value) for label, value in facts if value not in (None, '')],
            'missing': [label for label, value in facts if value in (None, '')]}


@register.simple_tag(takes_context=True)
def history_facts(context, history):
    facts = [
        ('Maladies graves', history.serious_conditions), ('Maladies passées', history.past_illnesses),
        ('Chirurgies', history.surgeries), ('Allergies', history.allergies), ('Vaccinations', history.vaccinations),
        ('Antécédents familiaux', history.family_history), ('Alcool', history.alcohol),
        ('Activité physique', history.physical_activity), ('Alimentation', history.diet),
    ]
    if history.patient.gender != 'male' and context['clinic'].show_obstetrics:
        facts += [('Grossesses', history.pregnancies), ('Accouchements', history.deliveries),
                  ('Fausses couches', history.miscarriages), ('Contraception', history.contraception),
                  ('Autres antécédents obstétricaux', history.obstetric_notes)]
    return _split(facts)


@register.simple_tag
def profile_facts(patient):
    contact = ' '.join(part for part in (patient.emergency_contact_name, patient.emergency_contact_phone) if part)
    smoking = patient.get_smoking_display() if patient.smoking else ''
    if patient.pack_years is not None:
        smoking = f'{smoking}, {localize(patient.pack_years)} paquets-années'.removeprefix(', ')
    return _split([
        ('Téléphone', patient.phone_number), ('Adresse', patient.address), ("Contact d'urgence", contact),
        ('Médecin traitant', patient.treating_doctor), ('Profession', patient.occupation),
        ('Taille', f'{patient.height} cm' if patient.height else ''),
        ('Groupe sanguin', f'{patient.blood_group} (déclaré)' if patient.blood_group else ''), ('Tabac', smoking),
    ])
