from django.contrib import admin

from .models import IssuedDocument


@admin.register(IssuedDocument)
class IssuedDocumentAdmin(admin.ModelAdmin):
    """Consultation seule : effacer une impression ferait passer un duplicata pour un original."""
    list_display = ['created_at', 'kind', 'code', 'patient']
    list_filter = ['kind']
    search_fields = ['code', 'patient__last_name']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
