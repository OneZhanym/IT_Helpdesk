from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Category, Comment, Notification, Ticket, TicketHistory

User = get_user_model()


class HelpdeskBaseTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='regular_user',
            email='user@example.com',
            password='Password123!',
            role=User.Role.USER,
        )
        self.other_user = User.objects.create_user(
            username='other_user',
            email='other@example.com',
            password='Password123!',
            role=User.Role.USER,
        )
        self.tech1 = User.objects.create_user(
            username='tech_one',
            email='tech1@example.com',
            password='Password123!',
            role=User.Role.TECHNICIAN,
        )
        self.tech2 = User.objects.create_user(
            username='tech_two',
            email='tech2@example.com',
            password='Password123!',
            role=User.Role.TECHNICIAN,
        )
        self.admin = User.objects.create_user(
            username='admin_user',
            email='admin@example.com',
            password='Password123!',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.category = Category.objects.create(
            name='Hardware',
            description='Hardware issues',
        )

    def create_ticket(self, created_by=None, assigned_to=None, status=Ticket.Status.NEW, priority=Ticket.Priority.MEDIUM, title='Printer broken'):
        return Ticket.objects.create(
            title=title,
            description='Detailed problem description',
            category=self.category,
            created_by=created_by or self.user,
            assigned_to=assigned_to,
            status=status,
            priority=priority,
        )


class AccessControlTests(HelpdeskBaseTestCase):
    def test_anonymous_users_redirected_to_login(self):
        for name in ('home', 'ticket_list', 'ticket_create', 'notification_list'):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('login')}?next={reverse(name)}")

    def test_user_sees_only_own_tickets(self):
        own_ticket = self.create_ticket(created_by=self.user, title='Own Ticket')
        other_ticket = self.create_ticket(created_by=self.other_user, title='Other Ticket')

        self.client.force_login(self.user)
        response = self.client.get(reverse('ticket_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_ticket.title)
        self.assertNotContains(response, other_ticket.title)

        self.assertEqual(self.client.get(reverse('ticket_detail', args=[own_ticket.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('ticket_detail', args=[other_ticket.pk])).status_code, 404)

    def test_technician_sees_only_assigned_tickets(self):
        assigned = self.create_ticket(assigned_to=self.tech1, title='Assigned Ticket')
        unassigned = self.create_ticket(assigned_to=self.tech2, title='Other Tech Ticket')

        self.client.force_login(self.tech1)
        response = self.client.get(reverse('ticket_list'))
        self.assertContains(response, assigned.title)
        self.assertNotContains(response, unassigned.title)

        self.assertEqual(self.client.get(reverse('ticket_detail', args=[assigned.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('ticket_detail', args=[unassigned.pk])).status_code, 404)

    def test_admin_sees_all_tickets(self):
        t1 = self.create_ticket(created_by=self.user, title='User Ticket')
        t2 = self.create_ticket(created_by=self.other_user, assigned_to=self.tech1, title='Other Ticket')

        self.client.force_login(self.admin)
        response = self.client.get(reverse('ticket_list'))
        self.assertContains(response, t1.title)
        self.assertContains(response, t2.title)

    def test_user_cannot_update_tickets(self):
        ticket = self.create_ticket(created_by=self.user)
        other_ticket = self.create_ticket(created_by=self.other_user)

        self.client.force_login(self.user)
        response = self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {'status': Ticket.Status.RESOLVED, 'priority': Ticket.Priority.URGENT, 'assigned_to': self.tech1.pk},
        )
        self.assertEqual(response.status_code, 403)

        response_other = self.client.post(
            reverse('ticket_update', args=[other_ticket.pk]),
            {'status': Ticket.Status.CLOSED},
        )
        self.assertEqual(response_other.status_code, 404)

        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.NEW)
        self.assertIsNone(ticket.assigned_to)

    def test_technician_cannot_change_priority_or_assignee(self):
        ticket = self.create_ticket(assigned_to=self.tech1, status=Ticket.Status.NEW, priority=Ticket.Priority.LOW)

        self.client.force_login(self.tech1)
        response = self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'status': Ticket.Status.IN_PROGRESS,
                'priority': Ticket.Priority.URGENT,
                'assigned_to': self.tech2.pk,
            },
        )
        self.assertRedirects(response, reverse('ticket_detail', args=[ticket.pk]))

        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(ticket.priority, Ticket.Priority.LOW)
        self.assertEqual(ticket.assigned_to, self.tech1)

    def test_technician_cannot_update_unassigned_ticket(self):
        ticket = self.create_ticket(assigned_to=self.tech2)

        self.client.force_login(self.tech1)
        response = self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {'status': Ticket.Status.RESOLVED},
        )
        self.assertEqual(response.status_code, 404)

    def test_delete_permissions(self):
        own_new = self.create_ticket(created_by=self.user, status=Ticket.Status.NEW)
        own_progress = self.create_ticket(created_by=self.user, status=Ticket.Status.IN_PROGRESS)
        other_new = self.create_ticket(created_by=self.other_user, status=Ticket.Status.NEW)

        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse('ticket_delete', args=[own_progress.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('ticket_delete', args=[other_new.pk])).status_code, 404)
        self.assertRedirects(self.client.post(reverse('ticket_delete', args=[own_new.pk])), reverse('ticket_list'))
        self.assertFalse(Ticket.objects.filter(pk=own_new.pk).exists())

        self.client.force_login(self.admin)
        self.assertRedirects(self.client.post(reverse('ticket_delete', args=[own_progress.pk])), reverse('ticket_list'))
        self.assertFalse(Ticket.objects.filter(pk=own_progress.pk).exists())

    def test_register_cannot_escalate_role(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'newbie',
                'email': 'newbie@example.com',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
                'role': User.Role.ADMIN,
            },
        )
        self.assertRedirects(response, reverse('home'))
        created = User.objects.get(username='newbie')
        self.assertEqual(created.role, User.Role.USER)


