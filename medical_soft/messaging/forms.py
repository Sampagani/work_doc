# MEDICAL_SOFT/messaging/forms.py
from django import forms
from django.utils import timezone

from medical_records.models import Patient

from .models import Message, Task
from accounts.models import UserProfile # Assuming your custom user model is UserProfile
from accounts.permissions import STAFF_USER_TYPES

class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['content', 'patient']
        widgets = {
            'patient': forms.HiddenInput(),
            'content': forms.Textarea(attrs={
                'class': 'form-control', # form-control-sm will be applied in template via bootstrap_field
                'rows': 1, # MODIFIED: Reduced rows to 1 for a shorter default height
                'placeholder': 'Votre message…' # MODIFIED: More concise placeholder
            })
        }
        labels = {
            'content': '' # Hide the label as placeholder is sufficient
        }

class StartConversationForm(forms.Form):
    recipient_username = forms.CharField(
        label="Chercher un utilisateur",
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Nom, prénom ou nom d'utilisateur…"
        })
    )
    recipient = forms.ModelChoiceField(
        queryset=UserProfile.objects.none(), # Initially empty
        widget=forms.HiddenInput(), # Will be hidden, value set by JS
        required=True,
        label="Destinataire"
    )
    initial_message = forms.CharField(
        label="Message",
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Votre message…'
        }),
        required=True
    )

    patient = forms.ModelChoiceField(queryset=Patient.objects.all(), widget=forms.HiddenInput(), required=False)

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None) # Get the current user
        super().__init__(*args, **kwargs)
        if self.user:
            self.fields['recipient'].queryset = UserProfile.objects.exclude(pk=self.user.pk).filter(user_type__in=STAFF_USER_TYPES, is_active=True)


    def clean_recipient(self):
        recipient = self.cleaned_data.get('recipient')
        if self.user and recipient == self.user:
            raise forms.ValidationError("Vous ne pouvez pas vous écrire à vous-même.")
        if recipient and recipient.user_type not in STAFF_USER_TYPES:
            raise forms.ValidationError("Ce destinataire ne fait pas partie du cabinet.")
        return recipient


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'due_on', 'assigned_to', 'patient']
        widgets = {'due_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}), 'patient': forms.HiddenInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['assigned_to'].queryset = UserProfile.objects.filter(
            user_type__in=STAFF_USER_TYPES, is_active=True).order_by('last_name', 'username')
        self.fields['assigned_to'].label_from_instance = lambda user: user.get_full_name() or user.username

    def clean_due_on(self):
        if self.cleaned_data['due_on'] < timezone.localdate():
            raise forms.ValidationError("Choisissez aujourd'hui ou une date à venir.")
        return self.cleaned_data['due_on']
