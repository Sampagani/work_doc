from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Prescription, PrescriptionItem

class PrescriptionItemInline(admin.TabularInline):
    model = PrescriptionItem
    extra = 1

@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    inlines = [PrescriptionItemInline]
    list_display = ('prescription_id', 'patient', 'doctor', 'created_at', 'valid_until')
    list_filter = ('doctor', 'patient', 'created_at')
    readonly_fields = ('cancelled_at', 'cancelled_by', 'cancel_reason', 'allergy_confirmation', 'safety_confirmation')
    search_fields = ('prescription_id', 'patient__first_name', 'patient__last_name')

    def has_delete_permission(self, request, obj=None):
        return False  # Une ordonnance s'annule avec un motif, dans l'application.

@admin.register(PrescriptionItem)
class PrescriptionItemAdmin(admin.ModelAdmin):
    list_display = ('medicine', 'prescription', 'dosage', 'form', 'frequency', 'quantity')
    list_filter = ('medicine', 'frequency', 'quantity')
    search_fields = ('medicine__Nom', 'medicine__Dci')