# MEDICAL_SOFT/messaging/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Max, Count, OuterRef, Subquery
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator

from django.conf import settings
from .context_processors import count_unread
from .models import Conversation, Message, Task
from .forms import MessageForm, StartConversationForm, TaskForm
from accounts.models import UserProfile # Assuming UserProfile is your custom user model
from accounts.permissions import STAFF_USER_TYPES, is_admin, is_care_staff
from medical_records.models import Patient

@login_required
def inbox_view(request):
    # Get conversations where the current user is a participant
    # Annotate with the timestamp of the last message for ordering
    # Annotate with unread message count for the current user
    user_conversations = Conversation.objects.filter(
        participants=request.user
    ).annotate(
        last_message_timestamp=Max('messages__timestamp'),
        # Count unread messages not sent by the current user
        unread_count=Count(
            'messages',
            filter=Q(messages__is_read=False) & ~Q(messages__sender=request.user)
        )
    ).order_by('-last_message_timestamp') # Order by most recently active

    context = {
        'conversations': user_conversations,
        'active_tab': 'messaging_inbox', # For sidebar highlighting
    }
    return render(request, 'messaging/inbox.html', context)

def _chosen_patient(request):
    """Patient donné par l'adresse (?patient=), ou None."""
    number = request.GET.get('patient', '')
    return Patient.objects.filter(pk=number).first() if number.isdigit() and len(number) < 19 else None


@login_required
def conversation_detail_view(request, pk):
    conversation = get_object_or_404(Conversation, pk=pk, participants=request.user)
    form = MessageForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            form.instance.conversation, form.instance.sender = conversation, request.user
            form.save()
            conversation.save(update_fields=['updated_at'])  # remonte la conversation dans la liste
            return redirect('messaging:conversation_detail', pk=pk)
        messages.error(request, "Message non envoyé. Réessayez.")
    # La liste est lue avant de marquer : un message arrivé entre les deux ne serait jamais affiché.
    shown = list(conversation.messages.select_related('sender', 'patient').order_by('pk'))
    _mark_read(conversation, request.user, shown)
    return render(request, 'messaging/conversation_detail.html', {
        'conversation': conversation, 'messages_list': shown, 'last_id': shown[-1].pk if shown else 0, 'form': form,
        'other_participant': conversation.get_other_participant(request.user), 'active_tab': 'messaging_inbox'})


def _mark_read(conversation, user, shown):
    conversation.messages.filter(
        is_read=False, pk__in=[item.pk for item in shown]).exclude(sender=user).update(is_read=True)


@login_required
def new_messages(request, pk):
    """Messages arrivés depuis le dernier affiché (?after=), et jusqu'où l'autre a lu les nôtres."""
    conversation = get_object_or_404(Conversation, pk=pk, participants=request.user)
    after = request.GET.get('after', '')
    shown = list(conversation.messages.filter(
        pk__gt=int(after) if after.isdigit() and len(after) < 19 else 0).select_related('sender', 'patient').order_by('pk'))
    _mark_read(conversation, request.user, shown)
    other = conversation.get_other_participant(request.user)
    read = conversation.messages.filter(sender=request.user, is_read=True).order_by('-pk').values_list('pk', flat=True).first()
    return JsonResponse({
        'html': ''.join(render_to_string('messaging/_message.html', {
            'message': item, 'other_participant': other}, request) for item in shown),
        'last': shown[-1].pk if shown else None, 'read_until': read or 0, 'unread': count_unread(request.user)})


@login_required
def unread_count(request):
    return JsonResponse({'unread': count_unread(request.user)})


