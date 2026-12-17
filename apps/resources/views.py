from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Avg, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DeleteView, DetailView, ListView, UpdateView

from apps.academic.models import Asignatura, Carrera

from .forms import RecursoForm, calcular_hash_sha256
from .models import Archivo, Recurso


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


class RecursoCreateView(LoginRequiredMixin, View):
    template_name = 'resources/recurso_form.html'

    def _context(self, form):
        asignaturas = (
            Asignatura.objects
            .filter(activa=True)
            .select_related('ano', 'ano__carrera')
            .order_by('ano__carrera__nombre', 'ano__numero', 'nombre')
        )
        return {
            'form': form,
            'carreras': Carrera.objects.filter(activa=True).order_by('nombre'),
            'asignaturas_json': [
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
        }

    def get(self, request):
        initial = {}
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
        return render(request, self.template_name, self._context(form))

    def post(self, request):
        form = RecursoForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, self.template_name, self._context(form))

        tipo = form.cleaned_data['tipo']
        try:
            with transaction.atomic():
                recurso = Recurso.objects.create(
                    titulo=form.cleaned_data['titulo'],
                    descripcion=form.cleaned_data.get('descripcion', ''),
                    tipo=tipo,
                    asignatura=form.cleaned_data['asignatura'],
                    autor=request.user,
                    estado=Recurso.Estado.PENDIENTE,
                    url_externa=form.cleaned_data.get('url_externa', ''),
                )
                if tipo != Recurso.Tipo.VIDEOCLASE:
                    uploaded_file = form.cleaned_data['archivo']
                    hash_sha256 = form.hash_calculado or calcular_hash_sha256(uploaded_file)
                    Archivo.objects.create(
                        recurso=recurso,
                        archivo=uploaded_file,
                        nombre_original=uploaded_file.name,
                        tipo_mime=getattr(uploaded_file, 'content_type', '') or '',
                        tamano_bytes=uploaded_file.size or 0,
                        hash_sha256=hash_sha256,
                        es_vigente=True,
                    )
        except IntegrityError:
            form.add_error('archivo', 'Archivo duplicado en este recurso.')
            return render(request, self.template_name, self._context(form))

        messages.success(request, 'Recurso enviado para revisión.')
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
        if recurso.autor_id != self.request.user.pk:
            raise PermissionDenied
        self.estado_anterior = recurso.estado
        self.titulo_anterior = recurso.titulo
        self.descripcion_anterior = recurso.descripcion
        self.asignatura_anterior_id = recurso.asignatura_id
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
        tipo_anterior = self.tipo_anterior
        url_externa_anterior = self.url_externa_anterior

        archivo_cambiado = False
        with transaction.atomic():
            recurso = form.save()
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
                        tipo_mime=getattr(archivo, 'content_type', '') or '',
                        tamano_bytes=archivo.size or 0,
                        hash_sha256=hash_sha256,
                        es_vigente=True,
                    )

            campos_relevantes_cambiados = (
                titulo_anterior != recurso.titulo
                or descripcion_anterior != recurso.descripcion
                or asignatura_anterior_id != recurso.asignatura_id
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
        return self.request.user == recurso.autor

    def form_valid(self, form):
        for archivo in self.object.archivos.all():
            archivo.archivo.delete(save=False)
        messages.success(self.request, 'Recurso eliminado')
        return super().form_valid(form)


class RecursoDetailView(DetailView):
    model = Recurso
    template_name = 'resources/recurso_detail.html'
    context_object_name = 'recurso'

    def get_queryset(self):
        return (
            recursos_visibles_para(self.request.user)
            .select_related('asignatura', 'asignatura__ano', 'asignatura__ano__carrera', 'autor')
            .prefetch_related('archivos')
            .annotate(promedio=Avg('valoraciones__puntuacion'))
        )

    def get(self, request, *args, **kwargs):
        try:
            return super().get(request, *args, **kwargs)
        except Http404:
            return render(request, 'resources/recurso_no_encontrado.html', status=404)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        archivos = list(context['recurso'].archivos.all())
        context['archivo_vigente'] = next(
            (archivo for archivo in archivos if archivo.es_vigente),
            None,
        )
        context['archivos_anteriores'] = sorted(
            (archivo for archivo in archivos if not archivo.es_vigente),
            key=lambda archivo: (archivo.fecha_subida, archivo.pk),
            reverse=True,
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
