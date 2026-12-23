# MEDICAL_SOFT/messaging/models.py
from django.db import models
from django.conf import settings # To reference AUTH_USER_MODEL
from django.urls import reverse
from django.utils import timezone

class Conversation(models.Model):
    """
    Represents a conversation thread between two or more users.
    For simplicity, we'll start with two users.
    """
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='conversations'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) # Updates when a new message is added

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        participant_names = ", ".join([user.username for user in self.participants.all()])
        return f"Conversation between {participant_names}"

    def get_absolute_url(self):
        return reverse('messaging:conversation_detail', kwargs={'pk': self.pk})

    def get_other_participant(self, user):
        """Returns the other participant in a 2-person conversation."""
        return self.participants.exclude(pk=user.pk).first()

    def get_last_message(self):
        return self.messages.order_by('-timestamp').first()

    def get_unread_message_count(self, user):
        """Returns the count of unread messages for a specific user in this conversation."""
        return self.messages.filter(is_read=False).exclude(sender=user).count()


class Message(models.Model):
    """
    Represents an individual message within a conversation.
    """
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_messages'
    )
    content = models.TextField()
    patient = models.ForeignKey(
        'medical_records.Patient', on_delete=models.SET_NULL, blank=True, null=True, related_name='+')
    timestamp = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"Message from {self.sender.username} at {self.timestamp.strftime('%Y-%m-%d %H:%M')}"

    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.save(update_fields=['is_read'])


class Task(models.Model):
    """Chose à faire, par exemple rappeler un patient."""
    title = models.CharField("à faire", max_length=200)
    patient = models.ForeignKey(
        'medical_records.Patient', on_delete=models.CASCADE, blank=True, null=True, related_name='tasks')
    due_on = models.DateField("pour le", default=timezone.localdate)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tasks', verbose_name="responsable")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(blank=True, null=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['due_on', 'pk']

    def __str__(self):
        return self.title

    @property
    def is_late(self):
        return self.done_at is None and self.due_on < timezone.localdate()
