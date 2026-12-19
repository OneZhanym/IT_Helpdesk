from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    AdminTicketUpdateForm,
    CommentForm,
    TechnicianTicketUpdateForm,
    TicketForm,
)
from .models import Comment, Notification, Ticket

User = get_user_model()


def is_admin_user(user):
    return user.is_superuser or user.role == User.Role.ADMIN


def is_technician_user(user):
    return user.role == User.Role.TECHNICIAN


def get_visible_tickets(user):
    """
    Returns tickets visible to the given user based on role.
    """
    tickets = Ticket.objects.select_related(
        'category',
        'created_by',
        'assigned_to',
    )

    if is_admin_user(user):
        return tickets

    if is_technician_user(user):
        return tickets.filter(assigned_to=user)

    return tickets.filter(created_by=user)


def get_ticket_detail_queryset(user):
    comments_prefetch = Prefetch(
        'comments',
        queryset=Comment.objects.select_related('author').order_by('created_at'),
    )
    return get_visible_tickets(user).prefetch_related(
        comments_prefetch,
        'history__actor',
    )


def create_notification(recipient, ticket, message, actor=None):
    if not recipient:
        return None
    if actor is not None and recipient.pk == actor.pk:
        return None
    return Notification.objects.create(
        recipient=recipient,
        ticket=ticket,
        message=message,
    )


def record_ticket_change(ticket, actor, action, old_value, new_value):
    from .models import TicketHistory

    return TicketHistory.objects.create(
        ticket=ticket,
        actor=actor,
        action=action,
        old_value=str(old_value),
        new_value=str(new_value),
    )


@login_required
def home(request):
    user = request.user
    tickets_base = Ticket.objects.select_related(
        'category',
        'created_by',
        'assigned_to',
    )

    if is_admin_user(user):
        role_key = 'ADMIN'
        stats = [
            {'label': 'Total Tickets', 'value': tickets_base.count(), 'hint': 'All requests in the system'},
            {'label': 'New', 'value': tickets_base.filter(status=Ticket.Status.NEW).count(), 'hint': 'Awaiting triage'},
            {'label': 'In Progress', 'value': tickets_base.filter(status=Ticket.Status.IN_PROGRESS).count(), 'hint': 'Actively being worked on'},
            {'label': 'Waiting', 'value': tickets_base.filter(status=Ticket.Status.WAITING).count(), 'hint': 'Pending response or info'},
            {'label': 'Resolved', 'value': tickets_base.filter(status=Ticket.Status.RESOLVED).count(), 'hint': 'Completed requests'},
            {'label': 'Closed', 'value': tickets_base.filter(status=Ticket.Status.CLOSED).count(), 'hint': 'Archived requests'},
            {'label': 'Unassigned', 'value': tickets_base.filter(assigned_to__isnull=True).count(), 'hint': 'Need a technician'},
            {'label': 'Active Users', 'value': User.objects.filter(is_active=True).count(), 'hint': 'Enabled accounts'},
        ]
        recent_tickets = tickets_base.order_by('-created_at')[:5]
        context = {
            'title': 'Admin Dashboard',
            'description': 'Overview of all support requests and system activity.',
            'role_key': role_key,
            'stats': stats,
            'recent_title': 'Recent Tickets',
            'recent_tickets': recent_tickets,
        }
    elif is_technician_user(user):
        role_key = 'TECHNICIAN'
        assigned_tickets = tickets_base.filter(assigned_to=user)
        stats = [
            {'label': 'Assigned Tickets', 'value': assigned_tickets.count(), 'hint': 'Total assigned to you'},
            {'label': 'New Assigned', 'value': assigned_tickets.filter(status=Ticket.Status.NEW).count(), 'hint': 'Ready to pick up'},
            {'label': 'In Progress', 'value': assigned_tickets.filter(status=Ticket.Status.IN_PROGRESS).count(), 'hint': 'Currently handling'},
            {'label': 'Resolved', 'value': assigned_tickets.filter(status=Ticket.Status.RESOLVED).count(), 'hint': 'Resolved by you'},
        ]
        recent_tickets = assigned_tickets.order_by('-created_at')[:5]
        context = {
            'title': 'Technician Dashboard',
            'description': 'Track and handle the support requests assigned to you.',
            'role_key': role_key,
            'stats': stats,
            'recent_title': 'Recent Assigned Tickets',
            'recent_tickets': recent_tickets,
        }
    else:
        role_key = 'USER'
        my_tickets = tickets_base.filter(created_by=user)
        stats = [
            {'label': 'My Tickets', 'value': my_tickets.count(), 'hint': 'Total submitted requests'},
            {'label': 'In Progress', 'value': my_tickets.filter(status=Ticket.Status.IN_PROGRESS).count(), 'hint': 'Requests being processed'},
            {'label': 'Resolved', 'value': my_tickets.filter(status=Ticket.Status.RESOLVED).count(), 'hint': 'Successfully resolved requests'},
        ]
        recent_tickets = my_tickets.order_by('-created_at')[:5]
        context = {
            'title': 'Dashboard',
            'description': 'Track your IT support requests and updates.',
            'role_key': role_key,
            'stats': stats,
            'recent_title': 'Recent Tickets',
            'recent_tickets': recent_tickets,
        }

    return render(request, 'tickets/home.html', context)


