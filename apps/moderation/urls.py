from django.urls import path

from .views import (
    EstadisticasView,
    ModerationDashboardView,
    aprobar_recurso,
    mantener_comentario,
    ocultar_comentario,
    rechazar_recurso,
    resolver_reporte,
    retirar_recurso,
)

app_name = 'moderation'

urlpatterns = [
    path('', ModerationDashboardView.as_view(), name='dashboard'),
    path('estadisticas/', EstadisticasView.as_view(), name='estadisticas'),
    path('recurso/<int:pk>/aprobar/', aprobar_recurso, name='aprobar'),
    path('recurso/<int:pk>/rechazar/', rechazar_recurso, name='rechazar'),
    path('recurso/<int:pk>/retirar/', retirar_recurso, name='retirar'),
    path('comentario/<int:pk>/ocultar/', ocultar_comentario, name='ocultar_comentario'),
    path('comentario/<int:pk>/mantener/', mantener_comentario, name='mantener_comentario'),
    path('reporte/<int:pk>/resolver/', resolver_reporte, name='resolver_reporte'),
]
