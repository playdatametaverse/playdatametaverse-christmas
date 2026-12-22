from django.urls import path

from . import views

app_name = 'points'
urlpatterns = [
    path('', views.balance, name='balance'),
    path('check/', views.check, name='check'),
    path('history/', views.history, name='history'),
    path('spends/', views.spends, name='spends'),
    path('spends/<uuid:request_uuid>/', views.spend_detail, name='spend-detail'),
]
