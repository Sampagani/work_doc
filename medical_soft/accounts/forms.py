# accounts/forms.py
from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import UserProfile, Doctor, Secretary
from .permissions import STAFF_USER_TYPES



class UserRegistrationForm(UserCreationForm):
    USER_TYPE_CHOICES = [
        choice for choice in UserProfile.USER_TYPE_CHOICES if choice[0] in STAFF_USER_TYPES
    ]
    user_type = forms.ChoiceField(label='Rôle', choices=USER_TYPE_CHOICES, widget=forms.RadioSelect)

    class Meta(UserCreationForm.Meta):
        model = UserProfile
        fields = UserCreationForm.Meta.fields + ('user_type',)

class UserProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        # Include fields common to all users that should be editable
        fields = ['first_name', 'last_name', 'email', 'phone_number', 'address', 'profile_image']
        widgets = {
            # Add any specific widgets if needed, e.g., for profile_image
            'profile_image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

# --- NEW DoctorProfileUpdateForm ---
class DoctorProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = Doctor
        fields = ['speciality', 'order_number', 'stamp_image', 'signature_image', 'staff_may_sign']

    def __init__(self, *args, own=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not own:  # personne, même un administrateur, ne touche à la signature d'un autre
            for name in ('stamp_image', 'signature_image', 'staff_may_sign'):
                del self.fields[name]
        widgets = {
            'speciality': forms.TextInput(attrs={'class': 'form-control'}),
        }


