"""Lecture des résultats envoyés par un laboratoire : HL7 v2 (ORU^R01) et FHIR R4 (JSON).

Ne touche pas à la base : chaque fonction donne ce que le message contient, sans rien deviner.
"""
import base64
import binascii
import json
import re
from dataclasses import dataclass, field
from datetime import date

FINAL, NOT_FINAL, CANCELLED = 'final', 'not_final', 'cancelled'


class UnreadableMessage(Exception):
    """Message destiné à l'utilisateur."""


@dataclass
class Line:
    code: str
    label: str
    value: str
    unit: str = ''
    normal: str = ''
    flag: str = ''  # signalement du laboratoire : '', low, high, critical_low, critical_high
    state: str = FINAL
    comment: str = ''

    @property
    def text(self):
        return f"{self.value} {self.unit}".strip()

    @property
    def flag_label(self):
        return {'low': 'bas', 'high': 'élevé', 'critical_low': 'critique, bas', 'critical_high': 'critique, élevé',
                'abnormal': 'anormal'}.get(self.flag, '')


@dataclass
class Report:
    last_name: str = ''
    first_name: str = ''
    birth_date: date | None = None
    sex: str = ''
    order_number: str = ''  # notre numéro, rappelé par le laboratoire
    laboratory: str = ''
    message_id: str = ''
    lines: list = field(default_factory=list)
    documents: list = field(default_factory=list)  # [(nom, contenu)]
    warnings: list = field(default_factory=list)


FLAGS = {'L': 'low', 'H': 'high', 'LL': 'critical_low', 'HH': 'critical_high', '<': 'critical_low', '>': 'critical_high',
         'LU': 'critical_low', 'HU': 'critical_high', 'A': 'abnormal', 'AA': 'abnormal'}


def _day(text):
    digits = re.sub(r'\D', '', (text or '')[:10])[:8]
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def _flag(codes):
    found = [FLAGS[code] for code in codes if code in FLAGS]
    return next((flag for flag in found if flag.startswith('critical')), found[0] if found else '')


def _pdf(report, name, text):
    try:
        content = base64.b64decode(re.sub(r'\s', '', text or ''), validate=True)
    except (binascii.Error, ValueError):
        content = b''
    if content.startswith(b'%PDF-'):
        report.documents.append((f"{re.sub(r'[^A-Za-z0-9]+', '_', name)[:40].strip('_') or 'compte_rendu'}.pdf", content))
    else:
        report.warnings.append("Un document joint n'est pas un PDF lisible : demandez-le au laboratoire.")


# --- HL7 v2 ---

HL7_FINAL, HL7_CANCELLED = {'F', 'C', 'U'}, {'X', 'D', 'W', 'N'}


def decode(content):
    if b'UNICODE UTF-8' in content[:2000]:
        return content.decode('utf-8', errors='strict')
    for encoding in ('utf-8-sig', 'cp1252'):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnreadableMessage("Les caractères du fichier sont illisibles.")


def split_hl7(text):
    """Un fichier peut contenir plusieurs messages : un par MSH."""
    text = text.replace('\x0b', '').replace('\x1c', '').replace('\r\n', '\r').replace('\n', '\r')
    return [('MSH' + part).strip('\r') for part in re.split(r'(?:^|\r)MSH', text)[1:]]


class _Hl7:
    def __init__(self, text):
        if len(text) < 8 or not text.startswith('MSH'):
            raise UnreadableMessage("Ce fichier n'est pas un message HL7.")
        self.field, self.component, self.repeat, self.escape, self.sub = text[3], *text[4:8]
        self.segments = [line.split(self.field) for line in text.split('\r') if line.strip()]
        self.segments[0].insert(1, self.field)  # MSH-1 est le séparateur lui-même

    def plain(self, text):
        names = {'F': self.field, 'S': self.component, 'T': self.sub, 'R': self.repeat, 'E': self.escape, '.br': '\n'}
        escape = re.escape(self.escape)
        return re.sub(f'{escape}([^{escape}]*){escape}', lambda match: names.get(match[1], ''), text).strip()

    def get(self, segment, number, component=None):
        value = segment[number] if len(segment) > number else ''
        if component is None:
            return self.plain(value)
        parts = value.split(self.repeat)[0].split(self.component)
        return self.plain(parts[component - 1]) if len(parts) >= component else ''

    def raw(self, segment, number):
        return segment[number] if len(segment) > number else ''