@login_required
def ticket_delete(request, pk):
    if is_admin_user(request.user):
        ticket = get_object_or_404(Ticket, pk=pk)
    else:
        ticket = get_object_or_404(
            Ticket,
            pk=pk,
            created_by=request.user,
            status=Ticket.Status.NEW,
        )

    if request.method == 'POST':
        ticket.delete()
        messages.success(request, 'Ticket deleted successfully.')
        return redirect('ticket_list')

    return render(
        request,
        'tickets/ticket_confirm_delete.html',
        {'ticket': ticket},
    )


@login_required
def ticket_list(request):
    tickets = get_visible_tickets(request.user).order_by('-created_at')

    query = request.GET.get('q', '').strip()
    if query:
        tickets = tickets.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
        )

    selected_status = request.GET.get('status', '')
    if selected_status:
        tickets = tickets.filter(status=selected_status)

    selected_priority = request.GET.get('priority', '')
    if selected_priority:
        tickets = tickets.filter(priority=selected_priority)

    paginator = Paginator(tickets, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'tickets': page_obj,
        'query': query,
        'selected_status': selected_status,
        'selected_priority': selected_priority,
        'status_choices': Ticket.Status.choices,
        'priority_choices': Ticket.Priority.choices,
    }

    return render(request, 'tickets/ticket_list.html', context)


@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(
        get_ticket_detail_queryset(request.user),
        pk=pk,
    )

    form = CommentForm()

    return render(
        request,
        'tickets/ticket_detail.html',
        {
            'ticket': ticket,
            'form': form,
        },
    )


@login_required
def ticket_create(request):
    if request.method == 'POST':
        form = TicketForm(request.POST)

        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.created_by = request.user
            ticket.save()

            record_ticket_change(
                ticket,
                request.user,
                'Ticket created',
                '',
                ticket.get_status_display(),
            )

            messages.success(request, f'Ticket #{ticket.pk} created successfully.')
            return redirect('ticket_detail', pk=ticket.pk)
    else:
        form = TicketForm()

    return render(
        request,
        'tickets/ticket_form.html',
        {'form': form},
    )


