from django.core.management.base import BaseCommand, CommandError

from accounts.models import TwoFactor, UserProfile


class Command(BaseCommand):
    help = "Retire la double authentification d'un compte (téléphone et codes de secours perdus)."

    def add_arguments(self, parser):
        parser.add_argument('username')

    def handle(self, *args, username, **options):
        if not UserProfile.objects.filter(username=username).exists():
            raise CommandError(f"Compte inconnu : {username}")
        TwoFactor.objects.filter(user__username=username).delete()
        self.stdout.write(self.style.SUCCESS(f"{username} se connecte de nouveau avec son mot de passe seul."))
