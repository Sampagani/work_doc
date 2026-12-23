# dashboard/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.views import generic
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from .forms import MedicineForm, MedicalTestForm, MedicalActForm  # Import MedicalActForm
from medical_records.models import Medicine, MedicalAct  # Import MedicalAct
from analyses.models import MedicalTest
from django.contrib import messages
from django.db.models import ProtectedError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect


class ProtectedDeleteMixin:
    """Explique pourquoi un élément déjà utilisé ne peut pas être supprimé."""
    deleted_message = ''

    def form_valid(self, form):
        name = getattr(self.object, 'name_fr', None) or str(self.object)
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f"« {name} » est déjà utilisé dans des dossiers ou des factures : suppression impossible."
            )
            return redirect(self.success_url)
        messages.success(self.request, self.deleted_message)
        return response


class MedicineListView(LoginRequiredMixin, generic.ListView):
    model = Medicine
    template_name = 'dashboard/medicine_list.html'
    context_object_name = 'medicines'
    ordering = ['Nom']
    paginate_by = 10


class MedicineCreateView(LoginRequiredMixin, generic.CreateView):
    model = Medicine
    form_class = MedicineForm
    template_name = 'dashboard/medicine_form.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    def form_valid(self, form):
        messages.success(self.request, 'Medicine created successfully!')
        return super().form_valid(form)


class MedicineUpdateView(LoginRequiredMixin, generic.UpdateView):
    model = Medicine
    form_class = MedicineForm
    template_name = 'dashboard/medicine_form.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    def form_valid(self, form):
        messages.success(self.request, 'Medicine updated successfully!')
        return super().form_valid(form)


class MedicineDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    model = Medicine
    template_name = 'dashboard/medicine_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    deleted_message = 'Medicine deleted successfully!'


# --- NEW MedicalTest Views ---

class MedicalTestListView(LoginRequiredMixin, generic.ListView):
    """Displays a list of Medical Tests."""
    model = MedicalTest
    template_name = 'dashboard/medicaltest_list.html'  # New template needed
    context_object_name = 'medicaltests'
    ordering = ['name_fr']  # Order by French name
    paginate_by = 15  # Adjust pagination as needed

    def get_queryset(self):
        # Ensure ordering includes the 'en_premier' field first (descending so True comes first)
        return MedicalTest.objects.all().order_by('-en_premier', 'name_fr')


class MedicalTestCreateView(LoginRequiredMixin, generic.CreateView):
    """Handles the creation of a new Medical Test."""
    model = MedicalTest
    form_class = MedicalTestForm
    template_name = 'dashboard/medicaltest_form.html'  # New template needed
    # Redirect to the list view after successful creation
    success_url = reverse_lazy('dashboard:medicaltest_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = 'Add New Medical Test'  # Title for the template
        return context

    def form_valid(self, form):
        messages.success(self.request, 'Medical Test created successfully!')
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, 'Please correct the errors below.')
        return super().form_invalid(form)


class MedicalTestDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    model = MedicalTest
    template_name = 'dashboard/medicaltest_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicaltest_list')

    deleted_message = 'Medical Test deleted successfully!'


# --- MedicalAct Views ---
class MedicalActListView(LoginRequiredMixin, generic.ListView):
    model = MedicalAct
    template_name = 'dashboard/medicalact_list.html'
    context_object_name = 'medicalacts'
    ordering = ['name']
    paginate_by = 10

class MedicalActCreateView(LoginRequiredMixin, generic.CreateView):
    model = MedicalAct
    form_class = MedicalActForm
    template_name = 'dashboard/medicalact_form.html'
    success_url = reverse_lazy('dashboard:medicalact_list')

    def form_valid(self, form):
        messages.success(self.request, 'Medical Act created successfully!')
        return super().form_valid(form)

class MedicalActUpdateView(LoginRequiredMixin, generic.UpdateView):
    model = MedicalAct
    form_class = MedicalActForm
    template_name = 'dashboard/medicalact_form.html'
    success_url = reverse_lazy('dashboard:medicalact_list')

    def form_valid(self, form):
        messages.success(self.request, 'Medical Act updated successfully!')
        return super().form_valid(form)

class MedicalActDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    model = MedicalAct
    template_name = 'dashboard/medicalact_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicalact_list')

    deleted_message = 'Medical Act deleted successfully!'