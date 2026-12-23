from contextlib import contextmanager
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import TaskLock


@contextmanager
def lock(name, minutes=120):
    """Donne True si le travail est libre, False s'il est déjà en cours. Un verrou oublié expire seul."""
    now = timezone.now()
    until = now + timedelta(minutes=minutes)
    mine = TaskLock.objects.filter(name=name, locked_until__lte=now).update(locked_until=until)
    if not mine:
        try:
            with transaction.atomic():
                TaskLock.objects.create(name=name, locked_until=until)
            mine = 1
        except IntegrityError:
            pass
    try:
        yield bool(mine)
    finally:
        if mine:
            TaskLock.objects.filter(name=name, locked_until=until).delete()
