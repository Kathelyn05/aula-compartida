from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from apps.academic.models import Asignatura
from apps.core.models import Notificacion
from apps.core.services import notificar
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


class EstadisticasView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = 'moderation/estadisticas.html'

    def test_func(self):
        return _es_moderador(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        User = get_user_model()
        recursos = Recurso.objects.all()

        context['total_recursos'] = recursos.count()
        context['total_aprobados'] = recursos.filter(
            estado=Recurso.Estado.APROBADO
        ).count()
        context['total_pendientes'] = recursos.filter(
            estado=Recurso.Estado.PENDIENTE
        ).count()
        context['total_rechazados'] = recursos.filter(
            estado=Recurso.Estado.RECHAZADO
        ).count()
        context['total_retirados'] = recursos.filter(
            estado=Recurso.Estado.RETIRADO
        ).count()

        context['total_usuarios'] = User.objects.count()
        context['usuarios_activos'] = User.objects.filter(is_active=True).count()
        context['total_descargas'] = (
            recursos.aggregate(total=Sum('contador_descargas'))['total'] or 0
        )

        context['top_recursos'] = (
            recursos
            .filter(estado=Recurso.Estado.APROBADO)
            .select_related('asignatura', 'autor')
            .order_by('-contador_descargas', '-fecha_creacion')[:10]
        )

        context['asignaturas_vacias'] = (
            Asignatura.objects
            .filter(activa=True, recursos__isnull=True)
            .select_related('ano', 'ano__carrera')
            .order_by('ano__carrera__nombre', 'ano__numero', 'nombre')[:20]
        )

        motivos = dict(Reporte.Motivo.choices)
        reportes_qs = list(
            Reporte.objects
            .values('motivo')
            .annotate(total=Count('id'))
            .order_by('-total', 'motivo')
        )
        total_reportes = sum(item['total'] for item in reportes_qs)
        reportes_por_motivo = []
        for item in reportes_qs:
            item['etiqueta'] = motivos.get(item['motivo'], item['motivo'])
            item['porcentaje'] = (
                round(item['total'] * 100 / total_reportes)
                if total_reportes else 0
            )
            reportes_por_motivo.append(item)
        context['reportes_por_motivo'] = reportes_por_motivo
        context['total_reportes'] = total_reportes

        tipos = dict(Recurso.Tipo.choices)
        recursos_por_tipo = []
        for item in (
            Recurso.objects
            .values('tipo')
            .annotate(total=Count('id'))
            .order_by('-total', 'tipo')
        ):
            item['etiqueta'] = tipos.get(item['tipo'], item['tipo'])
            recursos_por_tipo.append(item)
        context['recursos_por_tipo'] = recursos_por_tipo

        return context


@login_required
@require_POST
@solo_moderador
def aprobar_recurso(request, pk):
    recurso = get_object_or_404(Recurso, pk=pk)
    recurso.estado = Recurso.Estado.APROBADO
    recurso.motivo_moderacion = ''
    recurso.save(update_fields=['estado', 'motivo_moderacion', 'fecha_actualizacion'])
    if recurso.autor_id is not None:
        notificar(
            recurso.autor,
            Notificacion.Tipo.RECURSO_APROBADO,
            f'Tu recurso "{recurso.titulo}" ha sido aprobado.',
            url=reverse('resources:recurso_detalle', args=[recurso.pk]),
            actor=request.user,
        )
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
    if recurso.autor_id is not None:
        notificar(
            recurso.autor,
            Notificacion.Tipo.RECURSO_RECHAZADO,
            f'Tu recurso "{recurso.titulo}" ha sido rechazado. Motivo: {motivo}',
            url=reverse('resources:recurso_detalle', args=[recurso.pk]),
            actor=request.user,
        )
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
    if recurso.autor_id is not None:
        notificar(
            recurso.autor,
            Notificacion.Tipo.RECURSO_RETIRADO,
            f'Tu recurso "{recurso.titulo}" ha sido retirado. Motivo: {motivo}',
            url=reverse('resources:recurso_detalle', args=[recurso.pk]),
            actor=request.user,
        )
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
