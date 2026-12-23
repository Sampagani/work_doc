# # accounts/views.py
# from django.shortcuts import render, redirect, get_object_or_404
# from django.urls import reverse_lazy
# from django.views import generic
# from django.contrib.auth import login, authenticate
# from django.contrib import messages
# from django.contrib.auth.forms import AuthenticationForm
# from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin # Import Mixins
# from django.db import transaction # Import transaction
# from django.http import Http404

# from .forms import (
#     UserRegistrationForm,
#     UserProfileUpdateForm,
#     DoctorProfileUpdateForm
#     # SecretaryProfileUpdateForm # Uncomment if created
# )
# from .models import UserProfile, Doctor, Secretary


# def signup(request):
#     if request.method == 'POST':
#         form = UserRegistrationForm(request.POST)
#         if form.is_valid():
#             user = form.save()
#             user_type = form.cleaned_data['user_type']
            
#             # Create specific profile based on user type
#             if user_type == 'doctor':
#                 Doctor.objects.create(user_profile=user)
#             elif user_type == 'secretary':
#                 Secretary.objects.create(user_profile=user)
            
#             login(request, user)
#             messages.success(request, 'Account created successfully!')
#             return redirect('home')  # Redirect to home page
#         else:
#              messages.error(request, 'Corrigez les erreurs ci-dessous.')
#     else:
#         form = UserRegistrationForm()
#     return render(request, 'accounts/signup.html', {'form': form})

# def custom_login(request):
#     if request.method == 'POST':
#         form = AuthenticationForm(request, data=request.POST)
#         if form.is_valid():
#             username = form.cleaned_data.get('username')
#             password = form.cleaned_data.get('password')
#             user = authenticate(username=username, password=password)
#             if user is not None:
#                 login(request, user)
#                 messages.success(request, 'Vous êtes connecté.')
#                 return redirect('home')  # Redirect to home page after login
#             else:
#                 messages.error(request, 'Invalid username or password.')
#         else:
#             messages.error(request, 'Corrigez les erreurs ci-dessous.')
#     else:
#         form = AuthenticationForm()
#     return render(request, 'accounts/login.html', {'form': form})

# class StaffRequiredMixin(UserPassesTestMixin):
#     """Mixin to ensure the user is staff."""
#     def test_func(self):
#         return self.request.user.is_staff

# class UserProfileListView(LoginRequiredMixin, StaffRequiredMixin, generic.ListView):
#     model = UserProfile
#     template_name = 'accounts/user_profile_list.html'
#     context_object_name = 'profiles'
#     paginate_by = 15

#     def get_queryset(self):
#         # List only doctors and secretaries, exclude superusers unless explicitly needed
#         return UserProfile.objects.filter(
#             user_type__in=['doctor', 'secretary'],
#             is_superuser=False
#         ).order_by('last_name', 'first_name')

# class UserProfileDetailView(LoginRequiredMixin, StaffRequiredMixin, generic.DetailView):
#     model = UserProfile
#     template_name = 'accounts/user_profile_detail.html'
#     context_object_name = 'profile'

#     def get_queryset(self):
#         # Ensure we only fetch details for doctors or secretaries
#         return UserProfile.objects.filter(user_type__in=['doctor', 'secretary'])

#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         profile = self.get_object()
#         # Add related profile info if exists
#         if profile.user_type == 'doctor' and hasattr(profile, 'doctor_profile'):
#             context['doctor_profile'] = profile.doctor_profile
#         # Add similar logic for secretary if needed
#         # elif profile.user_type == 'secretary' and hasattr(profile, 'secretary_profile'):
#         #     context['secretary_profile'] = profile.secretary_profile
#         return context

# class UserProfileUpdateView(LoginRequiredMixin, StaffRequiredMixin, generic.UpdateView):
#     model = UserProfile
#     form_class = UserProfileUpdateForm
#     template_name = 'accounts/user_profile_form.html'
#     context_object_name = 'profile'

