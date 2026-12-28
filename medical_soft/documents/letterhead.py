"""En-tête et pied de page : les mêmes pour les documents, les factures, les reçus et les relevés."""
from dataclasses import dataclass, field

from orientations.certificate_text import fill, words_of

WORDS = {
    'cabinet': 'nom du cabinet',
    'adresse': 'adresse',
    'telephone': 'téléphone',
    'medecin': 'nom du médecin',
    'specialite': 'spécialité',
    'ordre': "n° d'ordre",
    'identifiants': 'identifiants (NIF, NIS…)',
}


@dataclass
class Letterhead:
    left: list = field(default_factory=list)
    right: list = field(default_factory=list)
    footer: list = field(default_factory=list)
    legal_ids: str = ''
    logo: object = None
    logo_centered: bool = False
    header_image: object = None
    footer_image: object = None

    @property
    def has_footer(self):
        return bool(self.footer or self.footer_image)

    @property
    def text(self):
        return '\n'.join([*self.left, *self.right, *self.footer])


def unknown_words(text):
    return [word for word in words_of(text) if word not in WORDS]


def letterhead(clinic, doctor=None, header=True, footer=True, billing=False):
    """Textes et images à imprimer. Une ligne dont un mot n'a pas de valeur n'est pas écrite."""
    profile = getattr(doctor, 'doctor_profile', None) if doctor else None
    values = {
        'cabinet': clinic.name, 'adresse': clinic.address, 'telephone': clinic.phone,
        'medecin': (doctor.get_full_name() or doctor.username) if doctor else '',
        'specialite': profile.speciality if profile else '', 'ordre': profile.order_number if profile else '',
        'identifiants': clinic.legal_ids,
    }

    def lines(text):
        words = set(words_of(text))
        # Sans médecin (consentement, relevé), un texte qui ne parle que de lui n'est pas écrit du tout.
        if not doctor and words & {'medecin', 'specialite', 'ordre'} and not words & {'cabinet', 'adresse', 'telephone'}:
            return []
        filled = fill(text, values)
        return filled.split('\n') if filled else []

    head = Letterhead()
    if header and clinic.header_image:
        head.header_image = clinic.header_image
    elif header:
        head.left, head.right = lines(clinic.header_left), lines(clinic.header_right)
        head.logo, head.logo_centered = clinic.logo or None, clinic.logo_position == 'center'
    if footer and clinic.footer_image:
        head.footer_image = clinic.footer_image
    elif footer:
        head.footer = lines(clinic.footer_text)
    # Les identifiants fiscaux restent sur les factures, sauf si le texte les place déjà.
    placed = words_of('\n'.join([clinic.header_left, clinic.header_right] if not head.header_image else [])
                      + ('' if head.footer_image or not footer else '\n' + clinic.footer_text))
    if billing and 'identifiants' not in placed:
        head.legal_ids = clinic.legal_ids
    return head
