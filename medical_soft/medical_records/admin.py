# medical_records/admin.py
from django.contrib import admin
from .models import Patient, WaitingList, MedicalHistory, Consultation, MedicalAct, ConsultationAct, MedicalTest, TestOrder, Medicine, ECG, ConsultationFile

admin.site.register(Patient)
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

