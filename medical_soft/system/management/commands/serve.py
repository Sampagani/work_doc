import logging
import threading
from logging.handlers import RotatingFileHandler

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from system.jobs import start_in_background


class Command(BaseCommand):
    help = "Démarre l'application avec le vrai serveur (Waitress) et les travaux automatiques."

    def add_arguments(self, parser):
        parser.add_argument('--host', default='127.0.0.1', help="0.0.0.0 pour ouvrir aux autres postes sans HTTPS")
        parser.add_argument('--port', type=int, default=8000)
        parser.add_argument('--threads', type=int, default=8)

    def handle(self, *args, host, port, threads, **options):
        try:
            from waitress import serve
        except ImportError:
            raise CommandError("Module manquant. Lancez : python -m pip install -r ../requirements.txt")
        if settings.DEBUG:
            raise CommandError("Mettez DJANGO_DEBUG=False dans .env : en mode développement, une erreur affiche "
                               "des données de l'application.")
        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            raise CommandError("La base doit être mise à jour. Faites une copie de la base, puis lancez : "
                               "python -m django migrate --settings=config.settings --pythonpath=.")
        connection.close()
        self._log_to_file()
        call_command('collectstatic', interactive=False, verbosity=0)

        from config.wsgi import application
        stop = threading.Event()
        start_in_background(stop)
        self.stdout.write(self.style.SUCCESS(f"Application ouverte sur http://{host}:{port} (Ctrl+C pour arrêter)"))
        try:
            # Seul un serveur HTTPS placé sur ce même poste peut dire quelle est la vraie adresse du visiteur.
            serve(application, host=host, port=port, threads=threads, ident=None,
                  trusted_proxy='127.0.0.1', trusted_proxy_headers={'x-forwarded-for', 'x-forwarded-proto'},
                  clear_untrusted_proxy_headers=True)
        finally:
            stop.set()

    def _log_to_file(self):
        folder = settings.BASE_DIR / 'logs'
        folder.mkdir(exist_ok=True)
        handler = RotatingFileHandler(folder / 'serveur.log', maxBytes=2_000_000, backupCount=5, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
        handler.setLevel(logging.WARNING)
        logging.getLogger().addHandler(handler)
