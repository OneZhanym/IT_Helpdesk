from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from tickets.models import Ticket
from .forms import TicketForm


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

def ticket_list(request):
    tickets = Ticket.objects.select_related(
        'category',
        'created_by',
        'assigned_to'
    ).order_by('-created_at')

    #Search functionality
    query = request.GET.get('q', '')

    if query:
        tickets = tickets.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query) 
        )

    #Filter by status
    selected_status = request.GET.get('status', '')

    if selected_status:
        tickets = tickets.filter(status=selected_status)

    #Filter by priority
    selected_priority = request.GET.get('priority', '')

    if selected_priority:
        tickets = tickets.filter(priority=selected_priority)

    #Pagination
    paginator = Paginator(tickets, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'tickets': page_obj,
        'query': query,
        'selected_status': selected_status,
        'selected_priority': selected_priority,
        'status_choices': Ticket._meta.get_field('status').choices,
        'priority_choices': Ticket._meta.get_field('priority').choices,
    }

    return render(
        request,
        'tickets/ticket_list.html',
        context
    )

def ticket_detail(request, pk):
    ticket = get_object_or_404(
        Ticket.objects.select_related(
            'category',
            'created_by',
            'assigned_to'
        ).prefetch_related('comments__author'),
        pk=pk
    )

    return render(
        request,
        'tickets/ticket_detail.html',
        {'ticket': ticket}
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
