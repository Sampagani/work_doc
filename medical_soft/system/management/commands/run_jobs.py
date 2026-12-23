from django.core.management.base import BaseCommand

from system.jobs import run_due_jobs


class Command(BaseCommand):
    help = "Fait une fois les travaux automatiques qui sont dus (pour le Planificateur de tâches)."

    def handle(self, *args, **options):
        run_due_jobs()
