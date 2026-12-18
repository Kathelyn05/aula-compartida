from django.urls import path

from .views import (
    ColeccionCreateView,
    ColeccionDeleteView,
    ColeccionDetailView,
    ColeccionesListView,
    ColeccionUpdateView,
    agregar_a_coleccion,
    borrar_comentario,
    comentar,
    quitar_de_coleccion,
    reportar,
    toggle_favorito,
    valorar,
)

app_name = 'interactions'

urlpatterns = [
    path('interacciones/<int:recurso_id>/valorar/', valorar, name='valorar'),
    path('interacciones/<int:recurso_id>/comentar/', comentar, name='comentar'),
    path('interacciones/comentarios/<int:comentario_id>/borrar/', borrar_comentario, name='comentario_borrar'),
    path('interacciones/<int:recurso_id>/favorito/', toggle_favorito, name='toggle_favorito'),
    path('interacciones/<int:recurso_id>/reportar/', reportar, name='reportar'),
    path('colecciones/', ColeccionesListView.as_view(), name='colecciones_list'),
    path('colecciones/', ColeccionesListView.as_view(), name='mis_colecciones'),
    path('colecciones/', ColeccionesListView.as_view(), name='colecciones'),
    path('colecciones/nueva/', ColeccionCreateView.as_view(), name='coleccion_create'),
    path('colecciones/nueva/', ColeccionCreateView.as_view(), name='coleccion_nueva'),
    path('colecciones/<int:pk>/', ColeccionDetailView.as_view(), name='coleccion_detalle'),
    path('colecciones/<int:pk>/', ColeccionDetailView.as_view(), name='coleccion_detail'),
    path('colecciones/<int:pk>/editar/', ColeccionUpdateView.as_view(), name='coleccion_editar'),
    path('colecciones/<int:pk>/editar/', ColeccionUpdateView.as_view(), name='coleccion_update'),
    path('colecciones/<int:pk>/borrar/', ColeccionDeleteView.as_view(), name='coleccion_borrar'),
    path('colecciones/<int:pk>/borrar/', ColeccionDeleteView.as_view(), name='coleccion_delete'),
    path('colecciones/<int:pk>/agregar/<int:recurso_pk>/', agregar_a_coleccion, name='agregar_a_coleccion'),
    path('colecciones/<int:pk>/quitar/<int:recurso_pk>/', quitar_de_coleccion, name='quitar_de_coleccion'),
]
