from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Favorito, Valoracion
from apps.resources.models import Recurso
from apps.users.models import User


class RecursoDetailInteraccionesTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-b10@example.com',
            username='autor-b10',
            password='ClaveSegura123',
        )
        self.usuario = User.objects.create_user(
            email='usuario-b10@example.com',
            username='usuario-b10',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-b10@example.com',
            username='otro-b10',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad B10', siglas='UB10')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera B10',
            codigo='CB10',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='Primer año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura B10',
            codigo='AB10',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso B10',
            descripcion='Recurso para probar interacciones sin N+1',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        Valoracion.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            puntuacion=5,
        )
        Valoracion.objects.create(
            recurso=self.recurso,
            usuario=self.otro,
            puntuacion=4,
        )
        Favorito.objects.create(recurso=self.recurso, usuario=self.usuario)
        Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.otro,
            texto='Comentario visible',
            activo=True,
        )
        Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.otro,
            texto='Comentario oculto',
            activo=False,
        )

    def test_detalle_calcula_interacciones_una_sola_vez(self):
        self.client.force_login(self.usuario)
        url = reverse('resources:recurso_detalle', args=[self.recurso.pk])

        with CaptureQueriesContext(connection) as consultas:
            response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertAlmostEqual(response.context['promedio_valoracion'], 4.5)
        self.assertEqual(response.context['total_valoraciones'], 2)
        self.assertTrue(response.context['usuario_ha_valorado'])
        self.assertEqual(response.context['valoracion_usuario'].puntuacion, 5)
        self.assertTrue(response.context['usuario_ha_favorito'])
        self.assertIsNotNone(response.context['valoracion_form'])
        self.assertIsNotNone(response.context['comentario_form'])
        self.assertIsNotNone(response.context['reporte_form'])
        self.assertEqual(
            [c.texto for c in response.context['comentarios']],
            ['Comentario visible'],
        )

        sqls = [consulta['sql'] for consulta in consultas.captured_queries]
        self.assertEqual(
            sum('FROM "interactions_valoracion"' in sql for sql in sqls),
            1,
        )
        self.assertEqual(
            sum('FROM "interactions_favorito"' in sql for sql in sqls),
            1,
        )
        self.assertEqual(
            sum('FROM "interactions_comentario"' in sql for sql in sqls),
            1,
        )

    def test_detalle_anonimo_no_consulta_interacciones_del_usuario(self):
        url = reverse('resources:recurso_detalle', args=[self.recurso.pk])

        with CaptureQueriesContext(connection) as consultas:
            response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['valoracion_usuario'])
        self.assertFalse(response.context['usuario_ha_valorado'])
        self.assertFalse(response.context['usuario_ha_favorito'])
        sqls = [consulta['sql'] for consulta in consultas.captured_queries]
        self.assertFalse(
            any('FROM "interactions_favorito"' in sql for sql in sqls)
        )
