# dashboard/views.py
from types import SimpleNamespace

from django.shortcuts import render, redirect, get_object_or_404
from django.views import generic
from django.urls import reverse_lazy
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from .forms import (
    ClinicSettingsForm, InsurerPriceFormSet, LetterheadForm, MedicalActForm, MedicalTestForm, MedicineForm, MedicineImportForm, ReferenceRangeFormSet,
    SafetyImportForm)
from .models import ClinicSettings
from medical_records.models import Insurer, InsurerPrice, MedicalAct, Medicine
from medical_records.medicine_import import import_medicines
from medical_records.tables import TableError
from analyses.common import install_common_tests
from analyses.models import MedicalTest
from documents import letterhead as letterheads
from documents.pdf import unprintable
from prescriptions.safety import base_status, import_rules
from django.contrib import messages
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.utils import timezone
from django.views.decorators.http import require_POST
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
    paginate_by = 20

    def get_queryset(self):
        medicines = super().get_queryset()
        for word in self.request.GET.get('q', '').split():
            medicines = medicines.filter(Q(Nom__icontains=word) | Q(Dci__icontains=word))
        if self.request.GET.get('status') == 'withdrawn':
            medicines = medicines.exclude(withdrawn_at=None)
        return medicines


class MedicineCreateView(LoginRequiredMixin, generic.CreateView):
    model = Medicine
    form_class = MedicineForm
    template_name = 'dashboard/medicine_form.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    def form_valid(self, form):
        messages.success(self.request, 'Médicament ajouté.')
        return super().form_valid(form)


class MedicineUpdateView(LoginRequiredMixin, generic.UpdateView):
    model = Medicine
    form_class = MedicineForm
    template_name = 'dashboard/medicine_form.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    def form_valid(self, form):
        messages.success(self.request, 'Médicament modifié.')
        return super().form_valid(form)


class MedicineDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    """Pour une erreur de saisie seulement. Un médicament qui n'existe plus se marque « retiré du marché »."""
    model = Medicine
    template_name = 'dashboard/medicine_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicine_list')

    deleted_message = 'Médicament supprimé.'


@login_required
@require_POST
def medicine_withdraw(request, pk):
    """Retire du marché, ou remet dans le catalogue."""
    medicine = get_object_or_404(Medicine, pk=pk)
    medicine.withdrawn_at = None if medicine.withdrawn_at else timezone.localdate()
    medicine.save(update_fields=['withdrawn_at'])
    messages.success(request, f"{medicine.Nom} est " + (
        "retiré du marché : il n'est plus proposé dans les ordonnances." if medicine.withdrawn_at
        else "de nouveau proposé dans les ordonnances."))
    return redirect('dashboard:medicine_list')


@login_required
def medicine_import(request):
    """Nomenclature officielle, enregistrée en CSV. Réservé à l'administrateur."""
    form, count, dry_run = MedicineImportForm(request.POST or None, request.FILES or None), None, False
    if request.method == 'POST' and form.is_valid():
        dry_run = form.cleaned_data['dry_run']
        try:
            count = import_medicines(form.cleaned_data['file'].read(), form.cleaned_data['mode'], dry_run)
        except TableError as error:
            form.add_error('file', str(error))
    return render(request, 'dashboard/medicine_import.html', {'form': form, 'count': count, 'dry_run': dry_run})


@login_required
def safety_rules(request):
    """Base des interactions et contre-indications. Réservé à l'administrateur."""
    form = SafetyImportForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        try:
            count = import_rules(form.cleaned_data['file'].read(), form.cleaned_data['source'])
        except TableError as error:
            form.add_error('file', str(error))
        else:
            messages.success(request, f"{count} règles chargées. Elles remplacent les précédentes.")
            return redirect('dashboard:safety_rules')
    return render(request, 'dashboard/safety_rules.html', {'form': form, 'base': base_status()})


# --- NEW MedicalTest Views ---

