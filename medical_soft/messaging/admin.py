# MEDICAL_SOFT/messaging/admin.py
from django.contrib import admin
from .models import Conversation, Message

class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ('sender', 'content', 'timestamp', 'is_read')
    can_delete = False

@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('id', 'get_participant_names', 'created_at', 'updated_at')
    search_fields = ('participants__username',)
    filter_horizontal = ('participants',) # Easier to manage participants
    inlines = [MessageInline]

    def get_participant_names(self, obj):
        return ", ".join([p.username for p in obj.participants.all()])
    get_participant_names.short_description = 'Participants'


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'get_conversation_id', 'content_excerpt', 'timestamp', 'is_read')
    list_filter = ('is_read', 'timestamp', 'sender')
    search_fields = ('sender__username', 'content', 'conversation__id')
    list_editable = ('is_read',)
    readonly_fields = ('conversation', 'sender', 'content', 'timestamp')

    def get_conversation_id(self, obj):
        return obj.conversation.id
    get_conversation_id.short_description = 'Conversation ID'

    def content_excerpt(self, obj):
        return obj.content[:50] + '...' if len(obj.content) > 50 else obj.content
    content_excerpt.short_description = 'Content'