#     def get_success_url(self):
#         return reverse_lazy('accounts:profile_detail', kwargs={'pk': self.object.pk})

#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         profile = self.get_object()
#         context['role_form'] = None # Initialize role_form

#         if self.request.POST:
#             # If POST, populate role form with POST data
#             if profile.user_type == 'doctor' and hasattr(profile, 'doctor_profile'):
#                 context['role_form'] = DoctorProfileUpdateForm(self.request.POST, instance=profile.doctor_profile)
#             # Add elif for Secretary if SecretaryProfileUpdateForm exists
#             # elif profile.user_type == 'secretary' and hasattr(profile, 'secretary_profile'):
#             #    context['role_form'] = SecretaryProfileUpdateForm(self.request.POST, instance=profile.secretary_profile)
#         else:
#             # If GET, populate role form with instance data
#             if profile.user_type == 'doctor' and hasattr(profile, 'doctor_profile'):
#                 context['role_form'] = DoctorProfileUpdateForm(instance=profile.doctor_profile)
#             # Add elif for Secretary if SecretaryProfileUpdateForm exists
#             # elif profile.user_type == 'secretary' and hasattr(profile, 'secretary_profile'):
#             #    context['role_form'] = SecretaryProfileUpdateForm(instance=profile.secretary_profile)

#         context['form_type'] = 'Edit'
#         return context

#     def form_valid(self, form):
#         # Use a transaction to ensure atomicity
#         with transaction.atomic():
#             # Save the UserProfile form
#             self.object = form.save()

#             # Handle the role-specific form
#             role_form = None
#             profile = self.object
#             if profile.user_type == 'doctor' and hasattr(profile, 'doctor_profile'):
#                 role_form = DoctorProfileUpdateForm(self.request.POST, instance=profile.doctor_profile)
#             # Add elif for Secretary if SecretaryProfileUpdateForm exists
#             # elif profile.user_type == 'secretary' and hasattr(profile, 'secretary_profile'):
#             #     role_form = SecretaryProfileUpdateForm(self.request.POST, instance=profile.secretary_profile)

#             if role_form:
#                 if role_form.is_valid():
#                     role_form.save()
#                 else:
#                     # If role_form is invalid, invalidate the whole process
#                     # Add role_form errors to the main form's context for display
#                     messages.error(self.request, 'Corrigez les erreurs dans les informations du médecin.')
#                     # Manually add errors from role_form to the context if needed,
#                     # or rely on re-rendering the page via form_invalid.
#                     # For simplicity, we'll let form_invalid handle re-rendering.
#                     return self.form_invalid(form) # Trigger re-render with errors

#         messages.success(self.request, 'Profil enregistré.')
#         return super().form_valid(form)

#     def form_invalid(self, form):
#         messages.error(self.request, 'Corrigez les erreurs ci-dessous.')
#         # Ensure the role_form is included in the context when re-rendering
#         context = self.get_context_data(form=form)
#         return self.render_to_response(context)

#     def get_queryset(self):
#         # Ensure we only edit doctors or secretaries
#         return UserProfile.objects.filter(user_type__in=['doctor', 'secretary'])

# class UserProfileDeleteView(LoginRequiredMixin, StaffRequiredMixin, generic.DeleteView):
#     model = UserProfile
#     template_name = 'accounts/user_profile_confirm_delete.html'
#     context_object_name = 'profile'
#     success_url = reverse_lazy('accounts:profile_list')

#     def get_queryset(self):
#         # Ensure we only delete doctors or secretaries, not superusers
#         return UserProfile.objects.filter(user_type__in=['doctor', 'secretary'], is_superuser=False)

#     def form_valid(self, form):
#         # Prevent deleting the logged-in user from this view
#         if self.object == self.request.user:
#             messages.error(self.request, "Vous ne pouvez pas supprimer votre propre compte.")
#             return redirect(self.get_success_url())

#         messages.success(self.request, f'Compte {self.object.username} supprimé.')
#         return super().form_valid(form)

