from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AccessLog, Doctor, Secretary, UserProfile
from .permissions import is_admin


@admin.register(UserProfile)
class UserProfileAdmin(UserAdmin):
    """Compte : rôle, état, mot de passe. Un compte qui a signé des documents ne peut pas être supprimé."""
    list_display = ('username', 'last_name', 'first_name', 'user_type', 'is_active', 'is_staff', 'last_login')
    list_filter = ('user_type', 'is_active', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (
        ('Cabinet', {'fields': ('user_type', 'phone_number', 'address', 'profile_image')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (('Cabinet', {'fields': ('user_type',)}),)


admin.site.register(Doctor)
admin.site.register(Secretary)


@admin.register(AccessLog)
class AccessLogAdmin(admin.ModelAdmin):
    """Journal en lecture seule, ouvert à tous les administrateurs."""
    list_display = ('at', 'username', 'action', 'patient_name', 'patient_id', 'page', 'detail', 'ip_address')
    list_filter = ('action', 'at', 'username')
    search_fields = ('patient_name', '=patient_id', 'username')
    date_hierarchy = 'at'
    list_per_page = 50

    def has_module_permission(self, request):
        return is_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return is_admin(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
