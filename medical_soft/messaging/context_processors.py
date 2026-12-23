# MEDICAL_SOFT/messaging/context_processors.py
from .models import Conversation
from django.db.models import Count, Q

def unread_messages_count(request):
    """
    Provides the total count of unread messages for the logged-in user
    across all their conversations.
    """
    if request.user.is_authenticated:
        # Count messages where:
        # - The current user is a participant in the conversation
        # - The message is_read is False
        # - The message sender is NOT the current user
        count = Message.objects.filter(
            conversation__participants=request.user,
            is_read=False
        ).exclude(
            sender=request.user
        ).count()
        return {'global_unread_message_count': count}
    return {'global_unread_message_count': 0}

# You need to import Message model at the top of this file
from .models import Message # Add this import