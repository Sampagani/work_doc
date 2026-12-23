# MEDICAL_SOFT/messaging/forms.py
from django import forms
from .models import Message
from accounts.models import UserProfile # Assuming your custom user model is UserProfile
from accounts.permissions import STAFF_USER_TYPES

class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['content']
        widgets = {
            'content': forms.Textarea(attrs={
                'class': 'form-control', # form-control-sm will be applied in template via bootstrap_field
                'rows': 1, # MODIFIED: Reduced rows to 1 for a shorter default height
                'placeholder': 'Your message...' # MODIFIED: More concise placeholder
            })
        }
        labels = {
            'content': '' # Hide the label as placeholder is sufficient
        }

class StartConversationForm(forms.Form):
    recipient_username = forms.CharField(
        label="Search User",
        max_length=150,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter username, first or last name to search...'
        })
    )
    recipient = forms.ModelChoiceField(
        queryset=UserProfile.objects.none(), # Initially empty
        widget=forms.HiddenInput(), # Will be hidden, value set by JS
        required=True,
        label="Recipient"
    )
    initial_message = forms.CharField(
        label="Initial Message",
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Start the conversation...'
        }),
        required=True
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None) # Get the current user
        super().__init__(*args, **kwargs)
        if self.user:
            self.fields['recipient'].queryset = UserProfile.objects.exclude(pk=self.user.pk).filter(user_type__in=STAFF_USER_TYPES, is_active=True)


    def clean_recipient(self):
        recipient = self.cleaned_data.get('recipient')
        if self.user and recipient == self.user:
            raise forms.ValidationError("You cannot start a conversation with yourself.")
        if recipient and recipient.user_type not in STAFF_USER_TYPES:
            raise forms.ValidationError("You can only message doctors or secretaries.")
        return recipient