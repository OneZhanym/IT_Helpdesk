from django.contrib import admin

from tickets.models import Category, Ticket, Comment, TicketHistory, Notification

# Register your models here.
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):

    list_display = (
        'name', 
        'description',
        'created_at',
    )

    search_fields = ('name',)

class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0
    readonly_fields = ('created_at', 'updated_at')

@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'category',
        'created_by',
        'assigned_to',
        'status',
        'priority',
        'created_at',
    )

    list_filter = (
        'category',
        'status',
        'priority',
        'created_at',
    )

    search_fields = (
        'title',
        'description',
        'created_by__username',
        )

    readonly_fields = (
        'created_at',
        'updated_at',
    )

    inlines = [CommentInline]

@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = (
        'ticket',
        'author',
        'created_at',
    )

    search_fields = (
        'message',
        'author__username',
        'ticket__title',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
    )


@admin.register(TicketHistory)
class TicketHistoryAdmin(admin.ModelAdmin):
    list_display = (
        'ticket',
        'actor',
        'action',
        'old_value',
        'new_value',
        'created_at',
    )

    list_filter = (
        'action',
        'created_at',
    )

    search_fields = (
        'ticket__title',
        'actor__username',
        'action',
        'old_value',
        'new_value',
    )

    readonly_fields = ('created_at',)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        'recipient',
        'ticket',
        'message',
        'is_read',
        'created_at',
    )

    list_filter = (
        'is_read',
        'created_at',
    )

    search_fields = (
        'recipient__username',
        'ticket__title',
        'message',
    )

    readonly_fields = ('created_at',)