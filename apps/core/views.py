from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import Avg, F, Func, Value
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from django.views.defaults import permission_denied
from django.views.generic import ListView, TemplateView
from django_ratelimit.exceptions import Ratelimited

from apps.academic.models import AnoAcademico, Asignatura, Carrera
from apps.resources.models import Etiqueta, Recurso

from .models import Notificacion


def healthz(request):
    return JsonResponse({'status': 'ok'})


def error_403(request, exception):
    if isinstance(exception, Ratelimited):
        return JsonResponse(
            {'detail': 'Demasiadas solicitudes. Inténtalo de nuevo más tarde.'},
            status=429,
        )
    return permission_denied(request, exception)


def _unaccent(expression):
    return Func(expression, function='unaccent')


class HomeView(TemplateView):
    template_name = 'home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        ctx['recursos_recientes'] = (
            Recurso.objects
            .filter(estado=Recurso.Estado.APROBADO)
            .select_related('asignatura', 'asignatura__ano', 'asignatura__ano__carrera', 'autor')
            .annotate(promedio=Avg('valoraciones__puntuacion'))
            .order_by('-fecha_creacion')[:6]
        )

        ctx['recursos_avalados'] = (
            Recurso.objects
            .filter(estado=Recurso.Estado.APROBADO, avalado_por__isnull=False)
            .select_related(
                'asignatura',
                'asignatura__ano',
                'asignatura__ano__carrera',
                'autor',
                'avalado_por',
            )
            .annotate(promedio=Avg('valoraciones__puntuacion'))
            .order_by('-fecha_avalado', '-fecha_creacion')[:6]
        )

        ctx['carreras'] = (
            Carrera.objects
            .filter(activa=True)
            .select_related('universidad')
            .order_by('nombre')[:8]
        )

        return ctx


class NotificacionesListView(LoginRequiredMixin, ListView):
    model = Notificacion
    template_name = 'notificaciones/lista.html'
    context_object_name = 'notificaciones'

    def get_queryset(self):
        return Notificacion.objects.filter(usuario=self.request.user)


@login_required
@require_POST
def notificaciones_leer(request):
    actualizadas = Notificacion.objects.filter(
        usuario=request.user,
        leida=False,
    ).update(leida=True)
    if actualizadas:
        messages.success(request, 'Notificaciones marcadas como leídas.')
    return redirect('core:notificaciones_list')


class RecursoListView(ListView):
    model = Recurso
    template_name = 'search.html'
    context_object_name = 'recursos'
    paginate_by = 12

    def get_queryset(self):
        qs = (
            Recurso.objects
            .filter(estado=Recurso.Estado.APROBADO)
            .select_related('asignatura', 'asignatura__ano', 'asignatura__ano__carrera', 'autor')
            .annotate(promedio=Avg('valoraciones__puntuacion'))
        )

        carrera_id = self.request.GET.get('carrera', '').strip()
        if carrera_id.isdigit():
            qs = qs.filter(asignatura__ano__carrera_id=carrera_id)

        ano_id = self.request.GET.get('ano', '').strip()
        if ano_id.isdigit():
            qs = qs.filter(asignatura__ano_id=ano_id)

        asignatura_id = self.request.GET.get('asignatura', '').strip()
        if asignatura_id.isdigit():
            qs = qs.filter(asignatura_id=asignatura_id)

        tipo = self.request.GET.get('tipo', '').strip()
        if tipo in dict(Recurso.Tipo.choices):
            qs = qs.filter(tipo=tipo)

        etiqueta = self.request.GET.get('etiqueta', '').strip()
        if etiqueta:
            qs = qs.filter(etiquetas__slug=etiqueta)

        curso = self.request.GET.get('curso', '').strip()
        if curso:
            qs = qs.filter(curso_academico=curso)

        avalados = self.request.GET.get('avalados', '').strip()
        if avalados == '1':
            qs = qs.filter(avalado_por__isnull=False)

        orden = self.request.GET.get('orden', 'recientes')
        q = self.request.GET.get('q', '').strip()
        if q:
            vector = (
                SearchVector(_unaccent(F('titulo')), config='spanish', weight='A')
                + SearchVector(_unaccent(F('descripcion')), config='spanish', weight='B')
                + SearchVector(
                    _unaccent(F('asignatura__nombre')),
                    config='spanish',
                    weight='C',
                )
            )
            search_query = SearchQuery(_unaccent(Value(q)), config='spanish')
            qs = (
                qs.annotate(search=vector, rank=SearchRank(vector, search_query))
                .filter(search=search_query)
            )
            if orden == 'antiguos':
                return qs.order_by('-rank', 'fecha_creacion')
            if orden == 'valorados':
                return qs.order_by(
                    '-rank',
                    F('promedio').desc(nulls_last=True),
                    '-fecha_creacion',
                )
            if orden == 'descargados':
                return qs.order_by('-rank', '-contador_descargas', '-fecha_creacion')
            return qs.order_by('-rank', '-fecha_creacion')

        if orden == 'antiguos':
            qs = qs.order_by('fecha_creacion')
        elif orden == 'valorados':
            qs = qs.order_by(
                F('promedio').desc(nulls_last=True),
                '-fecha_creacion',
            )
        elif orden == 'descargados':
            qs = qs.order_by('-contador_descargas', '-fecha_creacion')
        else:
            qs = qs.order_by('-fecha_creacion')

        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['carreras'] = Carrera.objects.filter(activa=True)
        ctx['anos'] = AnoAcademico.objects.select_related('carrera').order_by('carrera__nombre', 'numero')
        ctx['asignaturas'] = Asignatura.objects.filter(activa=True).select_related('ano', 'ano__carrera')
        ctx['tipos'] = Recurso.Tipo.choices
        ctx['etiquetas'] = Etiqueta.objects.all()
        ctx['cursos'] = (
            Recurso.objects
            .filter(estado=Recurso.Estado.APROBADO)
            .exclude(curso_academico='')
            .values_list('curso_academico', flat=True)
            .distinct()
            .order_by('-curso_academico')
        )
        ctx['filtros'] = {
            'q': self.request.GET.get('q', ''),
            'carrera': self.request.GET.get('carrera', ''),
            'ano': self.request.GET.get('ano', ''),
            'asignatura': self.request.GET.get('asignatura', ''),
            'tipo': self.request.GET.get('tipo', ''),
            'etiqueta': self.request.GET.get('etiqueta', ''),
            'curso': self.request.GET.get('curso', ''),
            'avalados': self.request.GET.get('avalados', ''),
            'orden': self.request.GET.get('orden', 'recientes'),
        }
        return ctx
