# MEDICAL_SOFT/messaging/templatetags/messaging_tags.py
from django import template
from messaging.models import Conversation # Ensure Conversation model is imported

register = template.Library()

@register.simple_tag
def get_other_participant_for_conversation(conversation, current_user):
    """
    Custom template tag to get the other participant in a conversation.
    """
    if not isinstance(conversation, Conversation):
        return None
    if not current_user or not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
        return None
    return conversation.get_other_participant(current_user)