# accounts/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.views import generic
from django.contrib.auth import login
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import ProtectedError
from django.http import Http404, HttpResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import (
    UserRegistrationForm,
    UserProfileUpdateForm,
    DoctorProfileUpdateForm
    # SecretaryProfileUpdateForm # Uncomment if created
)
from .lockout import is_locked
from .models import UserProfile, Doctor, Secretary
from django.db.models import Q
from .permissions import PRESCRIBERS, STAFF_USER_TYPES, is_admin
from .two_factor import active_device


class AdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Réservé aux administrateurs (is_staff ou superutilisateur)."""

    def test_func(self):
        return is_admin(self.request.user)


class SelfOrAdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Chacun modifie son profil ; un administrateur les modifie tous."""

    def test_func(self):
        return self.kwargs['pk'] == self.request.user.pk or is_admin(self.request.user)


# --- Signup and Login Views ---
@login_required
def signup(request):
    """Création d'un compte du cabinet, par un administrateur uniquement."""
    if not is_admin(request.user):
        raise PermissionDenied
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            user_type = form.cleaned_data['user_type']
            if user_type in PRESCRIBERS:
                Doctor.objects.create(user_profile=user)
            elif user_type == 'secretary':
                Secretary.objects.create(user_profile=user)
            messages.success(request, f'Compte {user.username} créé.')
            return redirect('accounts:profile_list')
        else:
             messages.error(request, 'Corrigez les erreurs ci-dessous.')
    else:
        form = UserRegistrationForm()
    return render(request, 'accounts/signup.html', {'form': form})

def custom_login(request):
    if request.method == 'POST':
        locked = is_locked(request, request.POST.get('username'))
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, 'Vous êtes connecté.')
            next_url = request.POST.get('next', '')
            if url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
                return redirect(next_url)
            return redirect('home')
        if locked or is_locked(request, request.POST.get('username')):
            # Même message que le compte existe ou non.
            form.errors.clear()
            form.add_error(None, (
                f"Trop d'échecs de connexion. Réessayez dans {settings.LOGIN_LOCK_MINUTES} minutes, "
                "ou demandez un nouveau mot de passe à l'administrateur."))
    else:
        form = AuthenticationForm()
    return render(request, 'accounts/login.html', {
        'form': form,
        'next': request.POST.get('next') or request.GET.get('next', ''),
        'expired': 'expired' in request.GET,
    })


@login_required
def keep_alive(request):
    """Appelée par le navigateur pendant une saisie : la session reste ouverte."""
    return HttpResponse(status=204)


class ChangePasswordView(LoginRequiredMixin, SuccessMessageMixin, PasswordChangeView):
    template_name = 'accounts/password_change.html'
    success_message = "Votre mot de passe a été changé."

    def get_success_url(self):
        return reverse_lazy('accounts:profile_detail', kwargs={'pk': self.request.user.pk})


@login_required
@require_POST
def profile_set_active(request, pk):
    """Ouvre ou ferme l'accès d'un compte, sans rien effacer."""
    if not is_admin(request.user):
        raise PermissionDenied
    profile = get_object_or_404(UserProfile, pk=pk, user_type__in=STAFF_USER_TYPES, is_superuser=False)
    if profile == request.user:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
        return redirect('accounts:profile_list')
    profile.is_active = request.POST.get('active') == '1'
    profile.save()
    state = 'activé' if profile.is_active else 'désactivé : il ne peut plus se connecter'
    messages.success(request, f"Compte {profile.username} {state}.")
    return redirect('accounts:profile_list')


# --- User Profile CRUD Views ---

class UserProfileListView(LoginRequiredMixin, generic.ListView):
    model = UserProfile
    template_name = 'accounts/user_profile_list.html'
    context_object_name = 'profiles'
    paginate_by = 15

    def get_queryset(self):
        return UserProfile.objects.filter(
            user_type__in=STAFF_USER_TYPES,
            is_superuser=False
        ).order_by('last_name', 'first_name')

