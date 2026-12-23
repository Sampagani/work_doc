# MEDICAL_SOFT/messaging/context_processors.py
from .models import Message


def count_unread(user):
    return Message.objects.filter(conversation__participants=user, is_read=False).exclude(sender=user).count()


def unread_messages_count(request):
    """Nombre de messages non lus, affiché dans le menu de toutes les pages."""
    return {'global_unread_message_count': count_unread(request.user) if request.user.is_authenticated else 0}
