# MEDICAL_SOFT/messaging/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Max, Count, OuterRef, Subquery
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.contrib import messages

from django.conf import settings
from .models import Conversation, Message
from .forms import MessageForm, StartConversationForm
from accounts.models import UserProfile # Assuming UserProfile is your custom user model
from accounts.permissions import STAFF_USER_TYPES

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

@login_required
def conversation_detail_view(request, pk):
    conversation = get_object_or_404(Conversation, pk=pk, participants=request.user)
    
    # Mark messages as read when the conversation is opened by a participant who is not the sender
    messages_to_mark_read = conversation.messages.filter(is_read=False).exclude(sender=request.user)
    for msg in messages_to_mark_read:
        msg.mark_as_read()
        # Manually update the conversation's updated_at to trigger reordering if needed,
        # though marking as read doesn't typically change conversation order.
        # conversation.updated_at = timezone.now()
        # conversation.save(update_fields=['updated_at'])

    form = MessageForm()
    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.conversation = conversation
            message.sender = request.user
            message.save()
            
            # Update conversation's updated_at timestamp
            conversation.updated_at = timezone.now()
            conversation.save(update_fields=['updated_at'])
            
            # Redirect to the same page to show the new message (and clear the form)
            return redirect('messaging:conversation_detail', pk=conversation.pk)
        else:
            messages.error(request, "Could not send message. Please try again.")


    other_participant = conversation.get_other_participant(request.user)
    context = {
        'conversation': conversation,
        'messages_list': conversation.messages.all().order_by('timestamp'),
        'form': form,
        'other_participant': other_participant,
        'active_tab': 'messaging_inbox', # Keep inbox active as this is part of it
    }
    return render(request, 'messaging/conversation_detail.html', context)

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
                messages.info(request, f"A conversation with {recipient.username} already exists.")
            else:
                conversation = Conversation.objects.create()
                conversation.participants.add(request.user, recipient)
            
            # Create the initial message
            Message.objects.create(
                conversation=conversation,
                sender=request.user,
                content=initial_content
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
            }
            return render(request, 'messaging/start_conversation.html', context)

    else: # GET request
        form = StartConversationForm(user=request.user)
    
    context = {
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