@login_required
def ticket_update(request, pk):
    ticket = get_object_or_404(
        get_visible_tickets(request.user),
        pk=pk,
    )

    is_admin = is_admin_user(request.user)
    is_assigned_technician = (
        is_technician_user(request.user)
        and ticket.assigned_to_id == request.user.id
    )

    if is_admin:
        form_class = AdminTicketUpdateForm
    elif is_assigned_technician:
        form_class = TechnicianTicketUpdateForm
    else:
        raise PermissionDenied

    if request.method == 'POST':
        # Capture previous values BEFORE instantiating/validating the ModelForm,
        # because form.is_valid() mutates form.instance (ticket) in place.
        old_status = ticket.status
        old_status_display = ticket.get_status_display()
        old_priority = ticket.priority
        old_priority_display = ticket.get_priority_display()
        old_assigned_id = ticket.assigned_to_id
        old_assigned_name = (
            ticket.assigned_to.username
            if ticket.assigned_to else 'Not assigned'
        )

        form = form_class(request.POST, instance=ticket)

        if form.is_valid():
            updated_ticket = form.save()

            # 1. Status change.
            if old_status != updated_ticket.status:
                new_status_display = updated_ticket.get_status_display()

                record_ticket_change(
                    updated_ticket,
                    request.user,
                    'Status changed',
                    old_status_display,
                    new_status_display,
                )

                create_notification(
                    updated_ticket.created_by,
                    updated_ticket,
                    f'Status of ticket #{updated_ticket.pk} changed to {new_status_display}',
                    actor=request.user,
                )

            # 2. Priority change (admins only, guarded by AdminTicketUpdateForm).
            if old_priority != updated_ticket.priority:
                new_priority_display = updated_ticket.get_priority_display()

                record_ticket_change(
                    updated_ticket,
                    request.user,
                    'Priority changed',
                    old_priority_display,
                    new_priority_display,
                )

            # 3. Technician assignment / reassignment / unassignment.
            if old_assigned_id != updated_ticket.assigned_to_id:
                new_assigned = updated_ticket.assigned_to
                new_assigned_name = (
                    new_assigned.username
                    if new_assigned else 'Not assigned'
                )

                if old_assigned_id is None and new_assigned is not None:
                    action = 'Technician assigned'
                elif old_assigned_id is not None and new_assigned is None:
                    action = 'Technician unassigned'
                else:
                    action = 'Technician changed'

                record_ticket_change(
                    updated_ticket,
                    request.user,
                    action,
                    old_assigned_name,
                    new_assigned_name,
                )

                if new_assigned is not None:
                    create_notification(
                        new_assigned,
                        updated_ticket,
                        f'You have been assigned ticket #{updated_ticket.pk}',
                        actor=request.user,
                    )

            messages.success(request, f'Ticket #{updated_ticket.pk} updated successfully.')
            return redirect('ticket_detail', pk=updated_ticket.pk)
    else:
        form = form_class(instance=ticket)

    return render(
        request,
        'tickets/ticket_update_form.html',
        {
            'form': form,
            'ticket': ticket,
        },
    )


@login_required
@require_POST
def comment_create(request, pk):
    ticket = get_object_or_404(
        get_visible_tickets(request.user),
        pk=pk,
    )

    form = CommentForm(request.POST)

    if form.is_valid():
        comment = form.save(commit=False)
        comment.ticket = ticket
        comment.author = request.user
        comment.save()

        recipients = set()
        if ticket.created_by_id != request.user.id:
            recipients.add(ticket.created_by)
        if ticket.assigned_to_id and ticket.assigned_to_id != request.user.id:
            recipients.add(ticket.assigned_to)
        elif not ticket.assigned_to_id and not is_admin_user(request.user):
            admin_users = User.objects.filter(
                role=User.Role.ADMIN,
                is_active=True,
            ).exclude(pk=request.user.id)
            recipients.update(admin_users)

        for recipient in recipients:
            create_notification(
                recipient,
                ticket,
                f'New comment on ticket #{ticket.pk} from {request.user.username}',
                actor=request.user,
            )

        record_ticket_change(
            ticket,
            request.user,
            'Comment added',
            '',
            f'Comment by {request.user.username}',
        )
        messages.success(request, 'Comment added.')
        return redirect('ticket_detail', pk=ticket.pk)

    ticket = get_object_or_404(
        get_ticket_detail_queryset(request.user),
        pk=pk,
    )

    return render(
        request,
        'tickets/ticket_detail.html',
        {
            'ticket': ticket,
            'form': form,
        },
    )


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(
        recipient=request.user,
    ).select_related('ticket')

    unread_count = notifications.filter(is_read=False).count()

    return render(
        request,
        'tickets/notification_list.html',
        {
            'notifications': notifications,
            'unread_count': unread_count,
        },
    )


@login_required
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )

    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])

    return redirect('notification_list')


@login_required
@require_POST
def notification_read_all(request):
    Notification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(is_read=True)

    messages.success(request, 'All notifications marked as read.')
    return redirect('notification_list')
