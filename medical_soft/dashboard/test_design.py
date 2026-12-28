import re
from types import SimpleNamespace

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase

from accounts.templatetags.people import initials

# Pages d'erreur : elles doivent s'afficher même si les fichiers de style manquent.
STANDALONE = {'403.html', '404.html', '500.html'}


def templates():
    for path in settings.BASE_DIR.glob('**/templates/**/*.html'):
        if path.name not in STANDALONE and 'staticfiles' not in path.parts and 'site-packages' not in path.parts:
            yield path, path.read_text(encoding='utf-8')


class StyleOrganisationTests(SimpleTestCase):
    """Le style reste dans static/css : une page n'écrit ni bloc de style ni couleur."""

    def test_no_style_block_in_templates(self):
        # Seule la taille du papier dépend du document imprimé.
        found = [str(path) for path, text in templates()
                 for block in re.findall(r'<style.*?</style>', text, re.S) if not block.startswith('<style>@page ')]
        self.assertEqual(found, [])

    def test_no_fixed_style_in_tags(self):
        # Permis : une position calculée ({{ … }}) et un élément caché au départ.
        found = [(str(path), value) for path, text in templates()
                 for value in re.findall(r'\bstyle="([^"]*)"', text)
                 if '{{' not in value and not re.fullmatch(r'display: ?none;?', value)]
        self.assertEqual(found, [])

    def test_colors_are_only_in_tokens(self):
        for name in ('layout', 'components', 'pages'):
            text = (settings.BASE_DIR / 'tailwind' / f'{name}.css').read_text(encoding='utf-8')
            self.assertEqual(set(re.findall(r'#[0-9a-fA-F]{3,8}\b(?=[^{}]*;)', text)) - {'#000'}, set(), name)

    def test_tokens_used_exist(self):
        folder = settings.BASE_DIR / 'tailwind'
        tokens = settings.BASE_DIR / 'static' / 'css' / 'tokens.css'
        known = set(re.findall(r'(--[\w-]+):', tokens.read_text(encoding='utf-8')))
        known |= {'--columns', '--body', '--rows', '--row'}  # donnés par l'agenda et l'accueil
        for name in ('layout', 'components', 'pages'):
            used = set(re.findall(r'var\((--[\w-]+)', (folder / f'{name}.css').read_text(encoding='utf-8')))
            self.assertEqual(used - known, set(), name)

    def test_static_files_named_in_templates_exist(self):
        for path, text in templates():
            for name in re.findall(r"\{% static '([^']+)' %\}", text):
                self.assertIsNotNone(finders.find(name), f'{path} : {name}')

    def test_pages_follow_the_common_layout(self):
        # Une page de l'application : le bloc « view », sans les anciens cadres, étiquettes et en-têtes de couleur.
        old = {'card', 'card-body', 'card-header', 'badge', 'page-heading', 'table-head', 'stat-pill', 'container',
               'bg-primary', 'bg-success', 'bg-info', 'bg-dark', 'bg-secondary', 'btn-success', 'btn-info',
               'btn-warning', 'btn-dark', 'btn-secondary', 'btn-close-white'}
        for path, text in templates():
            if "{% extends 'base.html' %}" not in text:
                continue
            classes = {name for value in re.findall(r'class="([^"]*)"', text) for name in value.split()}
            self.assertEqual(classes & old, set(), path)


