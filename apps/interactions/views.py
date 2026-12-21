from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Avg, Max, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from django_ratelimit.decorators import ratelimit

from apps.core.models import Notificacion
from apps.core.services import notificar
from apps.resources.models import Recurso
from apps.resources.views import recursos_visibles_para

from .forms import ColeccionForm, ComentarioForm, ReporteForm, ValoracionForm
from .models import Coleccion, ColeccionRecurso, Comentario, Favorito, Reporte, Valoracion


class FavoritosListView(LoginRequiredMixin, ListView):
    model = Favorito
    template_name = 'interactions/mis_favoritos.html'
    context_object_name = 'favoritos'

    def get_queryset(self):
        return (
            Favorito.objects
            .filter(
                usuario=self.request.user,
                recurso__in=recursos_visibles_para(self.request.user),
            )
            .select_related(
                'recurso',
                'recurso__asignatura',
                'recurso__asignatura__ano',
                'recurso__asignatura__ano__carrera',
                'recurso__autor',
            )
            .order_by('-fecha')
        )


class ColeccionesListView(LoginRequiredMixin, ListView):
    model = Coleccion
    template_name = 'interactions/colecciones_lista.html'
    context_object_name = 'colecciones'

    def get_queryset(self):
        return (
            Coleccion.objects
            .filter(usuario=self.request.user)
            .select_related('usuario')
            .prefetch_related('recursos')
            .order_by('-fecha')
        )


class ColeccionDetailView(DetailView):
    model = Coleccion
    template_name = 'interactions/coleccion_detalle.html'
    context_object_name = 'coleccion'

    def get_queryset(self):
        qs = Coleccion.objects.select_related('usuario')
        if self.request.user.is_authenticated:
            return qs.filter(Q(publica=True) | Q(usuario=self.request.user))
        return qs.filter(publica=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        coleccion = self.object
        elementos = list(
            ColeccionRecurso.objects
            .filter(
                coleccion=coleccion,
                recurso__in=recursos_visibles_para(self.request.user),
            )
            .select_related(
                'recurso',
                'recurso__asignatura',
                'recurso__asignatura__ano',
                'recurso__asignatura__ano__carrera',
                'recurso__autor',
            )
            .order_by('orden', 'fecha_agregado')
        )
        promedios = dict(
            Recurso.objects
            .filter(pk__in=[elemento.recurso_id for elemento in elementos])
            .annotate(promedio=Avg('valoraciones__puntuacion'))
            .values_list('pk', 'promedio')
        )
        for elemento in elementos:
            elemento.recurso.promedio = promedios.get(elemento.recurso_id)
        context['elementos'] = elementos
        context['recursos'] = [elemento.recurso for elemento in elementos]
        context['es_dueno'] = (
            self.request.user.is_authenticated
            and coleccion.usuario_id == self.request.user.pk
        )
        return context


class ColeccionCreateView(LoginRequiredMixin, CreateView):
    model = Coleccion
    form_class = ColeccionForm
    template_name = 'interactions/coleccion_form.html'

    def form_valid(self, form):
        form.instance.usuario = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, 'Colección creada correctamente.')
        return response

    def get_success_url(self):
        return reverse('interactions:coleccion_detalle', args=[self.object.pk])


class ColeccionUpdateView(LoginRequiredMixin, UpdateView):
    model = Coleccion
    form_class = ColeccionForm
    template_name = 'interactions/coleccion_form.html'

    def get_object(self, queryset=None):
        coleccion = super().get_object(queryset)
        if coleccion.usuario_id != self.request.user.pk:
            raise PermissionDenied
        return coleccion

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['es_edicion'] = True
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Colección actualizada correctamente.')
        return response

    def get_success_url(self):
        return reverse('interactions:coleccion_detalle', args=[self.object.pk])


class ColeccionDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Coleccion
    template_name = 'interactions/coleccion_confirm_delete.html'
    context_object_name = 'coleccion'
    success_url = reverse_lazy('interactions:colecciones_list')

    def test_func(self):
        return self.get_object().usuario_id == self.request.user.pk

    def form_valid(self, form):
        messages.success(self.request, 'Colección eliminada.')
        return super().form_valid(form)


def _coleccion_propia(request, pk):
    coleccion = get_object_or_404(Coleccion, pk=pk)
    if coleccion.usuario_id != request.user.pk:
        raise PermissionDenied
    return coleccion


@login_required
@require_POST
def agregar_a_coleccion(request, pk, recurso_pk):
    coleccion = _coleccion_propia(request, pk)
    recurso = _recurso_aprobado(recurso_pk)
    ultimo = (
        ColeccionRecurso.objects
        .filter(coleccion=coleccion)
        .aggregate(max_orden=Max('orden'))['max_orden']
    )
    orden = 0 if ultimo is None else ultimo + 1
    _, creado = ColeccionRecurso.objects.get_or_create(
        coleccion=coleccion,
        recurso=recurso,
        defaults={'orden': orden},
    )
    if creado:
        messages.success(request, 'Recurso añadido a la colección.')
    else:
        messages.info(request, 'El recurso ya está en esta colección.')

    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('interactions:coleccion_detalle', pk=coleccion.pk)


