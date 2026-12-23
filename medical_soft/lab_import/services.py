"""Rattachement d'un compte rendu à la bonne demande.

Seul un message sans aucun doute est rattaché tout seul : notre numéro de demande, le même nom, la même date de
naissance, des analyses toutes connues et des résultats définitifs. Tous les autres attendent une personne.
"""
import hashlib
import logging
import os
import re
import time
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from analyses.models import AnalysesTest, MedicalTest, MedicalTestResult
from analyses.services import normalize_unit, refresh_reception, save_results
from medical_records.allergies import normalize
from medical_records.models import Patient
from medical_records.validators import validate_medical_file
from system.locks import lock

from .messages import CANCELLED, FINAL, UnreadableMessage, read_file
from .models import LabCode, LabMessage

logger = logging.getLogger(__name__)
SETTLE_SECONDS = 10


class NotAttached(Exception):
    """Pourquoi le compte rendu ne peut pas être rattaché ; destiné à l'utilisateur."""


# --- Patient et demande ---

def same_patient(report, patient):
    return bool(
        report.birth_date and report.birth_date == patient.date_of_birth
        and normalize(report.last_name) and normalize(report.last_name) == normalize(patient.last_name)
        and normalize(report.first_name) and normalize(report.first_name) == normalize(patient.first_name)
        and (not report.sex or report.sex == patient.gender))


def numbered_order(report):
    match = re.fullmatch(r'A(\d{1,18})', report.order_number.strip().upper())
    return AnalysesTest.objects.select_related('patient').filter(pk=match[1]).first() if match else None


def find_order(text):
    """Demande tapée à la main : « A123 » ou « 123 »."""
    match = re.fullmatch(r'[Aa]?(\d{1,18})', (text or '').strip())
    return AnalysesTest.objects.select_related('patient').filter(pk=match[1]).first() if match else None


def possible_orders(report):
    """Demandes proposées à la personne qui rattache : notre numéro, puis les patients nés ce jour-là."""
    found = []
    order = numbered_order(report)
    if order:
        found.append(order)
    if report.birth_date:
        patients = [patient for patient in Patient.objects.filter(date_of_birth=report.birth_date)
                    if {normalize(report.last_name), normalize(report.first_name)} & {normalize(patient.last_name), normalize(patient.first_name)}]
        found += AnalysesTest.objects.filter(patient__in=patients).exclude(
            pk=order.pk if order else None).select_related('patient').order_by('-created_at')[:20]
    return found


# --- Analyses ---

def line_key(line):
    return (line.code or f"nom|{normalize(line.label)}")[:200]


def known_tests(report):
    """{clé: analyse} d'après les codes déjà associés pour ce laboratoire."""
    keys = {line_key(line) for line in report.lines}
    return {item.code: item.medical_test for item in LabCode.objects.filter(
        laboratory=report.laboratory[:100], code__in=keys).select_related('medical_test')}


def suggested_test(line, order):
    """Analyse du même nom, d'abord dans la demande. Seulement proposée : une personne confirme."""
    wanted = normalize(line.label)
    tests = [result.medical_test for result in order.test_results.select_related('medical_test')] if order else []
    for candidates in (tests, MedicalTest.objects.all()):
        same = [test for test in candidates if wanted and wanted in (normalize(test.name_fr), normalize(test.name_en))]
        if len(same) == 1:
            return same[0]
    return None


def line_text(line, test):
    """Texte à enregistrer. L'unité reste écrite : une unité différente ne sera donc jamais comparée."""
    if line.unit and test.unit and normalize_unit(line.unit) == normalize_unit(test.unit):
        return f"{line.value} {test.unit}"
    return line.text


# --- Rattachement ---

def attach(message, order, tests, user=None, replace=False):
    """Écrit les résultats dans la demande. tests : {clé du laboratoire: analyse}. Tout ou rien."""
    report = message.report()
    with transaction.atomic():
        message = LabMessage.objects.select_for_update().get(pk=message.pk)
        if message.status != 'pending':
            raise NotAttached("Ce compte rendu a déjà été traité.")
        order = AnalysesTest.objects.select_for_update().get(pk=order.pk)
        texts, flags, comments, seen = {}, {}, [], set()
        for line in report.lines:
            test = tests.get(line_key(line))
            if line.state == CANCELLED:
                comments.append(f"{line.label} : annulé par le laboratoire")
                continue
            if test is None:
                extra = f" ({line.flag_label})" if line.flag else ''
                comments.append(f"{line.label} : {line.text}{extra}, non repris dans les résultats")
                continue
            if line.state != FINAL:
                raise NotAttached(f"« {line.label} » n'est pas un résultat définitif : attendez le suivant.")
            if test.pk in seen:
                raise NotAttached(f"Deux résultats du message vont vers « {test.name_fr} ».")
            seen.add(test.pk)
            result = order.test_results.filter(medical_test=test).first()
            if result is None:
                result = MedicalTestResult.objects.create(analyses_test=order, medical_test=test)
            text = line_text(line, test)
            if (result.test_result or '').strip() not in ('', text) and not replace:
                raise NotAttached(f"« {test.name_fr} » a déjà un autre résultat ({result.test_result}).")
            texts[result.pk], flags[result.pk] = text, line.flag
            if line.flag == 'abnormal':
                comments.append(f"{test.name_fr} : signalé anormal par le laboratoire")
            if line.comment:
                comments.append(f"{test.name_fr} : {line.comment}")
        files = []
        for name, content in report.documents:
            file = ContentFile(content, name=name)
            try:
                validate_medical_file(file)
            except ValidationError as error:
                raise NotAttached(' '.join(error.messages))
            files.append(file)
        if not texts and not files:
            raise NotAttached("Aucun résultat à enregistrer : associez au moins une analyse.")
        warnings = save_results(order, texts, user, files)
        if texts and not order.received_at:
            refresh_reception(order)
        _keep_laboratory_flags(flags)
        message.order, message.status, message.handled_by = order, 'attached', user
        message.handled_at, message.automatic, message.reason = timezone.now(), user is None, ''
        message.comments = '\n'.join(warnings + report.warnings + comments)
        message.save()


