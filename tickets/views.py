from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from tickets.models import Ticket
from django.core.exceptions import PermissionDenied
from .forms import (
    TicketForm,
    AdminTicketUpdateForm,
    TechnicianTicketUpdateForm,
    CommentForm,
)
from django.views.decorators.http import require_POST


@login_required
def home(request):
    my_tickets = Ticket.objects.filter(
        created_by=request.user
    )

    context = {
        'title': 'IT Helpdesk',
        'description': 'System for managing IT support tickets',

        'tickets_count': my_tickets.count(),

        'in_progress_count': my_tickets.filter(
            status=Ticket.Status.IN_PROGRESS
        ).count(),

        'resolved_count': my_tickets.filter(
            status=Ticket.Status.RESOLVED
        ).count(),

        'recent_tickets': my_tickets.select_related(
            'category'
        ).order_by('-created_at')[:5],
    }

    return render(request, 'tickets/home.html', context)

@login_required
def ticket_delete(request, pk):
    if request.user.is_superuser or request.user.role == 'ADMIN':
        ticket = get_object_or_404(Ticket, pk=pk)
    else:
        ticket = get_object_or_404(
            Ticket,
            pk=pk,
            created_by=request.user,
            status=Ticket.Status.NEW
        )

    if request.method == 'POST':
        ticket.delete()
        return redirect('ticket_list')

    return render(
        request,
        'tickets/ticket_confirm_delete.html',
        {'ticket': ticket}
    )

@login_required
def ticket_list(request):
    tickets = get_visible_tickets(request.user).order_by('-created_at')

    query = request.GET.get('q', '')
    if query:
        tickets = tickets.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query)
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
        'status_choices': Ticket._meta.get_field('status').choices,
        'priority_choices': Ticket._meta.get_field('priority').choices,
    }

    return render(request, 'tickets/ticket_list.html', context)

@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(
        get_visible_tickets(request.user).prefetch_related(
            'comments__author'
        ),
        pk=pk
    )

    form = CommentForm()

    return render(
        request,
        'tickets/ticket_detail.html',
        {
            'ticket': ticket,
            'form': form,
        }
    )

@login_required
def ticket_create(request):
    if request.method == 'POST':
        form = TicketForm(request.POST)

        if form.is_valid():
            ticket = form.save(commit=False)
            ticket.created_by = request.user
            ticket.save()

            return redirect('ticket_detail', pk=ticket.pk)

    else:
        form = TicketForm()

    return render(
        request,
        'tickets/ticket_form.html',
        {'form': form}
    )

def get_visible_tickets(user):
    """
    Возвращает заявки, доступные текущему пользователю.
    """

    tickets = Ticket.objects.select_related(
        'category',
        'created_by',
        'assigned_to'
    )

    if user.is_superuser or user.role == 'ADMIN':
        return tickets

    if user.role == 'TECHNICIAN':
        return tickets.filter(assigned_to=user)

    return tickets.filter(created_by=user)

@login_required
def ticket_update(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)

    is_admin = (
        request.user.is_superuser
        or request.user.role == 'ADMIN'
    )

    is_assigned_technician = (
        request.user.role == 'TECHNICIAN'
        and ticket.assigned_to_id == request.user.id
    )

    if is_admin:
        form_class = AdminTicketUpdateForm
    elif is_assigned_technician:
        form_class = TechnicianTicketUpdateForm
    else:
        raise PermissionDenied

    if request.method == 'POST':
        form = form_class(request.POST, instance=ticket)

        if form.is_valid():
            form.save()
            return redirect('ticket_detail', pk=ticket.pk)
    else:
        form = form_class(instance=ticket)

    return render(
        request,
        'tickets/ticket_update_form.html',
        {
            'form': form,
            'ticket': ticket,
        }
    )

@login_required
@require_POST
def comment_create(request, pk):
    ticket = get_object_or_404(
        get_visible_tickets(request.user),
        pk=pk
    )

    form = CommentForm(request.POST)

    if form.is_valid():
        comment = form.save(commit=False)
        comment.ticket = ticket
        comment.author = request.user
        comment.save()

        return redirect('ticket_detail', pk=ticket.pk)

    ticket = get_object_or_404(
        get_visible_tickets(request.user).prefetch_related(
            'comments__author'
        ),
        pk=pk
    )

    return render(
        request,
        'tickets/ticket_detail.html',
        {
            'ticket': ticket,
            'form': form,
        }
    )