from django.core.management.base import BaseCommand, CommandError

from system.backup import BackupError, make_backup


class Command(BaseCommand):
    help = "Fait une sauvegarde chiffrée tout de suite."

    def handle(self, *args, **options):
        try:
            backup = make_backup()
        except BackupError as error:
            raise CommandError(str(error))
        if backup.status != 'ok':
            raise CommandError(backup.message)
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde vérifiée : {backup.path}"))
        if backup.copy_status == 'failed':
            self.stderr.write(backup.message)
