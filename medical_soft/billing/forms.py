from django import forms

from .models import DebtReminder, Expense, Payment

METHODS = [choice for choice in Payment.METHOD_CHOICES if choice[0] != 'unknown']


class ExpenseForm(forms.ModelForm):
    amount = forms.DecimalField(
        label="Montant (DA)", min_value=0.01, max_digits=10, decimal_places=2,
        widget=forms.NumberInput(attrs={'step': '0.01'}))

    class Meta:
        model = Expense
        fields = ['spent_on', 'label', 'category', 'amount', 'method']
        widgets = {'spent_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['method'].choices = [choice for choice in METHODS if choice[0] != 'insurance']


class DebtReminderForm(forms.ModelForm):
    class Meta:
        model = DebtReminder
        fields = ['channel', 'note']
