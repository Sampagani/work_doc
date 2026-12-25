
import datetime
from pathlib import Path
import os

from django.contrib.messages import constants as messages
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    """Charge les lignes NOM=valeur du fichier .env, sans écraser l'environnement."""
    if not path.exists():
        return
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            name, value = line.split('=', 1)
            os.environ.setdefault(name.strip(), value.strip().strip('"\''))


def _env_bool(name, default):
    return os.environ.get(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def _env_list(name, default=''):
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


_load_env_file(BASE_DIR / '.env')



# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.0/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY est absente : copiez .env.example vers .env et remplissez-la."
    )

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = _env_bool('DJANGO_DEBUG', False)

ALLOWED_HOSTS = _env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')
CSRF_TRUSTED_ORIGINS = _env_list('DJANGO_CSRF_TRUSTED_ORIGINS')

# Cookies envoyés uniquement en HTTPS, sauf en développement.
SESSION_COOKIE_SECURE = _env_bool('DJANGO_SECURE_COOKIES', not DEBUG)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
# À remplir seulement quand HTTPS fonctionne : le navigateur refusera ensuite toute connexion non chiffrée.
SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', 0))

# Application definition

# config/settings.py

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django_bootstrap5',
    'crispy_forms',
    'progressive_web_app', # Changed from 'pwa'
    'rest_framework',
    'simple_history',
    'corsheaders',
    'accounts',
    'appointments',
    'chartjs',
    'medical_records',
    'billing',
    'messaging',
    'prescriptions',
    'analyses',
    'dashboard',
    'orientations',  # Add this line
    'riskcalculation',
    'documents',
    'system',
    'reminders',
    'lab_import',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'accounts.middleware.TwoFactorMiddleware',
    'accounts.middleware.AccessLogMiddleware',
    'accounts.middleware.StaffAccessMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'simple_history.middleware.HistoryRequestMiddleware',
]

ROOT_URLCONF = 'config.urls'

# config/settings.py

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],  # Add this line
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                 'messaging.context_processors.unread_messages_count',
                'accounts.permissions.role_flags',
                'accounts.context_processors.session_timeout',
                'dashboard.context_processors.clinic',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# PostgreSQL dès que DJANGO_DB_NAME est rempli dans .env, sinon SQLite (un seul poste serveur).
if os.environ.get('DJANGO_DB_NAME'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ['DJANGO_DB_NAME'],
            'USER': os.environ.get('DJANGO_DB_USER', ''),
            'PASSWORD': os.environ.get('DJANGO_DB_PASSWORD', ''),
            'HOST': os.environ.get('DJANGO_DB_HOST', 'localhost'),
            'PORT': os.environ.get('DJANGO_DB_PORT', '5432'),
            'CONN_MAX_AGE': 60,
            'CONN_HEALTH_CHECKS': True,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            # Deux postes qui enregistrent ensemble attendent leur tour au lieu d'échouer.
            'OPTIONS': {'timeout': 20, 'transaction_mode': 'IMMEDIATE'},
        }
    }
DATABASE_ROUTERS = ['system.router.TemporaryRouter']

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'fr'
TIME_ZONE = 'Europe/Paris'
USE_L10N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / "static",
]

STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}

# Media settings
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'prescriptions': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}

# Application installable (voir progressive_web_app/views.py)
PWA_APP_NAME = "Medical Soft"
PWA_APP_THEME_COLOR = "#0f2c55"

# Sauvegardes chiffrées. Un autre dossier se choisit dans la page « Sauvegardes ».
BACKUP_FOLDER = BASE_DIR / 'sauvegardes'

# Dossier où le laboratoire, ou son logiciel, dépose les résultats (HL7 ou FHIR). Vide : envoi par la page.
LAB_INBOX = os.environ.get('DJANGO_LAB_INBOX', '')

# Envoi des rappels : « twilio », « http » (autre fournisseur) ou vide (WhatsApp ouvert à la main).
REMINDER_PROVIDER = os.environ.get('REMINDER_PROVIDER', '').strip().lower()
TWILIO = {name: os.environ.get(f'TWILIO_{name}', '') for name in (
    'ACCOUNT_SID', 'API_KEY', 'API_SECRET', 'SMS_FROM', 'WHATSAPP_FROM', 'WHATSAPP_CONTENT_SID')}
SMS_HTTP = {name: os.environ.get(f'SMS_HTTP_{name}', '') for name in ('URL', 'AUTHORIZATION', 'BODY')}

# CORS settings
CORS_ALLOWED_ORIGINS = _env_list('DJANGO_CORS_ALLOWED_ORIGINS')


CRISPY_TEMPLATE_PACK = 'bootstrap5'

# Le nom d'un champ s'écrit au-dessus. À l'intérieur : seulement un exemple utile, écrit dans le formulaire.
BOOTSTRAP5 = {'set_placeholder': False, 'wrapper_class': 'mb-4'}

# config/settings.py

AUTH_USER_MODEL = 'accounts.UserProfile'
AUTHENTICATION_BACKENDS = ['accounts.lockout.LockoutBackend']

# Connexion bloquée LOGIN_LOCK_MINUTES minutes après LOGIN_MAX_FAILURES échecs.
LOGIN_MAX_FAILURES = int(os.environ.get('DJANGO_LOGIN_MAX_FAILURES', 5))
LOGIN_LOCK_MINUTES = int(os.environ.get('DJANGO_LOGIN_LOCK_MINUTES', 15))

# Déconnexion après ce nombre de minutes sans activité.
SESSION_TIMEOUT_MINUTES = int(os.environ.get('DJANGO_SESSION_TIMEOUT_MINUTES', 30))
SESSION_COOKIE_AGE = SESSION_TIMEOUT_MINUTES * 60
SESSION_SAVE_EVERY_REQUEST = True

# Fichiers médicaux envoyés (PDF, JPEG, PNG) : taille maximale de chacun.
MAX_UPLOAD_MB = int(os.environ.get('DJANGO_MAX_UPLOAD_MB', 10))
LOGIN_URL = 'accounts:login'

# config/settings.py

# Custom settings
HOSPITAL_NAME = "My Clinic"
HOSPITAL_ADDRESS = "123 Main Street, City"
HOSPITAL_CONTACT = "+1234567890"


# Valeurs de départ de la page « Réglages du cabinet », qui les remplace dès le premier enregistrement.
# Jours fermés : 0 = lundi ... 4 = vendredi ... 6 = dimanche.
CLINIC_OPENING_TIME = datetime.time(9, 0)
CLINIC_CLOSING_TIME = datetime.time(17, 0)
CLINIC_CLOSED_WEEKDAYS = {4}

# Bootstrap appelle « danger » ce que Django appelle « error ».
MESSAGE_TAGS = {messages.ERROR: 'danger'}