def parse_hl7(text):
    message = _Hl7(text)
    head = message.segments[0]
    if message.get(head, 9, 1) != 'ORU':
        raise UnreadableMessage(f"Ce message HL7 n'est pas un résultat ({message.get(head, 9, 1) or 'type absent'}).")
    report = Report(laboratory=message.get(head, 4, 1), message_id=message.get(head, 10))
    patients, orders, status = 0, set(), ''
    for segment in message.segments:
        name = segment[0]
        if name == 'PID':
            patients += 1
            report.last_name, report.first_name = message.get(segment, 5, 1), message.get(segment, 5, 2)
            report.birth_date = _day(message.get(segment, 7, 1))
            report.sex = {'M': 'male', 'F': 'female'}.get(message.get(segment, 8, 1), '')
        elif name in ('ORC', 'OBR'):
            number = message.get(segment, 2, 1)
            if number:
                orders.add(number)
            if name == 'OBR':
                status = message.get(segment, 25)
        elif name == 'OBX':
            _hl7_line(message, segment, report, status)
        elif name == 'NTE' and report.lines:
            line = report.lines[-1]
            line.comment = f"{line.comment}\n{message.get(segment, 3)}".strip()
    if patients != 1:
        raise UnreadableMessage("Le message doit concerner un seul patient.")
    if len(orders) == 1:
        report.order_number = orders.pop()
    elif orders:
        report.warnings.append("Le message répond à plusieurs demandes : rattachez-le vous-même.")
    return report


def _hl7_unit(message, segment):
    """« 10^9/L » s'écrit avec le séparateur de HL7 : le couper donnerait l'unité « 10 »."""
    unit = message.get(segment, 6, 1)
    return message.plain(message.raw(segment, 6)) if unit in ('10', 'x10', 'X10') else unit


def _hl7_line(message, segment, report, default_status=''):
    kind, label = message.get(segment, 2), message.get(segment, 3, 2) or message.get(segment, 3, 1)
    status = message.get(segment, 11) or default_status
    if kind in ('ED', 'RP'):
        if status in HL7_CANCELLED:
            return
        if status not in HL7_FINAL:
            report.warnings.append(f"Document « {label} » provisoire, non enregistré.")
            return
        parts = message.raw(segment, 5).split(message.component)
        if kind == 'ED' and len(parts) >= 5 and parts[3].lower() == 'base64':
            _pdf(report, label, parts[4])
        else:
            report.warnings.append(f"Document « {label} » non inclus dans le message.")
        return
    if kind == 'SN':  # comparateur ^ nombre ^ séparateur ^ nombre
        value = ''.join(message.get(segment, 5, number) for number in range(1, 5))
    elif kind in ('CE', 'CWE'):
        value = message.get(segment, 5, 2) or message.get(segment, 5, 1)
    else:
        value = '\n'.join(message.plain(part) for part in message.raw(segment, 5).split(message.repeat)).strip()
    code, system = message.get(segment, 3, 1), message.get(segment, 3, 3)
    line = Line(
        code=f"{system}|{code}" if code else '', label=label, value='' if value == '""' else value,
        unit=_hl7_unit(message, segment), normal=message.get(segment, 7),
        flag=_flag(message.get(segment, 8).replace(message.repeat, ' ').split()),
        state=FINAL if status in HL7_FINAL else CANCELLED if status in HL7_CANCELLED else NOT_FINAL)
    if line.value or line.state == CANCELLED:
        report.lines.append(line)


# --- FHIR R4 ---

FHIR_FINAL, FHIR_CANCELLED = {'final', 'amended', 'corrected'}, {'cancelled', 'entered-in-error'}


def _decimal_text(number):
    if isinstance(number, str) or abs(number.adjusted()) > 20:
        return str(number)
    return format(number, 'f')


def parse_fhir(text):
    """Une liste de comptes rendus : un par DiagnosticReport."""
    from decimal import Decimal
    try:
        # Decimal garde « 7.10 » tel qu'il est écrit.
        data = json.loads(text, parse_float=Decimal, parse_int=Decimal)
    except (ValueError, RecursionError):
        raise UnreadableMessage("Le fichier JSON est abîmé.") from None
    try:
        return _fhir_reports(data)
    except (KeyError, TypeError, AttributeError, IndexError, ValueError):
        raise UnreadableMessage("Le contenu FHIR n'a pas la forme attendue.") from None


def _fhir_reports(data):
    entries = data.get('entry', []) if data.get('resourceType') == 'Bundle' else [{'resource': data}]
    index, resources = {}, []
    for entry in entries:
        resource = entry.get('resource') or {}
        resources.append(resource)
        index[f"{resource.get('resourceType')}/{resource.get('id')}"] = resource
        if entry.get('fullUrl'):
            index[entry['fullUrl']] = resource
    reports = [item for item in resources if item.get('resourceType') == 'DiagnosticReport']
    if not reports:
        raise UnreadableMessage("Ce fichier FHIR ne contient aucun compte rendu (DiagnosticReport).")
    return [_fhir_report(item, index) for item in reports]


def _find(reference, item, index):
    target = (reference or {}).get('reference', '')
    if target.startswith('#'):
        return next((part for part in item.get('contained', []) if part.get('id') == target[1:]), {})
    return index.get(target) or index.get('/'.join(target.split('/')[-2:])) or {}