class UserProfileDetailView(LoginRequiredMixin, generic.DetailView):
    model = UserProfile
    template_name = 'accounts/user_profile_detail.html'
    context_object_name = 'profile'

    def get_queryset(self):
        # Chacun peut ouvrir son propre profil, même un superutilisateur sans rôle.
        return UserProfile.objects.filter(Q(user_type__in=STAFF_USER_TYPES) | Q(pk=self.request.user.pk))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = self.get_object()
        if hasattr(profile, 'doctor_profile'):
            context['doctor_profile'] = profile.doctor_profile
        context['has_two_factor'] = active_device(profile) is not None
        # Add similar logic for secretary if needed
        return context

class UserProfileUpdateView(SelfOrAdminRequiredMixin, generic.UpdateView):
    model = UserProfile
    form_class = UserProfileUpdateForm
    template_name = 'accounts/user_profile_form.html'
    context_object_name = 'profile'

    def get_success_url(self):
        return reverse_lazy('accounts:profile_detail', kwargs={'pk': self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = self.get_object()
        context['role_form'] = None

        if self.request.POST:
            if hasattr(profile, 'doctor_profile'):
                context['role_form'] = DoctorProfileUpdateForm(
                    self.request.POST, self.request.FILES, instance=profile.doctor_profile,
                    own=profile.pk == self.request.user.pk)
            # Add elif for Secretary if SecretaryProfileUpdateForm exists
        else:
            if hasattr(profile, 'doctor_profile'):
                context['role_form'] = DoctorProfileUpdateForm(
                    instance=profile.doctor_profile, own=profile.pk == self.request.user.pk)
            # Add elif for Secretary if SecretaryProfileUpdateForm exists

        context['form_type'] = 'Edit'
        return context

    def form_valid(self, form):
        with transaction.atomic():
            self.object = form.save()
            role_form = None
            profile = self.object
            if hasattr(profile, 'doctor_profile'):
                role_form = DoctorProfileUpdateForm(
                    self.request.POST, self.request.FILES, instance=profile.doctor_profile,
                    own=profile.pk == self.request.user.pk)
            # Add elif for Secretary if SecretaryProfileUpdateForm exists

            if role_form:
                if role_form.is_valid():
                    role_form.save()
                else:
                    messages.error(self.request, 'Corrigez les erreurs dans les informations du médecin.')
                    return self.form_invalid(form)

        messages.success(self.request, 'Profil enregistré.')
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, 'Corrigez les erreurs ci-dessous.')
        context = self.get_context_data(form=form)
        return self.render_to_response(context)

    def get_queryset(self):
        # Chacun peut ouvrir son propre profil, même un superutilisateur sans rôle.
        return UserProfile.objects.filter(Q(user_type__in=STAFF_USER_TYPES) | Q(pk=self.request.user.pk))

class UserProfileDeleteView(AdminRequiredMixin, generic.DeleteView):
    model = UserProfile
    template_name = 'accounts/user_profile_confirm_delete.html'
    context_object_name = 'profile'
    success_url = reverse_lazy('accounts:profile_list')

    def get_queryset(self):
        return UserProfile.objects.filter(user_type__in=STAFF_USER_TYPES, is_superuser=False)

    def form_valid(self, form):
        if self.object == self.request.user:
            messages.error(self.request, "Vous ne pouvez pas supprimer votre propre compte.")
            return redirect(self.get_success_url())

        # Supprimer ce compte effacerait ses consultations et ses analyses.
        if self.object.doctor_consultations.exists() or self.object.analyses_tests.exists():
            return self.refuse_deletion()
        try:
            response = super().form_valid(form)
        except ProtectedError:  # ordonnances, lettres, certificats
            return self.refuse_deletion()
        messages.success(self.request, f'Compte {self.object.username} supprimé.')
        return response

    def refuse_deletion(self):
        messages.error(
            self.request,
            f"{self.object.username} a des consultations ou des documents enregistrés : suppression impossible. "
            "Pour lui retirer l'accès, utilisez « Désactiver »."
        )
        return redirect(self.success_url)