@login_required
def start_conversation_view(request):
    if request.method == 'POST':
        form = StartConversationForm(request.POST, user=request.user)
        if form.is_valid():
            recipient = form.cleaned_data['recipient']
            initial_content = form.cleaned_data['initial_message']

            # Check if a conversation already exists between these two users
            # This query is a bit complex for ManyToManyField to find exact two participants
            existing_conversation = Conversation.objects.annotate(
                num_participants=Count('participants')
            ).filter(
                participants=request.user
            ).filter(
                participants=recipient
            ).filter(
                num_participants=2 # Ensure it's a 2-person chat
            ).first()


            if existing_conversation:
                conversation = existing_conversation
                messages.info(request, f"Une conversation avec {recipient.username} existe déjà.")
            else:
                conversation = Conversation.objects.create()
                conversation.participants.add(request.user, recipient)
            
            # Create the initial message
            Message.objects.create(
                conversation=conversation,
                sender=request.user,
                content=initial_content,
                patient=form.cleaned_data.get('patient'),
            )
            # The conversation's updated_at will be set by the Message model's save or a signal
            
            return redirect('messaging:conversation_detail', pk=conversation.pk)
        else:
            # Form is invalid, errors will be handled by the template
            # We need to pass the search query back if it was made
            recipient_username_query = request.POST.get('recipient_username', '')
            user_results = []
            if recipient_username_query and not form.cleaned_data.get('recipient'): # only search if recipient not yet selected
                user_results = UserProfile.objects.filter(
                    Q(username__icontains=recipient_username_query) |
                    Q(first_name__icontains=recipient_username_query) |
                    Q(last_name__icontains=recipient_username_query)
                ).exclude(pk=request.user.pk).filter(user_type__in=STAFF_USER_TYPES, is_active=True)[:10]

            context = {
                'form': form,
                'user_results': user_results,
                'recipient_username_query': recipient_username_query,
                'active_tab': 'messaging_start',
                'chosen_patient': form.cleaned_data.get('patient'),
            }
            return render(request, 'messaging/start_conversation.html', context)

    else: # GET request
        patient = _chosen_patient(request)
        form = StartConversationForm(user=request.user, initial={'patient': patient.pk if patient else None})

    context = {
        'chosen_patient': patient,
        'form': form,
        'user_results': [], # No results on initial GET
        'active_tab': 'messaging_start',
    }
    return render(request, 'messaging/start_conversation.html', context)


@login_required
def ajax_search_users_for_messaging(request):
    """
    AJAX view to search for users to message.
    Excludes the current user and only includes doctors/secretaries.
    """
    query = request.GET.get('q', '').strip()
    users_data = []
    if query:
        # Search by username, first name, or last name
        # Ensure only 'doctor' or 'secretary' user types are included
        results = UserProfile.objects.filter(
            (Q(username__icontains=query) | 
             Q(first_name__icontains=query) |
             Q(last_name__icontains=query)) &
            Q(user_type__in=STAFF_USER_TYPES, is_active=True)
        ).exclude(pk=request.user.pk).values('pk', 'username', 'first_name', 'last_name', 'profile_image')[:10]
        
        for user in results:
            users_data.append({
                'id': user['pk'],
                'username': user['username'],
                'full_name': f"{user['first_name']} {user['last_name']}".strip(),
                'profile_image_url': request.build_absolute_uri(settings.MEDIA_URL + user['profile_image']) if user['profile_image'] else None # Construct full URL
            })
    return JsonResponse({'users': users_data})


# --- Tâches ---

def _visible_tasks(user):
    """L'équipe soignante se partage les tâches ; les autres voient les leurs."""
    tasks = Task.objects.all()
    return tasks if is_care_staff(user) else tasks.filter(Q(assigned_to=user) | Q(created_by=user))


@login_required
def task_list(request):
    patient = _chosen_patient(request)
    if request.method == 'POST':
        form = TaskForm(request.POST)
        if form.is_valid():
            form.instance.created_by = request.user
            task = form.save()
            messages.success(request, f"Tâche ajoutée pour {task.assigned_to.get_full_name() or task.assigned_to.username}.")
            return redirect('messaging:task_list')
        patient = form.cleaned_data.get('patient')
    else:
        form = TaskForm(initial={
            'assigned_to': request.user.pk, 'patient': patient.pk if patient else None,
            'title': 'Rappeler ce patient' if patient else ''})
    show = request.GET.get('show') if request.GET.get('show') in ('team', 'done') else 'mine'
    tasks = _visible_tasks(request.user).select_related('patient', 'assigned_to', 'created_by', 'done_by')
    if show == 'done':
        tasks = tasks.exclude(done_at=None).order_by('-done_at')
    else:
        tasks = tasks.filter(done_at=None)
        if show == 'mine':
            tasks = tasks.filter(assigned_to=request.user)
    return render(request, 'messaging/task_list.html', {
        'form': form, 'chosen_patient': patient, 'show': show, 'active_tab': 'tasks',
        'page_obj': Paginator(tasks, 20).get_page(request.GET.get('page'))})


@login_required
@require_POST
def task_toggle(request, task_id):
    """Marque la tâche faite, ou la remet à faire."""
    task = get_object_or_404(_visible_tasks(request.user), pk=task_id)
    task.done_at, task.done_by = (None, None) if task.done_at else (timezone.now(), request.user)
    task.save(update_fields=['done_at', 'done_by'])
    messages.success(request, "Tâche faite." if task.done_at else "Tâche remise à faire.")
    target = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return redirect(target)
    return redirect('messaging:task_list')


@login_required
@require_POST
def task_delete(request, task_id):
    task = get_object_or_404(_visible_tasks(request.user), pk=task_id)
    if task.created_by != request.user and not is_admin(request.user):
        raise PermissionDenied
    task.delete()
    messages.success(request, "Tâche supprimée.")
    return redirect('messaging:task_list')
