from django.urls import path

from .views import (
    HomeView,
    NotificacionesListView,
    RecursoListView,
    healthz,
    notificaciones_leer,
)


app_name = 'core'

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('healthz/', healthz, name='healthz'),
    path('buscar/', RecursoListView.as_view(), name='search'),
    path('notificaciones/', NotificacionesListView.as_view(), name='notificaciones_list'),
    path('notificaciones/leer/', notificaciones_leer, name='notificaciones_leer'),
]