class MedicalTestListView(LoginRequiredMixin, generic.ListView):
    """Displays a list of Medical Tests."""
    model = MedicalTest
    template_name = 'dashboard/medicaltest_list.html'  # New template needed
    context_object_name = 'medicaltests'
    ordering = ['name_fr']  # Order by French name
    paginate_by = 20

    def get_queryset(self):
        # Ensure ordering includes the 'en_premier' field first (descending so True comes first)
        return MedicalTest.objects.prefetch_related('ranges').order_by('-en_premier', 'name_fr')


class MedicalTestEditMixin(LoginRequiredMixin):
    """Une analyse et ses bornes, enregistrées ensemble."""
    model = MedicalTest
    form_class = MedicalTestForm
    template_name = 'dashboard/medicaltest_form.html'
    success_url = reverse_lazy('dashboard:medicaltest_list')
    form_title = saved_message = ''

    def ranges(self):
        # Une page sans tableau de bornes garde les bornes existantes.
        data = self.request.POST if 'ranges-TOTAL_FORMS' in self.request.POST else None
        return ReferenceRangeFormSet(data, instance=self.object, prefix='ranges')

    def get_context_data(self, **kwargs):
        kwargs.setdefault('ranges', self.ranges())
        return super().get_context_data(form_title=self.form_title, **kwargs)

    def form_valid(self, form):
        ranges = self.ranges()
        if ranges.is_bound and not ranges.is_valid():
            return self.render_to_response(self.get_context_data(form=form, ranges=ranges))
        with transaction.atomic():
            response = super().form_valid(form)
            if ranges.is_bound:
                ranges.instance = self.object
                ranges.save()
        messages.success(self.request, self.saved_message)
        return response


class MedicalTestCreateView(MedicalTestEditMixin, generic.CreateView):
    form_title, saved_message = 'Nouvelle analyse', 'Analyse ajoutée.'


class MedicalTestUpdateView(MedicalTestEditMixin, generic.UpdateView):
    form_title, saved_message = 'Modifier une analyse', 'Analyse modifiée.'


@login_required
@require_POST
def install_common_tests_view(request):
    """Analyses, bilans et imagerie courants. Réservé aux médecins (voir accounts/permissions.py)."""
    added, completed, skipped = install_common_tests()
    messages.success(request, f"{len(added)} analyses ou examens ajoutés, {len(completed)} complétés. "
                              "Vérifiez les unités et les bornes avec celles de votre laboratoire.")
    if skipped:
        messages.warning(request, "Gardés tels quels, car des valeurs normales étaient déjà écrites : "
                                  f"{', '.join(skipped)}. Ajoutez vous-même leur unité et leurs bornes.")
    return redirect('dashboard:medicaltest_list')


class MedicalTestDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    model = MedicalTest
    template_name = 'dashboard/medicaltest_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicaltest_list')

    deleted_message = 'Analyse supprimée.'


# --- MedicalAct Views ---
class MedicalActListView(LoginRequiredMixin, generic.ListView):
    model = MedicalAct
    template_name = 'dashboard/medicalact_list.html'
    context_object_name = 'medicalacts'
    queryset = MedicalAct.objects.prefetch_related('insurer_prices__insurer')
    ordering = ['name']
    paginate_by = 10

def price_history(act):
    """Changements de prix, du plus récent au plus ancien : date, auteur, tarif, ancien et nouveau prix."""
    insurers = dict(Insurer.objects.values_list('pk', 'name'))
    records = [(record, 'Prix du catalogue') for record in act.history.select_related('history_user')]
    records += [(record, insurers.get(record.insurer_id, 'Assurance'))
                for record in InsurerPrice.history.filter(medical_act_id=act.pk).select_related('history_user')]
    current, changes = {}, []
    for record, label in sorted(records, key=lambda item: (item[0].history_date, item[0].history_id)):
        price = None if record.history_type == '-' else record.price
        if label in current and current[label] == price or label not in current and price is None:
            continue
        changes.append({'at': record.history_date, 'user': record.history_user, 'label': label,
                        'old': current.get(label), 'new': price, 'reason': record.history_change_reason})
        current[label] = price
    return changes[::-1]


