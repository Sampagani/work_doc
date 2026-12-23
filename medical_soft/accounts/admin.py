from django.contrib import admin
from .models import UserProfile, Doctor, Secretary

admin.site.register(UserProfile)
admin.site.register(Doctor)
admin.site.register(Secretary)