class TicketWorkflowHistoryAndNotificationTests(HelpdeskBaseTestCase):
    def test_ticket_create_records_history_and_ignores_spoofed_fields(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('ticket_create'),
            {
                'title': 'VPN issue',
                'description': 'Cannot connect to office VPN',
                'category': self.category.pk,
                'priority': Ticket.Priority.HIGH,
                'status': Ticket.Status.CLOSED,
                'assigned_to': self.tech1.pk,
            },
        )
        ticket = Ticket.objects.get(title='VPN issue')
        self.assertRedirects(response, reverse('ticket_detail', args=[ticket.pk]))
        self.assertEqual(ticket.status, Ticket.Status.NEW)
        self.assertIsNone(ticket.assigned_to)
        self.assertEqual(ticket.created_by, self.user)

        entry = TicketHistory.objects.get(ticket=ticket)
        self.assertEqual(entry.action, 'Ticket created')
        self.assertEqual(entry.actor, self.user)

    def test_admin_update_records_status_priority_and_assignment(self):
        ticket = self.create_ticket(
            created_by=self.user,
            assigned_to=None,
            status=Ticket.Status.NEW,
            priority=Ticket.Priority.MEDIUM,
        )

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': self.tech1.pk,
                'status': Ticket.Status.IN_PROGRESS,
                'priority': Ticket.Priority.HIGH,
            },
        )
        self.assertRedirects(response, reverse('ticket_detail', args=[ticket.pk]))

        history_map = {
            h.action: (h.old_value, h.new_value, h.actor)
            for h in TicketHistory.objects.filter(ticket=ticket)
        }
        self.assertEqual(history_map['Status changed'], ('New', 'In Progress', self.admin))
        self.assertEqual(history_map['Priority changed'], ('Medium', 'High', self.admin))
        self.assertEqual(history_map['Technician assigned'], ('Not assigned', self.tech1.username, self.admin))

        self.assertTrue(Notification.objects.filter(recipient=self.user, ticket=ticket, message__icontains='In Progress').exists())
        self.assertTrue(Notification.objects.filter(recipient=self.tech1, ticket=ticket, message__icontains='assigned').exists())

        detail_response = self.client.get(reverse('ticket_detail', args=[ticket.pk]))
        self.assertContains(detail_response, 'Status changed')
        self.assertContains(detail_response, 'Technician assigned')
        self.assertContains(detail_response, 'Priority changed')

    def test_reassign_and_unassign_technician_history_and_notifications(self):
        ticket = self.create_ticket(
            created_by=self.user,
            assigned_to=self.tech1,
            status=Ticket.Status.WAITING,
            priority=Ticket.Priority.MEDIUM,
        )

        self.client.force_login(self.admin)
        # Reassign tech1 -> tech2
        self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': self.tech2.pk,
                'status': Ticket.Status.WAITING,
                'priority': Ticket.Priority.MEDIUM,
            },
        )

        self.assertEqual(TicketHistory.objects.filter(ticket=ticket).count(), 1)
        entry = TicketHistory.objects.get(ticket=ticket)
        self.assertEqual(entry.action, 'Technician changed')
        self.assertEqual(entry.old_value, self.tech1.username)
        self.assertEqual(entry.new_value, self.tech2.username)

        # Only new tech receives assignment notification
        self.assertTrue(Notification.objects.filter(recipient=self.tech2, ticket=ticket).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.tech1, ticket=ticket).exists())

        # Unassign tech2 -> None
        self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': '',
                'status': Ticket.Status.WAITING,
                'priority': Ticket.Priority.MEDIUM,
            },
        )
        unassign_entry = TicketHistory.objects.filter(ticket=ticket).order_by('-created_at', '-pk').first()
        self.assertEqual(unassign_entry.action, 'Technician unassigned')
        self.assertEqual(unassign_entry.old_value, self.tech2.username)
        self.assertEqual(unassign_entry.new_value, 'Not assigned')

    def test_save_without_changes_creates_no_history_or_notifications(self):
        ticket = self.create_ticket(
            created_by=self.user,
            assigned_to=self.tech1,
            status=Ticket.Status.WAITING,
            priority=Ticket.Priority.MEDIUM,
        )

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': self.tech1.pk,
                'status': Ticket.Status.WAITING,
                'priority': Ticket.Priority.MEDIUM,
            },
        )
        self.assertRedirects(response, reverse('ticket_detail', args=[ticket.pk]))
        self.assertEqual(TicketHistory.objects.filter(ticket=ticket).count(), 0)
        self.assertEqual(Notification.objects.filter(ticket=ticket).count(), 0)

    def test_technician_status_update_notifies_creator_and_records_history(self):
        ticket = self.create_ticket(
            created_by=self.user,
            assigned_to=self.tech1,
            status=Ticket.Status.IN_PROGRESS,
        )

        self.client.force_login(self.tech1)
        self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {'status': Ticket.Status.RESOLVED},
        )

        entry = TicketHistory.objects.get(ticket=ticket)
        self.assertEqual(entry.action, 'Status changed')
        self.assertEqual(entry.old_value, 'In Progress')
        self.assertEqual(entry.new_value, 'Resolved')
        self.assertEqual(entry.actor, self.tech1)

        self.assertEqual(Notification.objects.filter(recipient=self.user, ticket=ticket).count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.tech1, ticket=ticket).count(), 0)

    def test_self_status_update_does_not_notify_self(self):
        ticket = self.create_ticket(created_by=self.admin, status=Ticket.Status.NEW)

        self.client.force_login(self.admin)
        self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': '',
                'status': Ticket.Status.IN_PROGRESS,
                'priority': Ticket.Priority.MEDIUM,
            },
        )
        self.assertEqual(TicketHistory.objects.filter(ticket=ticket, action='Status changed').count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.admin, ticket=ticket).count(), 0)

    def test_comments_notify_other_participant_and_record_history(self):
        ticket = self.create_ticket(created_by=self.user, assigned_to=self.tech1)

        self.client.force_login(self.user)
        self.client.post(reverse('comment_create', args=[ticket.pk]), {'message': 'Hello tech'})
        self.assertTrue(Notification.objects.filter(recipient=self.tech1, ticket=ticket).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.user, ticket=ticket).exists())

        self.client.force_login(self.tech1)
        self.client.post(reverse('comment_create', args=[ticket.pk]), {'message': 'Working on it'})
        self.assertTrue(Notification.objects.filter(recipient=self.user, ticket=ticket).exists())
        self.assertEqual(Notification.objects.filter(recipient=self.tech1, ticket=ticket).count(), 1)

        self.assertEqual(TicketHistory.objects.filter(ticket=ticket, action='Comment added').count(), 2)
        comments = list(Comment.objects.filter(ticket=ticket).order_by('created_at'))
        self.assertEqual([c.message for c in comments], ['Hello tech', 'Working on it'])

    def test_comment_on_unassigned_ticket_notifies_admins(self):
        ticket = self.create_ticket(created_by=self.user, assigned_to=None)

        self.client.force_login(self.user)
        self.client.post(reverse('comment_create', args=[ticket.pk]), {'message': 'Any update?'})

        self.assertTrue(Notification.objects.filter(recipient=self.admin, ticket=ticket).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.user, ticket=ticket).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.tech1, ticket=ticket).exists())

    def test_invalid_comment_rerenders_detail_with_history(self):
        ticket = self.create_ticket(created_by=self.user)
        TicketHistory.objects.create(
            ticket=ticket,
            actor=self.user,
            action='Ticket created',
            old_value='',
            new_value='New',
        )

        self.client.force_login(self.user)
        response = self.client.post(reverse('comment_create', args=[ticket.pk]), {'message': '   '})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.')
        self.assertContains(response, 'Ticket created')

    def test_update_refreshes_updated_at(self):
        from datetime import timedelta

        ticket = self.create_ticket(created_by=self.user, status=Ticket.Status.NEW)
        old_time = ticket.updated_at - timedelta(hours=1)
        Ticket.objects.filter(pk=ticket.pk).update(updated_at=old_time)

        self.client.force_login(self.admin)
        self.client.post(
            reverse('ticket_update', args=[ticket.pk]),
            {
                'assigned_to': '',
                'status': Ticket.Status.IN_PROGRESS,
                'priority': Ticket.Priority.MEDIUM,
            },
        )
        ticket.refresh_from_db()
        self.assertGreater(ticket.updated_at, old_time)

    def test_invalid_ids_return_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('ticket_detail', args=[99999])).status_code, 404)
        self.assertEqual(self.client.get(reverse('ticket_update', args=[99999])).status_code, 404)
        self.assertEqual(self.client.get(reverse('ticket_delete', args=[99999])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse('comment_create', args=[99999]), {'message': 'Hi'}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('notification_read', args=[99999])).status_code,
            404,
        )

    def test_notification_privacy_and_read_all(self):
        ticket = self.create_ticket(created_by=self.user, assigned_to=self.tech1)
        n1 = Notification.objects.create(recipient=self.user, ticket=ticket, message='Msg 1')
        n2 = Notification.objects.create(recipient=self.user, ticket=ticket, message='Msg 2')
        n_other = Notification.objects.create(recipient=self.other_user, ticket=ticket, message='Secret')

        self.client.force_login(self.user)
        # Cannot read another user's notification
        self.assertEqual(self.client.post(reverse('notification_read', args=[n_other.pk])).status_code, 404)
        n_other.refresh_from_db()
        self.assertFalse(n_other.is_read)

        # GET not allowed on mark read endpoints
        self.assertEqual(self.client.get(reverse('notification_read', args=[n1.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse('notification_read_all')).status_code, 405)

        # Unread count appears in list & sidebar
        list_response = self.client.get(reverse('notification_list'))
        self.assertContains(list_response, '2 unread notifications')
        self.assertNotContains(list_response, 'Secret')

        # Mark one read
        self.client.post(reverse('notification_read', args=[n1.pk]))
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)

        # Mark all read
        self.client.post(reverse('notification_read_all'))
        n2.refresh_from_db()
        n_other.refresh_from_db()
        self.assertTrue(n2.is_read)
        self.assertFalse(n_other.is_read)


class DashboardAndAdminTests(HelpdeskBaseTestCase):
    def test_dashboards_render_role_specific_metrics(self):
        self.create_ticket(created_by=self.user, status=Ticket.Status.NEW, title='T1')
        self.create_ticket(created_by=self.user, assigned_to=self.tech1, status=Ticket.Status.IN_PROGRESS, title='T2')
        self.create_ticket(created_by=self.other_user, assigned_to=self.tech1, status=Ticket.Status.RESOLVED, title='T3')

        self.client.force_login(self.user)
        res_user = self.client.get(reverse('home'))
        self.assertContains(res_user, 'My Tickets')
        self.assertNotContains(res_user, 'cdn.jsdelivr.net')
        self.assertNotContains(res_user, '/admin/')

        self.client.force_login(self.tech1)
        res_tech = self.client.get(reverse('home'))
        self.assertContains(res_tech, 'Technician Dashboard')
        self.assertContains(res_tech, 'Assigned Tickets')
        self.assertNotContains(res_tech, '/admin/')

        self.client.force_login(self.admin)
        res_admin = self.client.get(reverse('home'))
        self.assertContains(res_admin, 'Admin Dashboard')
        self.assertContains(res_admin, 'Unassigned')
        self.assertContains(res_admin, 'Active Users')
        self.assertContains(res_admin, '/admin/')

    def test_ticket_list_search_filter_and_pagination(self):
        for i in range(12):
            self.create_ticket(
                created_by=self.user,
                title=f'Issue {i}',
                status=Ticket.Status.NEW if i < 11 else Ticket.Status.RESOLVED,
                priority=Ticket.Priority.URGENT if i == 0 else Ticket.Priority.MEDIUM,
            )

        self.client.force_login(self.user)
        p1 = self.client.get(reverse('ticket_list'))
        self.assertEqual(len(p1.context['page_obj']), 10)

        p2 = self.client.get(f"{reverse('ticket_list')}?page=2")
        self.assertEqual(len(p2.context['page_obj']), 2)

        filtered = self.client.get(f"{reverse('ticket_list')}?status=RESOLVED")
        self.assertEqual(filtered.context['page_obj'].paginator.count, 1)

        searched = self.client.get(f"{reverse('ticket_list')}?q=Issue+0")
        self.assertEqual(searched.context['page_obj'].paginator.count, 1)

    def test_admin_comment_search_does_not_error(self):
        superuser = User.objects.create_superuser(
            username='super_admin',
            email='super@example.com',
            password='Password123!',
            role=User.Role.ADMIN,
        )
        ticket = self.create_ticket(created_by=self.user, title='Laptop screen flicker')
        Comment.objects.create(ticket=ticket, author=self.user, message='Still flickering')

        self.client.force_login(superuser)
        response = self.client.get('/admin/tickets/comment/?q=Laptop')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Laptop screen flicker')
