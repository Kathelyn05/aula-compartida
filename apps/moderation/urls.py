from django.urls import path

from .views import (
    ModerationDashboardView,
    aprobar_recurso,
    ocultar_comentario,
    rechazar_recurso,
    resolver_reporte,
    retirar_recurso,
)

app_name = 'moderation'

urlpatterns = [
    path('', ModerationDashboardView.as_view(), name='dashboard'),
    path('recurso/<int:pk>/aprobar/', aprobar_recurso, name='aprobar'),
    path('recurso/<int:pk>/rechazar/', rechazar_recurso, name='rechazar'),
    path('recurso/<int:pk>/retirar/', retirar_recurso, name='retirar'),
    path('comentario/<int:pk>/ocultar/', ocultar_comentario, name='ocultar_comentario'),
    path('reporte/<int:pk>/resolver/', resolver_reporte, name='resolver_reporte'),
]