def _keep_laboratory_flags(flags):
    """Un résultat que le laboratoire dit critique le reste, même si le catalogue n'a pas de bornes."""
    for result in MedicalTestResult.objects.filter(pk__in=flags):
        flag = flags[result.pk]
        if flag.startswith('critical') and not result.is_critical or flag in ('low', 'high') and result.flag in ('', 'normal'):
            result.flag = flag
            result.save()


def try_automatic(message, report):
    """Rattache seul s'il n'y a aucun doute. Sinon note pourquoi une personne doit regarder."""
    order, tests = numbered_order(report), known_tests(report)
    useful = [line for line in report.lines if line.state != CANCELLED]
    if order is None:
        reason = "Notre numéro de demande n'est pas dans le message."
    elif not same_patient(report, order.patient):
        reason = "Le nom ou la date de naissance ne correspond pas à la demande."
    elif order.patient.archived_at:
        reason = "Le dossier de ce patient est archivé."
    elif order.read_at:
        reason = "Le médecin a déjà lu cette demande."
    elif report.warnings:
        reason = report.warnings[0]
    elif any(line_key(line) not in tests for line in useful):
        missing = [line.label for line in useful if line_key(line) not in tests]
        reason = f"Analyse à associer au catalogue : {', '.join(missing)}"
    elif len(useful) < len(report.lines):
        reason = "Le laboratoire annule un résultat."
    else:
        try:
            attach(message, order, tests)
            return True
        except NotAttached as error:
            reason = str(error)
    message.reason = reason[:255]
    message.save()
    return False


def remember_codes(report, tests):
    labels = {line_key(line): line.label for line in report.lines}
    for key, test in tests.items():
        LabCode.objects.update_or_create(
            laboratory=report.laboratory[:100], code=key, defaults={'label': labels[key][:255], 'medical_test': test})


# --- Réception ---

def receive(content, source=''):
    """Enregistre un fichier du laboratoire. Renvoie (nouveaux messages, nombre déjà reçus)."""
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024 * 2:
        raise UnreadableMessage("Le fichier est trop gros.")
    created, known = [], 0
    for kind, part, position, report in read_file(content):
        digest = hashlib.sha256(part).hexdigest()
        if LabMessage.objects.filter(digest=digest, position=position).exists():
            known += 1
            continue
        born = f", né(e) le {report.birth_date:%d/%m/%Y}" if report.birth_date else ''
        message = LabMessage(
            source=source[:255], laboratory=report.laboratory[:100], kind=kind, position=position, digest=digest,
            patient_label=f"{report.last_name.upper()} {report.first_name}{born}"[:255],
            has_critical=any(line.flag.startswith('critical') for line in report.lines))
        message.file.save(f'{digest[:24]}.{"hl7" if kind == "hl7" else "json"}', ContentFile(part), save=False)
        message.save()
        try_automatic(message, report)
        created.append(message)
    return created, known


def _move(path, folder):
    folder.mkdir(exist_ok=True)
    target = folder / path.name
    if target.exists():
        target = folder / f'{path.stem}_{int(time.time() * 1000)}{path.suffix}'
    os.replace(path, target)


def read_inbox():
    """Travail automatique : lit le dossier où le laboratoire dépose ses fichiers."""
    if not settings.LAB_INBOX:
        return 0
    inbox, count = Path(settings.LAB_INBOX), 0
    if not inbox.is_dir():
        logger.warning("Le dossier du laboratoire est introuvable : %s", inbox)
        return 0
    with lock('lab', minutes=30) as free:
        if not free:
            return 0
        for path in sorted(inbox.iterdir()):
            if (not path.is_file() or path.is_symlink() or path.name.startswith('.')
                    or path.suffix.lower() in ('.part', '.tmp', '.partial')
                    or time.time() - path.stat().st_mtime < SETTLE_SECONDS):
                continue  # encore en cours d'écriture
            try:
                created, _ = receive(path.read_bytes(), path.name)
                count += len(created)
                _move(path, inbox / 'traites')
            except UnreadableMessage:
                logger.warning("Fichier du laboratoire illisible : %s", path.name)
                _move(path, inbox / 'illisibles')
            except OSError as error:
                logger.warning("Fichier du laboratoire non lu : %s (%s)", path.name, error)
    return count


def unreadable_files():
    folder = Path(settings.LAB_INBOX) / 'illisibles' if settings.LAB_INBOX else None
    return sorted(path.name for path in folder.iterdir()) if folder and folder.is_dir() else []


def waiting():
    return LabMessage.objects.filter(status='pending')
