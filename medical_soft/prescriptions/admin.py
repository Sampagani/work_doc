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
    search_fields = ('prescription_id', 'patient__first_name', 'patient__last_name')

@admin.register(PrescriptionItem)
class PrescriptionItemAdmin(admin.ModelAdmin):
    list_display = ('medicine', 'prescription', 'dosage', 'form', 'frequency', 'quantity')
    list_filter = ('medicine', 'frequency', 'quantity')
    search_fields = ('medicine__Nom', 'medicine__Dci')