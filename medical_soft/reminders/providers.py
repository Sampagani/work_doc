"""Envoi par Twilio, ou par un autre fournisseur qui accepte du JSON en HTTPS."""
import base64
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

TIMEOUT = 15


class Refused(Exception):
    """Le fournisseur a refusé : le message n'est pas parti."""


class NoAnswer(Exception):
    """Pas de réponse : le message est peut-être parti."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # une redirection enverrait la clé et le numéro du patient ailleurs


def configured(channel):
    if settings.REMINDER_PROVIDER == 'twilio':
        sender = settings.TWILIO['SMS_FROM'] if channel == 'sms' else (
            settings.TWILIO['WHATSAPP_FROM'] and settings.TWILIO['WHATSAPP_CONTENT_SID'])
        return bool(settings.TWILIO['ACCOUNT_SID'] and settings.TWILIO['API_KEY']
                    and settings.TWILIO['API_SECRET'] and sender)
    if settings.REMINDER_PROVIDER == 'http':
        return channel == 'sms' and settings.SMS_HTTP['URL'].startswith('https://') and bool(settings.SMS_HTTP['BODY'])
    return False


def _post(url, data, headers):
    request = urllib.request.Request(url, data=data, headers=headers, method='POST')
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as response:
            return response.read(100_000)
    except urllib.error.HTTPError as error:
        if error.code >= 500:
            raise NoAnswer(f"Le fournisseur a répondu {error.code}.") from None
        raise Refused(f"Refusé par le fournisseur (code {error.code}){_detail(error)}.") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise NoAnswer("Le fournisseur n'a pas répondu à temps.") from None
        raise Refused("Connexion au fournisseur impossible.") from None
    except (OSError, http.client.HTTPException):
        raise NoAnswer("La connexion a été coupée.") from None


def _detail(error):
    try:
        data = json.loads(error.read(10_000))
        return f" : {str(data['message'])[:150]}"
    except (ValueError, KeyError, TypeError, OSError):
        return ''


def _fill(value, phone, text):
    """Remplace {to} et {text} dans les valeurs du JSON déjà lu : le texte ne peut pas en changer la forme."""
    if isinstance(value, dict):
        return {key: _fill(item, phone, text) for key, item in value.items()}
    if isinstance(value, list):
        return [_fill(item, phone, text) for item in value]
    if isinstance(value, str):
        return text if value == '{text}' else value.replace('{to}', phone).replace('{digits}', phone.lstrip('+'))
    return value


def send(channel, phone, text, variables):
    """Envoie le message et renvoie le numéro donné par le fournisseur, ou ''."""
    if settings.REMINDER_PROVIDER == 'twilio':
        config = settings.TWILIO
        if channel == 'whatsapp':  # WhatsApp impose un modèle approuvé quand le cabinet écrit en premier
            data = {'To': f'whatsapp:{phone}', 'From': f"whatsapp:{config['WHATSAPP_FROM'].removeprefix('whatsapp:')}",
                    'ContentSid': config['WHATSAPP_CONTENT_SID'], 'ContentVariables': json.dumps(variables)}
        else:
            data = {'To': phone, 'From': config['SMS_FROM'], 'Body': text}
        token = base64.b64encode(f"{config['API_KEY']}:{config['API_SECRET']}".encode()).decode()
        account = urllib.parse.quote(config['ACCOUNT_SID'], safe='')
        answer = _post(f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages.json",
                       urllib.parse.urlencode(data).encode(),
                       {'Authorization': f'Basic {token}', 'Content-Type': 'application/x-www-form-urlencoded'})
    else:
        try:
            body = _fill(json.loads(settings.SMS_HTTP['BODY']), phone, text)
        except ValueError:
            raise Refused("SMS_HTTP_BODY n'est pas un JSON correct dans .env.") from None
        headers = {'Content-Type': 'application/json'}
        if settings.SMS_HTTP['AUTHORIZATION']:
            headers['Authorization'] = settings.SMS_HTTP['AUTHORIZATION']
        answer = _post(settings.SMS_HTTP['URL'], json.dumps(body).encode(), headers)
    try:
        data = json.loads(answer)
        return str(data.get('sid') or data.get('id') or '')[:100]
    except (ValueError, AttributeError):
        return ''
