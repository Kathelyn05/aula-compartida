import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from django_ratelimit.decorators import ratelimit

from apps.academic.models import Asignatura, Carrera
from apps.interactions.forms import ComentarioForm, ReporteForm, ValoracionForm
from apps.interactions.models import Comentario, Favorito, Valoracion

from .forms import RecursoForm, SolicitudForm, calcular_hash_sha256
from .models import Archivo, Recurso, Solicitud


def _puede_gestionar_recurso(user, recurso):
    if not user.is_authenticated:
        return False
    if recurso.autor_id is None:
        return user.es_moderador
    return recurso.autor_id == user.pk


def recursos_visibles_para(user):
    if user.is_authenticated and user.es_moderador:
        return Recurso.objects.all()
    if user.is_authenticated:
        return Recurso.objects.filter(
            Q(estado=Recurso.Estado.APROBADO) | Q(autor=user)
        )
    return Recurso.objects.filter(estado=Recurso.Estado.APROBADO)


class RecursoEditForm(RecursoForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['archivo'].required = False
        self.fields['archivo'].help_text = 'Deja vacío para mantener el archivo actual.'

    def clean_archivo(self):
        archivo = self.cleaned_data.get('archivo')
        if not archivo:
            return None
        return super().clean_archivo()


class SolicitudListView(ListView):
    model = Solicitud
    template_name = 'resources/solicitudes_lista.html'
    context_object_name = 'solicitudes'
    paginate_by = 12

    def get_queryset(self):
        qs = (
            Solicitud.objects
            .filter(estado=Solicitud.Estado.ABIERTA)
            .select_related(
                'asignatura',
                'asignatura__ano',
                'asignatura__ano__carrera',
                'usuario',
            )
            .order_by('-fecha')
        )
        asignatura_id = self.request.GET.get('asignatura', '').strip()
        if asignatura_id.isdigit():
            qs = qs.filter(asignatura_id=asignatura_id)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['asignaturas'] = (
            Asignatura.objects
            .filter(activa=True)
            .select_related('ano', 'ano__carrera')
            .order_by('ano__carrera__nombre', 'ano__numero', 'nombre')
        )
        context['filtros'] = {
            'asignatura': self.request.GET.get('asignatura', ''),
        }
        return context


class SolicitudCreateView(LoginRequiredMixin, CreateView):
    model = Solicitud
    form_class = SolicitudForm
    template_name = 'resources/solicitud_form.html'

    def form_valid(self, form):
        form.instance.usuario = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('resources:solicitud_detalle', args=[self.object.pk])


class SolicitudDetailView(DetailView):
    model = Solicitud
    template_name = 'resources/solicitud_detalle.html'
    context_object_name = 'solicitud'

    def get_queryset(self):
        return (
            Solicitud.objects
            .select_related(
                'asignatura',
                'asignatura__ano',
                'asignatura__ano__carrera',
                'usuario',
                'recurso_respuesta',
                'recurso_respuesta__autor',
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['es_autor'] = (
            self.request.user.is_authenticated
            and self.object.usuario_id == self.request.user.pk
        )
        return context


class MisRecursosView(LoginRequiredMixin, ListView):
    model = Recurso
    template_name = 'resources/mis_recursos.html'
    context_object_name = 'recursos'

    def get_queryset(self):
        return (
            Recurso.objects
            .filter(autor=self.request.user)
            .select_related('asignatura', 'asignatura__ano', 'asignatura__ano__carrera')
            .order_by('-fecha_creacion')
        )


@method_decorator(
    ratelimit(key='user', rate='10/m', method='POST', block=True),
    name='post',
)
class RecursoCreateView(LoginRequiredMixin, View):
    template_name = 'resources/recurso_form.html'

    def _obtener_solicitud(self, request):
        solicitud_id = (
            request.POST.get('solicitud')
            or request.GET.get('solicitud')
            or ''
        ).strip()
        if not solicitud_id.isdigit():
            return None
        return (
            Solicitud.objects
            .filter(pk=solicitud_id)
            .select_related('asignatura', 'asignatura__ano', 'asignatura__ano__carrera')
            .first()
        )

    def _context(self, form, solicitud=None):
        asignaturas = (
            Asignatura.objects
            .filter(activa=True)
            .select_related('ano', 'ano__carrera')
            .order_by('ano__carrera__nombre', 'ano__numero', 'nombre')
        )
        return {
            'form': form,
            'solicitud': solicitud,
            'carreras': Carrera.objects.filter(activa=True).order_by('nombre'),
            'asignaturas_json': json.dumps(
                [
                    {
                        'id': a.pk,
                        'nombre': a.nombre,
                        'carrera_id': a.ano.carrera_id,
                        'carrera_nombre': a.ano.carrera.nombre,
                        'ano_id': a.ano_id,
                        'ano_numero': a.ano.numero,
                    }
                    for a in asignaturas
                ],
                ensure_ascii=False,
            ),
        }

    def get(self, request):
        solicitud = self._obtener_solicitud(request)
        if solicitud is not None and solicitud.estado != Solicitud.Estado.ABIERTA:
            messages.warning(request, 'Esta solicitud ya no está abierta.')
            return redirect('resources:solicitud_detalle', pk=solicitud.pk)
        initial = {}
        if solicitud is not None:
            initial['asignatura'] = solicitud.asignatura_id
            initial['carrera'] = str(solicitud.asignatura.ano.carrera_id)
        else:
            asignatura_id = request.GET.get('asignatura', '').strip()
            if asignatura_id.isdigit():
                asignatura = (
                    Asignatura.objects
                    .filter(pk=asignatura_id, activa=True)
                    .select_related('ano')
                    .first()
                )
                if asignatura:
                    initial['asignatura'] = asignatura.pk
                    initial['carrera'] = str(asignatura.ano.carrera_id)
        form = RecursoForm(initial=initial)
        return render(request, self.template_name, self._context(form, solicitud))

    def post(self, request):
        solicitud = self._obtener_solicitud(request)
        if solicitud is not None and solicitud.estado != Solicitud.Estado.ABIERTA:
            messages.warning(request, 'Esta solicitud ya no está abierta.')
            return redirect('resources:solicitud_detalle', pk=solicitud.pk)
        form = RecursoForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, self.template_name, self._context(form, solicitud))

        tipo = form.cleaned_data['tipo']
        try:
            with transaction.atomic():
                recurso = Recurso.objects.create(
                    titulo=form.cleaned_data['titulo'],
                    descripcion=form.cleaned_data.get('descripcion', ''),
                    tipo=tipo,
                    asignatura=form.cleaned_data['asignatura'],
                    curso_academico=form.cleaned_data.get('curso_academico', ''),
                    autor=request.user,
                    estado=Recurso.Estado.PENDIENTE,
                    url_externa=form.cleaned_data.get('url_externa', ''),
                )
                recurso.etiquetas.set(form.cleaned_data.get('etiquetas', []))
                if tipo != Recurso.Tipo.VIDEOCLASE:
                    uploaded_file = form.cleaned_data['archivo']
                    hash_sha256 = form.hash_calculado or calcular_hash_sha256(uploaded_file)
                    Archivo.objects.create(
                        recurso=recurso,
                        archivo=uploaded_file,
                        nombre_original=uploaded_file.name,
                        tipo_mime=form.tipo_mime_detectado or 'application/octet-stream',
                        tamano_bytes=uploaded_file.size or 0,
                        hash_sha256=hash_sha256,
                        es_vigente=True,
                    )
                if solicitud is not None:
                    solicitud.recurso_respuesta = recurso
                    solicitud.estado = Solicitud.Estado.RESUELTA
                    solicitud.save(update_fields=['recurso_respuesta', 'estado'])
        except IntegrityError:
            form.add_error('archivo', 'Archivo duplicado en este recurso.')
            return render(request, self.template_name, self._context(form, solicitud))

        messages.success(request, 'Recurso enviado para revisión.')
        if solicitud is not None:
            messages.info(
                request,
                f'La solicitud "{solicitud.titulo}" se ha marcado como resuelta.',
            )
        if form.duplicado_confirmado:
            messages.warning(
                request,
                'Publicaste un archivo idéntico a uno que ya existe en el sistema.',
            )
        return redirect('resources:mis_recursos')


class RecursoUpdateView(LoginRequiredMixin, UpdateView):
    model = Recurso
    form_class = RecursoEditForm
    template_name = 'resources/recurso_editar.html'

    def get_object(self, queryset=None):
        recurso = super().get_object(queryset)
        if not _puede_gestionar_recurso(self.request.user, recurso):
            raise PermissionDenied
        self.estado_anterior = recurso.estado
        self.titulo_anterior = recurso.titulo
        self.descripcion_anterior = recurso.descripcion
        self.asignatura_anterior_id = recurso.asignatura_id
        self.curso_academico_anterior = recurso.curso_academico
        self.etiquetas_anteriores = set(
            recurso.etiquetas.values_list('pk', flat=True)
        )
        self.tipo_anterior = recurso.tipo
        self.url_externa_anterior = recurso.url_externa
        return recurso

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['archivo_vigente'] = self.object.archivos.filter(
            es_vigente=True
        ).first()
        context['versiones_anteriores'] = self.object.archivos.filter(
            es_vigente=False
        ).order_by('-fecha_subida', '-pk')
        return context

    def form_valid(self, form):
        archivo = form.cleaned_data.get('archivo')
        estado_anterior = self.estado_anterior
        titulo_anterior = self.titulo_anterior
        descripcion_anterior = self.descripcion_anterior
        asignatura_anterior_id = self.asignatura_anterior_id
        curso_academico_anterior = self.curso_academico_anterior
        etiquetas_anteriores = self.etiquetas_anteriores
        tipo_anterior = self.tipo_anterior
        url_externa_anterior = self.url_externa_anterior

        archivo_cambiado = False
        with transaction.atomic():
            recurso = form.save()
            recurso.etiquetas.set(form.cleaned_data.get('etiquetas', []))
            etiquetas_actuales = set(
                recurso.etiquetas.values_list('pk', flat=True)
            )
            if archivo:
                hash_sha256 = form.hash_calculado or calcular_hash_sha256(archivo)
                archivo_anterior = recurso.archivos.filter(es_vigente=True).first()
                archivo_cambiado = (
                    archivo_anterior is None
                    or archivo_anterior.hash_sha256 != hash_sha256
                )
                if archivo_cambiado:
                    recurso.archivos.filter(es_vigente=True).update(
                        es_vigente=False
                    )
                    Archivo.objects.create(
                        recurso=recurso,
                        archivo=archivo,
                        nombre_original=archivo.name,
                        tipo_mime=form.tipo_mime_detectado or 'application/octet-stream',
                        tamano_bytes=archivo.size or 0,
                        hash_sha256=hash_sha256,
                        es_vigente=True,
                    )

            campos_relevantes_cambiados = (
                titulo_anterior != recurso.titulo
                or descripcion_anterior != recurso.descripcion
                or asignatura_anterior_id != recurso.asignatura_id
                or curso_academico_anterior != recurso.curso_academico
                or etiquetas_anteriores != etiquetas_actuales
                or tipo_anterior != recurso.tipo
                or url_externa_anterior != recurso.url_externa
            )
            debe_revisarse = (
                estado_anterior in (Recurso.Estado.RECHAZADO, Recurso.Estado.RETIRADO)
                or (
                    estado_anterior == Recurso.Estado.APROBADO
                    and (campos_relevantes_cambiados or archivo_cambiado)
                )
            )
            if debe_revisarse:
                recurso.estado = Recurso.Estado.PENDIENTE
                recurso.motivo_moderacion = ''
                recurso.avalado_por = None
                recurso.fecha_avalado = None
                recurso.save()

        if debe_revisarse:
            messages.info(
                self.request,
                'El recurso se ha enviado de nuevo a revisión.',
            )
        if archivo_cambiado:
            messages.success(
                self.request,
                'Recurso actualizado. Se guardó una nueva versión del archivo.',
            )
        else:
            messages.success(self.request, 'Recurso actualizado correctamente')
        return redirect('resources:recurso_detalle', pk=recurso.pk)


class RecursoDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Recurso
    template_name = 'resources/recurso_confirm_delete.html'
    success_url = reverse_lazy('resources:mis_recursos')

    def test_func(self):
        recurso = self.get_object()
        return _puede_gestionar_recurso(self.request.user, recurso)

    def form_valid(self, form):
        messages.success(self.request, 'Recurso eliminado')
        return super().form_valid(form)


class RecursoDetailView(DetailView):
    model = Recurso
    template_name = 'resources/recurso_detail.html'
    context_object_name = 'recurso'

    def get_queryset(self):
        return (
            recursos_visibles_para(self.request.user)
            .select_related(
                'asignatura',
                'asignatura__ano',
                'asignatura__ano__carrera',
                'autor',
                'avalado_por',
            )
            .prefetch_related('archivos', 'etiquetas')
            .annotate(
                promedio=Avg('valoraciones__puntuacion'),
                total_valoraciones=Count('valoraciones'),
            )
        )

    def get(self, request, *args, **kwargs):
        try:
            return super().get(request, *args, **kwargs)
        except Http404:
            return render(request, 'resources/recurso_no_encontrado.html', status=404)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        recurso = context['recurso']
        usuario = self.request.user
        archivos = list(recurso.archivos.all())
        context['archivo_vigente'] = next(
            (archivo for archivo in archivos if archivo.es_vigente),
            None,
        )
        context['archivos_anteriores'] = sorted(
            (archivo for archivo in archivos if not archivo.es_vigente),
            key=lambda archivo: (archivo.fecha_subida, archivo.pk),
            reverse=True,
        )
        context['colecciones_usuario'] = (
            usuario.colecciones.all()
            if usuario.is_authenticated
            else []
        )
        context['promedio_valoracion'] = recurso.promedio
        context['total_valoraciones'] = recurso.total_valoraciones

        if usuario.is_authenticated:
            valoracion_usuario = (
                Valoracion.objects
                .filter(recurso=recurso, usuario=usuario)
                .first()
            )
            context['valoracion_usuario'] = valoracion_usuario
            context['usuario_ha_valorado'] = valoracion_usuario is not None
            context['usuario_ha_favorito'] = Favorito.objects.filter(
                recurso=recurso,
                usuario=usuario,
            ).exists()
            context['valoracion_form'] = ValoracionForm(
                initial={
                    'puntuacion': (
                        valoracion_usuario.puntuacion
                        if valoracion_usuario is not None
                        else None
                    )
                }
            )
            context['comentario_form'] = ComentarioForm()
            context['reporte_form'] = ReporteForm()
        else:
            context['valoracion_usuario'] = None
            context['usuario_ha_valorado'] = False
            context['usuario_ha_favorito'] = False
            context['valoracion_form'] = None
            context['comentario_form'] = None
            context['reporte_form'] = None

        context['comentarios'] = list(
            Comentario.objects
            .filter(recurso=recurso, activo=True)
            .select_related('usuario')
            .order_by('-fecha')
        )
        return context


class ArchivoDownloadView(View):
    def get(self, request, pk):
        archivo = get_object_or_404(Archivo.objects.select_related('recurso'), pk=pk)
        if not recursos_visibles_para(request.user).filter(pk=archivo.recurso_id).exists():
            raise Http404

        if not archivo.es_vigente:
            puede_ver_versiones = (
                request.user.is_authenticated
                and (
                    request.user.pk == archivo.recurso.autor_id
                    or request.user.es_moderador
                )
            )
            if not puede_ver_versiones:
                raise Http404

        try:
            contenido = archivo.archivo.open('rb')
        except (FileNotFoundError, OSError):
            raise Http404

        Recurso.objects.filter(pk=archivo.recurso_id).update(
            contador_descargas=F('contador_descargas') + 1
        )

        return FileResponse(
            contenido,
            as_attachment=True,
            filename=archivo.nombre_original or archivo.archivo.name.split('/')[-1],
            content_type=archivo.tipo_mime or 'application/octet-stream',
        )


@login_required
@require_POST
def cerrar_solicitud(request, pk):
    solicitud = get_object_or_404(Solicitud, pk=pk)
    if solicitud.usuario_id != request.user.pk:
        raise PermissionDenied
    solicitud.estado = Solicitud.Estado.CERRADA
    solicitud.save(update_fields=['estado'])
    messages.success(request, 'Solicitud cerrada.')
    return redirect('resources:solicitud_detalle', pk=solicitud.pk)


@login_required
@require_POST
def avalar_recurso(request, pk):
    if not request.user.es_profesor:
        raise PermissionDenied

    recurso = get_object_or_404(Recurso, pk=pk)
    if recurso.estado != Recurso.Estado.APROBADO:
        raise PermissionDenied
    if recurso.autor_id == request.user.pk:
        raise PermissionDenied
    if recurso.avalado_por_id is None:
        recurso.avalado_por = request.user
        recurso.fecha_avalado = timezone.now()
        recurso.save(update_fields=['avalado_por', 'fecha_avalado', 'fecha_actualizacion'])

    return redirect('resources:recurso_detalle', pk=recurso.pk)
