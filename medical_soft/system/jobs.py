"""Travaux automatiques : sauvegarde, rappels aux patients, dépôt du laboratoire.

Lancés chaque minute par « serve », ou par le Planificateur de tâches de Windows avec « run_jobs ».
"""
import logging
import threading

from django.db import close_old_connections

from .backup import backup_is_due, make_backup

logger = logging.getLogger(__name__)


def _backup():
    if backup_is_due():
        make_backup(automatic=True)


def _reminders():
    from reminders.services import send_due_reminders
    send_due_reminders()


def _lab():
    from lab_import.services import read_inbox
    read_inbox()


JOBS = (_backup, _reminders, _lab)


def run_due_jobs():
    """Une panne de l'un n'empêche pas les autres."""
    for job in JOBS:
        try:
            job()
        except Exception:
            logger.exception("Travail automatique en échec : %s", job.__name__.strip('_'))


def start_in_background(stop):
    def loop():
        while not stop.wait(60):
            close_old_connections()
            run_due_jobs()
            close_old_connections()
    thread = threading.Thread(target=loop, name='travaux-automatiques', daemon=True)
    thread.start()
    return thread
