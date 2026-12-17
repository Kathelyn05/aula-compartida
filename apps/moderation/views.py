from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from apps.interactions.models import Comentario, Reporte
from apps.resources.models import Recurso


def _es_moderador(user):
    return user.is_authenticated and user.es_moderador


def solo_moderador(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not _es_moderador(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return _wrapped


class ModerationDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'moderation/dashboard.html'

    def test_func(self):
        return _es_moderador(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['recursos_pendientes'] = (
            Recurso.objects
            .filter(estado=Recurso.Estado.PENDIENTE)
            .select_related(
                'asignatura',
                'asignatura__ano',
                'asignatura__ano__carrera',
                'autor',
            )
            .order_by('fecha_creacion')
        )
        context['reportes_abiertos'] = (
            Reporte.objects
            .filter(estado=Reporte.Estado.PENDIENTE)
            .select_related('recurso', 'recurso__autor', 'usuario')
            .order_by('recurso_id', '-fecha')
        )
        context['comentarios_reportados'] = (
            Comentario.objects
            .filter(activo=True)
            .select_related('usuario', 'recurso', 'recurso__autor')
            .order_by('-fecha')
        )
        return context


@login_required
@require_POST
@solo_moderador
def aprobar_recurso(request, pk):
    recurso = get_object_or_404(Recurso, pk=pk)
    recurso.estado = Recurso.Estado.APROBADO
    recurso.motivo_moderacion = ''
    recurso.save(update_fields=['estado', 'motivo_moderacion', 'fecha_actualizacion'])
    messages.success(request, f'Recurso aprobado: {recurso.titulo}')
    return redirect('moderation:dashboard')


@login_required
@require_POST
@solo_moderador
def rechazar_recurso(request, pk):
    recurso = get_object_or_404(Recurso, pk=pk)
    motivo = (request.POST.get('motivo') or '').strip() or 'No especificado'
    recurso.estado = Recurso.Estado.RECHAZADO
    recurso.motivo_moderacion = motivo
    recurso.save(update_fields=['estado', 'motivo_moderacion', 'fecha_actualizacion'])
    messages.warning(request, f'Recurso rechazado: {recurso.titulo}')
    return redirect('moderation:dashboard')


@login_required
@require_POST
@solo_moderador
def retirar_recurso(request, pk):
    recurso = get_object_or_404(Recurso, pk=pk)
    motivo = (request.POST.get('motivo') or '').strip() or 'No especificado'
    recurso.estado = Recurso.Estado.RETIRADO
    recurso.motivo_moderacion = motivo
    recurso.save(update_fields=['estado', 'motivo_moderacion', 'fecha_actualizacion'])
    messages.warning(request, f'Recurso retirado: {recurso.titulo}')
    return redirect('moderation:dashboard')


@login_required
@require_POST
@solo_moderador
def ocultar_comentario(request, pk):
    comentario = get_object_or_404(Comentario, pk=pk)
    comentario.activo = False
    comentario.save(update_fields=['activo'])
    messages.success(request, 'Comentario ocultado.')
    return redirect('moderation:dashboard')


@login_required
@require_POST
@solo_moderador
def mantener_comentario(request, pk):
    get_object_or_404(Comentario, pk=pk)
    messages.success(request, 'Comentario mantenido visible.')
    return redirect('moderation:dashboard')


@login_required
@require_POST
@solo_moderador
def resolver_reporte(request, pk):
    reporte = get_object_or_404(Reporte, pk=pk)
    reporte.estado = Reporte.Estado.RESUELTO
    reporte.save(update_fields=['estado'])
    messages.success(request, 'Reporte marcado como resuelto.')
    return redirect('moderation:dashboard')