def _fhir_report(item, index):
    patient = _find(item.get('subject'), item, index)
    names = patient.get('name') or [{}]
    name = next((entry for entry in names if entry.get('use') == 'official'), names[0])
    report = Report(
        last_name=name.get('family', ''), first_name=' '.join(name.get('given', [])),
        birth_date=_day(patient.get('birthDate')), sex=patient.get('gender', '') if patient.get('gender') in ('male', 'female') else '',
        message_id=str(item.get('id', '')))
    performers = item.get('performer') or [{}]
    report.laboratory = performers[0].get('display') or _find(performers[0], item, index).get('name') or ''
    if not isinstance(report.laboratory, str):
        report.laboratory = ''
    numbers = set()
    for based in item.get('basedOn', []):
        request = _find(based, item, index)
        for identifier in request.get('identifier', []) + ([based['identifier']] if 'identifier' in based else []):
            numbers.add(str(identifier.get('value', '')))
    if len(numbers) == 1:
        report.order_number = numbers.pop()
    elif numbers:
        report.warnings.append("Le compte rendu répond à plusieurs demandes : rattachez-le vous-même.")
    report_state = _fhir_state(item.get('status'))
    for reference in item.get('result', []):
        observation = _find(reference, item, index)
        if not observation:
            report.warnings.append("Un résultat annoncé manque dans le fichier : demandez-le au laboratoire.")
            continue
        _fhir_lines(observation, report, report_state, item, index)
    if report_state != FINAL:
        report.warnings.append("Le laboratoire indique un compte rendu annulé ou provisoire.")
    for form in item.get('presentedForm', []) if report_state == FINAL else ():
        if form.get('contentType') == 'application/pdf' and form.get('data'):
            _pdf(report, form.get('title') or 'compte_rendu', form['data'])
        else:
            report.warnings.append("Un document n'est pas inclus dans le fichier.")
    return report


def _fhir_state(status):
    return FINAL if status in FHIR_FINAL else CANCELLED if status in FHIR_CANCELLED else NOT_FINAL


def _fhir_lines(item, report, report_state, owner, index, depth=0):
    state = _fhir_state(item.get('status'))
    state = report_state if state == FINAL else state
    comment = '\n'.join(note.get('text', '') for note in item.get('note', []))
    flags = [code.get('code') for concept in item.get('interpretation', []) for code in concept.get('coding', [])]
    normal = (item.get('referenceRange') or [{}])[0]
    normal_text = normal.get('text') or ' - '.join(
        _decimal_text(normal[side]['value']) for side in ('low', 'high') if side in normal)
    for part in [item, *item.get('component', [])]:
        value, unit = _fhir_value(part)
        if value:
            code, label = _fhir_code(part.get('code') or {})
            report.lines.append(Line(code, label, value, unit, normal_text if part is item else '',
                                     _flag(flags) if part is item else '', state, comment if part is item else ''))
    if depth < 3:
        for member in item.get('hasMember', []):
            child = _find(member, owner, index)
            if child:
                _fhir_lines(child, report, report_state, owner, index, depth + 1)


def _fhir_code(concept):
    coding = (concept.get('coding') or [{}])[0]
    code = f"{coding.get('system', '')}|{coding['code']}" if coding.get('code') else ''
    return code, concept.get('text') or coding.get('display') or coding.get('code') or ''


def _fhir_value(part):
    if 'valueQuantity' in part:
        quantity = part['valueQuantity']
        return (f"{quantity.get('comparator', '')}{_decimal_text(quantity['value'])}",
                quantity.get('unit') or quantity.get('code') or '')
    if 'valueCodeableConcept' in part:
        return _fhir_code(part['valueCodeableConcept'])[1], ''
    if 'valueString' in part:
        return part['valueString'].strip(), ''
    if 'valueInteger' in part:
        return _decimal_text(part['valueInteger']), ''
    if 'valueBoolean' in part:
        return 'oui' if part['valueBoolean'] else 'non', ''
    return '', ''


def read_file(content):
    """[(format, octets du compte rendu, position, compte rendu), …] pour un fichier du laboratoire."""
    start = content.lstrip(b'\xef\xbb\xbf \r\n\t\x0b')
    if start.startswith(b'{'):
        return [('fhir', content, position, report)
                for position, report in enumerate(parse_fhir(decode(content)))]
    if start.startswith((b'MSH', b'FHS', b'BHS')):
        found = split_hl7(decode(content))
        if found:
            return [('hl7', part.encode('utf-8'), 0, parse_hl7(part)) for part in found]
    raise UnreadableMessage("Format inconnu : seuls HL7 v2 (ORU) et FHIR R4 (JSON) sont lus.")


def read_one(kind, content, position):
    return parse_hl7(content.decode('utf-8')) if kind == 'hl7' else parse_fhir(decode(content))[position]
