from django.urls import path

from .views import (
    ArchivoDownloadView,
    MisRecursosView,
    RecursoCreateView,
    RecursoDeleteView,
    RecursoDetailView,
    RecursoUpdateView,
    SolicitudCreateView,
    SolicitudDetailView,
    SolicitudListView,
    avalar_recurso,
    cerrar_solicitud,
)

app_name = 'resources'

urlpatterns = [
    path('recursos/mis-recursos/', MisRecursosView.as_view(), name='mis_recursos'),
    path('solicitudes/', SolicitudListView.as_view(), name='solicitud_list'),
    path('solicitudes/', SolicitudListView.as_view(), name='solicitudes_list'),
    path('solicitudes/', SolicitudListView.as_view(), name='solicitudes'),
    path('solicitudes/nueva/', SolicitudCreateView.as_view(), name='solicitud_create'),
    path('solicitudes/nueva/', SolicitudCreateView.as_view(), name='solicitud_nueva'),
    path('solicitudes/<int:pk>/', SolicitudDetailView.as_view(), name='solicitud_detalle'),
    path('solicitudes/<int:pk>/', SolicitudDetailView.as_view(), name='solicitud_detail'),
    path('solicitudes/<int:pk>/cerrar/', cerrar_solicitud, name='cerrar_solicitud'),
    path('solicitudes/<int:pk>/cerrar/', cerrar_solicitud, name='solicitud_cerrar'),
    path('recursos/publicar/', RecursoCreateView.as_view(), name='recurso_create'),
    path('recursos/<int:pk>/editar/', RecursoUpdateView.as_view(), name='recurso_editar'),
    path('recursos/<int:pk>/borrar/', RecursoDeleteView.as_view(), name='recurso_borrar'),
    path('recursos/<int:pk>/avalar/', avalar_recurso, name='avalar_recurso'),
    path('recursos/<int:pk>/avalar/', avalar_recurso, name='avalar'),
    path('recursos/<int:pk>/', RecursoDetailView.as_view(), name='recurso_detalle'),
    path('recursos/archivos/<int:pk>/descargar/', ArchivoDownloadView.as_view(), name='archivo_descargar'),
]
