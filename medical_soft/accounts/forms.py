# accounts/forms.py
from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import UserProfile, Doctor, Secretary



class UserRegistrationForm(UserCreationForm):
    USER_TYPE_CHOICES = [
        ('doctor', 'Doctor'),
        ('secretary', 'Secretary'),
    ]
    user_type = forms.ChoiceField(choices=USER_TYPE_CHOICES, widget=forms.RadioSelect)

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
        fields = ['speciality']
        widgets = {
            'speciality': forms.TextInput(attrs={'class': 'form-control'}),
        }