class TailwindTests(SimpleTestCase):
    """app.css est fabriqué à partir du dossier tailwind : il ne doit pas être en retard sur les pages."""

    # Noms sans style : icônes, repères des scripts, et morceaux de noms (« pill-{% if … %} »).
    PLAIN = re.compile(
        r'fas|far|fa|r|s|fa-.*|.*-|danger|warning|agenda-column|amount|medicine-(name|display)|panel-button|phrases-button|'
        r'picked-code|remove-item|select-user-from-list|test-(choice|group)|change-badge|tab-pane|form-check-label|confirmed-(safety|allergy)|with-header')

    def test_built_file_has_every_class(self):
        # Un échec ici : relancer la commande de tailwind/LISEZMOI.md, ou corriger un nom mal écrit.
        folder = settings.BASE_DIR / 'static' / 'css'
        built = ''.join((folder / name).read_text(encoding='utf-8') for name in ('app.css', 'document.css', 'invoice.css', 'letterhead.css'))
        known = set(re.findall(r'\.((?:\\.|[\w-])+)', built))
        known = {name.replace('\\', '') for name in known}
        missing = set()
        for path, text in templates():
            for value in re.findall(r'class="((?:[^"{]|\{\{.*?\}\}|\{%.*?%\})*)"', text):
                for word in re.sub(r'\{\{.*?\}\}|\{%.*?%\}', ' ', value).split():
                    if word not in known and not self.PLAIN.fullmatch(word):
                        missing.add((path.name, word))
        self.assertEqual(sorted(missing), [], "Classes sans style")

    def test_bootstrap_is_gone(self):
        for path, text in templates():
            self.assertNotRegex(text, r"static 'bootstrap|data-bs-", path)


class SameBehaviourTests(SimpleTestCase):
    """Une même action se présente de la même façon partout."""

    def test_one_window_for_questions(self):
        # Ni fenêtre grise du navigateur, ni fenêtre de Bootstrap : data-confirm, ou <dialog class="window">.
        scripts = [(path, path.read_text(encoding='utf-8')) for path in (settings.BASE_DIR / 'static' / 'js').glob('*.js')
                   if not path.name.endswith('.min.js')]
        for path, text in [*templates(), *scripts]:
            self.assertNotRegex(text, r'(?<![\w.])(confirm|alert|prompt)\(|bootstrap\.Modal|data-bs-toggle="modal"|class="modal', path)

    def test_only_files_and_whatsapp_open_a_new_tab(self):
        for path, text in templates():
            for tag in re.findall(r'<(?:a|form)\b[^>]*target="_blank"[^>]*>', text):
                self.assertRegex(tag, r'\.url \}\}|reminders:whatsapp', f'{path} : {tag}')

    def test_fields_have_a_visible_name(self):
        # Le texte gris dans un champ disparaît dès qu'on écrit : il donne un exemple, jamais le nom du champ.
        for path, text in templates():
            if path.name == 'global_search.html':
                continue
            named = set(re.findall(r'<label[^>]*for="([^"]+)"', text))
            for tag in re.findall(r'<input\b[^>]*placeholder="[^"]+"[^>]*>', text):
                field = re.search(r'\bid="([^"]+)"', tag)
                self.assertTrue('aria-label' in tag and 'Ajouter' in tag or field and field[1] in named, f'{path} : {tag}')

    def test_two_page_widths(self):
        # Une liste prend toute la place, un formulaire a toujours la même largeur.
        for path, text in templates():
            for value in re.findall(r'class="(view(?: [^"]*)?)"', text):
                self.assertLessEqual(set(value.split()), {'view', 'width-form', 'patient-page'}, path)


class AvatarTests(SimpleTestCase):
    """Sans photo, on montre des initiales, jamais le visage d'un inconnu."""

    def test_initials(self):
        for first, last, expected in (('Nadia', 'Benali', 'NB'), ('élise', '', 'É'), ('', '', '?')):
            self.assertEqual(initials(SimpleNamespace(first_name=first, last_name=last)), expected)
        self.assertEqual(initials(SimpleNamespace(first_name='', last_name='', username='demo')), 'D')

    def test_photo_or_initials(self):
        person = SimpleNamespace(first_name='Nadia', last_name='Benali', profile_image=None)
        html = render_to_string('includes/avatar.html', {'person': person})
        self.assertIn('NB', html)
        self.assertNotIn('<img', html)
        person.profile_image = SimpleNamespace(url='/media/patient_images/a.jpg')
        html = render_to_string('includes/avatar.html', {'person': person})
        self.assertIn('/media/patient_images/a.jpg', html)