class MedicalActEditMixin(LoginRequiredMixin):
    """Un acte et ses tarifs par assurance, enregistrés ensemble."""
    model = MedicalAct
    form_class = MedicalActForm
    template_name = 'dashboard/medicalact_form.html'
    success_url = reverse_lazy('dashboard:medicalact_list')
    saved_message = ''

    def prices(self):
        # Une page sans tableau de tarifs garde les tarifs existants.
        data = self.request.POST if 'prices-TOTAL_FORMS' in self.request.POST else None
        return InsurerPriceFormSet(data, instance=self.object, prefix='prices')

    def get_context_data(self, **kwargs):
        kwargs.setdefault('prices', self.prices())
        return super().get_context_data(
            changes=price_history(self.object) if self.object else [], **kwargs)

    def form_valid(self, form):
        prices = self.prices()
        if prices.is_bound and not prices.is_valid():
            return self.render_to_response(self.get_context_data(form=form, prices=prices))
        with transaction.atomic():
            response = super().form_valid(form)
            if prices.is_bound:
                prices.instance = self.object
                prices.save()
        messages.success(self.request, self.saved_message)
        return response


class MedicalActCreateView(MedicalActEditMixin, generic.CreateView):
    saved_message = 'Acte médical ajouté.'


class MedicalActUpdateView(MedicalActEditMixin, generic.UpdateView):
    saved_message = 'Acte médical modifié.'


class MedicalActDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, generic.DeleteView):
    model = MedicalAct
    template_name = 'dashboard/medicalact_confirm_delete.html'
    success_url = reverse_lazy('dashboard:medicalact_list')

    deleted_message = 'Acte médical supprimé.'


@login_required
def clinic_settings(request):
    """Réglages du cabinet, réservés à l'administrateur (voir accounts/permissions.py)."""
    form = ClinicSettingsForm(request.POST or None, request.FILES or None, instance=ClinicSettings.load())
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Réglages enregistrés.')
        return redirect('dashboard:clinic_settings')
    return render(request, 'dashboard/clinic_settings.html', {'form': form})


# Médecin inventé pour l'aperçu : chaque document prend le nom de celui qui le signe.
SAMPLE_DOCTOR = SimpleNamespace(
    get_full_name=lambda: 'Prénom NOM', doctor_profile=SimpleNamespace(speciality='Spécialité', order_number='0000'))


@login_required
def letterhead(request):
    """En-tête et pied de page des impressions, avec un aperçu avant d'enregistrer."""
    preview = request.method == 'POST' and 'preview' in request.POST
    form = LetterheadForm(request.POST or None, None if preview else request.FILES or None, instance=ClinicSettings.load())
    if preview:
        form.is_valid()  # remplit form.instance, sans rien enregistrer
        clinic = form.instance
        return render(request, 'dashboard/letterhead_preview.html', {
            'clinic': clinic, 'errors': form.errors,
            'head': letterheads.letterhead(clinic, SAMPLE_DOCTOR, header=True, footer=clinic.print_footer)})
    if request.method == 'POST' and form.is_valid():
        clinic = form.save()
        messages.success(request, 'En-tête et pied de page enregistrés.')
        if unprintable(letterheads.letterhead(clinic, SAMPLE_DOCTOR).text):
            messages.warning(
                request, "Le PDF ne sait pas écrire une partie de ce texte, par exemple l'arabe : les documents "
                         "s'imprimeront depuis le navigateur. Pour garder le PDF, envoyez plutôt une image.")
        return redirect('dashboard:letterhead')
    return render(request, 'dashboard/letterhead.html', {'form': form, 'words': letterheads.WORDS.items()})
