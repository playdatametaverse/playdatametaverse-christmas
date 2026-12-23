from django.urls import path

from . import views

urlpatterns = [
    path('', views.market),
    path('orders/', views.orders),
    path('orders/<uuid:request_uuid>/', views.order_detail),
]
