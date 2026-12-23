# analyses/admin.py
from django.contrib import admin
from .models import MedicalTest, AnalysesTest

admin.site.register(MedicalTest)
admin.site.register(AnalysesTest)