@login_required
@require_POST
def quitar_de_coleccion(request, pk, recurso_pk):
    coleccion = _coleccion_propia(request, pk)
    eliminados, _ = (
        ColeccionRecurso.objects
        .filter(coleccion=coleccion, recurso_id=recurso_pk)
        .delete()
    )
    if eliminados:
        messages.info(request, 'Recurso quitado de la colección.')

    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('interactions:coleccion_detalle', pk=coleccion.pk)


def _mostrar_errores(request, form, tag):
    for errores in form.errors.values():
        for error in errores:
            messages.error(request, error, extra_tags=tag)


def _recurso_aprobado(recurso_id):
    recurso = get_object_or_404(Recurso, pk=recurso_id)
    if recurso.estado != Recurso.Estado.APROBADO:
        raise PermissionDenied
    return recurso


@login_required
@require_POST
@ratelimit(key='user', rate='30/m', method='POST', block=True)
def valorar(request, recurso_id):
    recurso = _recurso_aprobado(recurso_id)
    if recurso.autor_id == request.user.pk:
        raise PermissionDenied
    form = ValoracionForm(request.POST)
    if not form.is_valid():
        _mostrar_errores(request, form, 'valoracion')
        return redirect('resources:recurso_detalle', pk=recurso_id)

    _, creada = Valoracion.objects.update_or_create(
        recurso=recurso,
        usuario=request.user,
        defaults={'puntuacion': form.cleaned_data['puntuacion']},
    )
    if creada:
        messages.success(request, 'Tu valoración se ha guardado.', extra_tags='valoracion')
    else:
        messages.success(request, 'Tu valoración se ha actualizado.', extra_tags='valoracion')
    return redirect('resources:recurso_detalle', pk=recurso_id)


@login_required
@require_POST
@ratelimit(key='user', rate='20/m', method='POST', block=True)
def comentar(request, recurso_id):
    recurso = _recurso_aprobado(recurso_id)
    form = ComentarioForm(request.POST)
    if not form.is_valid():
        _mostrar_errores(request, form, 'comentario')
        return redirect('resources:recurso_detalle', pk=recurso_id)

    Comentario.objects.create(
        recurso=recurso,
        usuario=request.user,
        texto=form.cleaned_data['texto'],
        activo=True,
    )
    if recurso.autor_id is not None and recurso.autor_id != request.user.pk:
        notificar(
            recurso.autor,
            Notificacion.Tipo.COMENTARIO_NUEVO,
            f'{request.user.nombre_visible} comentó tu recurso "{recurso.titulo}".',
            url=reverse('resources:recurso_detalle', args=[recurso.pk]),
            actor=request.user,
        )
    messages.success(request, 'Tu comentario se ha publicado.', extra_tags='comentario')
    return redirect('resources:recurso_detalle', pk=recurso_id)


@login_required
@require_POST
def borrar_comentario(request, comentario_id):
    comentario = get_object_or_404(Comentario, pk=comentario_id)
    if comentario.usuario_id != request.user.pk:
        raise PermissionDenied
    recurso_id = comentario.recurso_id
    comentario.delete()
    messages.success(request, 'Comentario eliminado.')
    return redirect('resources:recurso_detalle', pk=recurso_id)


@login_required
@require_POST
def toggle_favorito(request, recurso_id):
    recurso = _recurso_aprobado(recurso_id)
    favorito = Favorito.objects.filter(recurso=recurso, usuario=request.user).first()
    if favorito:
        favorito.delete()
        messages.info(request, 'Eliminado de favoritos.', extra_tags='favorito')
    else:
        Favorito.objects.create(recurso=recurso, usuario=request.user)
        messages.success(request, 'Añadido a favoritos.', extra_tags='favorito')

    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('resources:recurso_detalle', pk=recurso_id)


@login_required
@require_POST
@ratelimit(key='user', rate='10/m', method='POST', block=True)
def reportar(request, recurso_id):
    recurso = _recurso_aprobado(recurso_id)
    form = ReporteForm(request.POST)
    if not form.is_valid():
        _mostrar_errores(request, form, 'reporte')
        return redirect('resources:recurso_detalle', pk=recurso_id)

    motivo = form.cleaned_data['motivo']
    if Reporte.objects.filter(recurso=recurso, usuario=request.user, motivo=motivo).exists():
        messages.info(request, 'Ya reportaste este recurso', extra_tags='reporte')
        return redirect('resources:recurso_detalle', pk=recurso_id)

    try:
        with transaction.atomic():
            Reporte.objects.create(
                recurso=recurso,
                usuario=request.user,
                motivo=motivo,
                descripcion=form.cleaned_data.get('descripcion', ''),
                estado=Reporte.Estado.PENDIENTE,
            )
    except IntegrityError:
        messages.info(request, 'Ya reportaste este recurso', extra_tags='reporte')
        return redirect('resources:recurso_detalle', pk=recurso_id)
    if recurso.autor_id is not None:
        notificar(
            recurso.autor,
            Notificacion.Tipo.REPORTE_RECIBIDO,
            f'Tu recurso "{recurso.titulo}" ha recibido un reporte: '
            f'{dict(Reporte.Motivo.choices)[motivo]}.',
            url=reverse('resources:recurso_detalle', args=[recurso.pk]),
            actor=request.user,
        )
    messages.success(request, 'Tu reporte se ha enviado.', extra_tags='reporte')
    return redirect('resources:recurso_detalle', pk=recurso_id)
