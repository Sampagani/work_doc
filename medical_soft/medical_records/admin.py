# medical_records/admin.py
from django.contrib import admin
from .models import Allergy, Patient, VitalThreshold, WaitingList, MedicalHistory, Consultation, MedicalAct, ConsultationAct, MedicalTest, TestOrder, Medicine, ECG, ConsultationFile



@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    search_fields = ('first_name', 'last_name', 'phone_number')
    list_filter = (('archived_at', admin.EmptyFieldListFilter),)
    readonly_fields = ('archived_at', 'archived_by')

    def has_delete_permission(self, request, obj=None):
        return False  # La suppression se fait dans l'application, sur un dossier archivé.


@admin.register(Allergy)
class AllergyAdmin(admin.ModelAdmin):
    list_display = ('patient', 'substance', 'reaction', 'severity')
    search_fields = ('substance', 'patient__first_name', 'patient__last_name')


@admin.register(VitalThreshold)
class VitalThresholdAdmin(admin.ModelAdmin):
    list_display = ('vital', 'minimum', 'low', 'high', 'maximum')
    readonly_fields = ('vital',)

    def has_add_permission(self, request):
        return False  # Une ligne par constante, créée à l'installation.

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(WaitingList)
admin.site.register(MedicalHistory)
admin.site.register(Consultation)
admin.site.register(MedicalAct)
admin.site.register(ConsultationAct)
admin.site.register(MedicalTest)
admin.site.register(TestOrder)
admin.site.register(Medicine)
admin.site.register(ECG)
admin.site.register(ConsultationFile)

