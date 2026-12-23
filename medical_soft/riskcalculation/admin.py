from django.contrib import admin

from .models import RiskAssessment


@admin.register(RiskAssessment)
class RiskAssessmentAdmin(admin.ModelAdmin):
    list_display = ('patient', 'kind', 'result', 'level', 'created_at')
    list_filter = ('kind',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
