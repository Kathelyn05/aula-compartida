from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Valoracion
from apps.resources.models import Recurso
from apps.users.models import User


class OrdenValoradosTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-b7@example.com',
            username='autor-b7',
            password='ClaveSegura123',
        )
        self.valorador = User.objects.create_user(
            email='valorador-b7@example.com',
            username='valorador-b7',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad B7', siglas='UB7')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera B7',
            codigo='CB7',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='Primer año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Cálculo B7',
            codigo='CAL-B7',
        )

    def crear_recurso(self, titulo, puntuacion=None):
        recurso = Recurso.objects.create(
            titulo=titulo,
            descripcion='Recurso de prueba',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        if puntuacion is not None:
            Valoracion.objects.create(
                recurso=recurso,
                usuario=self.valorador,
                puntuacion=puntuacion,
            )
        return recurso

    def test_orden_valorados_deja_sin_valoraciones_al_final(self):
        sin_valoraciones = self.crear_recurso('Cálculo sin valoraciones')
        valorado_bajo = self.crear_recurso('Cálculo valorado bajo', 2)
        valorado_alto = self.crear_recurso('Cálculo valorado alto', 5)

        response = self.client.get(
            reverse('core:search'),
            {'orden': 'valorados'},
        )

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual(
            [r.pk for r in resultados],
            [valorado_alto.pk, valorado_bajo.pk, sin_valoraciones.pk],
        )

    def test_orden_valorados_con_busqueda_deja_sin_valoraciones_al_final(self):
        sin_valoraciones = self.crear_recurso('Cálculo completo')
        valorado_bajo = self.crear_recurso('Cálculo completo', 3)
        valorado_alto = self.crear_recurso('Cálculo completo', 5)

        response = self.client.get(
            reverse('core:search'),
            {'q': 'calculo completo', 'orden': 'valorados'},
        )

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual(
            [r.pk for r in resultados],
            [valorado_alto.pk, valorado_bajo.pk, sin_valoraciones.pk],
        )
