from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('tickets/', views.ticket_list, name='ticket_list'),
    path('tickets/create/', views.ticket_create, name='ticket_create'),
    path('tickets/<int:pk>/', views.ticket_detail, name='ticket_detail'),
    path('tickets/<int:pk>/edit/', views.ticket_update, name='ticket_update'),
    path('tickets/<int:pk>/delete/', views.ticket_delete, name='ticket_delete'),
    path('tickets/<int:pk>/comments/create/', views.comment_create, name='comment_create'),
    path('notifications/', views.notification_list, name='notification_list'),
    path('notifications/read-all/', views.notification_read_all, name='notification_read_all'),
    path('notifications/<int:pk>/read/', views.notification_read, name='notification_read'),
]
