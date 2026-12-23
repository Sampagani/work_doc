# prescriptions/serializers.py
# You might not have this file, but if you do and you need to serialize
# Prescription or PrescriptionItem, here's how you could do it:

from rest_framework import serializers
from .models import Prescription, PrescriptionItem

class PrescriptionItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrescriptionItem
        fields = ['id', 'medicine', 'dosage', 'form', 'frequency', 'quantity', 'instructions']

class PrescriptionSerializer(serializers.ModelSerializer):
    items = PrescriptionItemSerializer(many=True, read_only=True)  # Serialize related items

    class Meta:
        model = Prescription
        fields = ['id', 'doctor', 'patient', 'consultation', 'prescription_id', 'created_at', 'valid_until', 'type', 'items']