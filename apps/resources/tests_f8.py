from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Recurso, Solicitud
from apps.users.models import User


class SolicitudesMaterialTests(TestCase):
    def setUp(self):
        self.solicitante = User.objects.create_user(
            email='solicitante-f8@example.com',
            username='solicitante-f8',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-f8@example.com',
            username='otro-f8',
            password='ClaveSegura123',
        )
        self.universidad = Universidad.objects.create(nombre='Universidad F8', siglas='UF8')
        self.carrera = Carrera.objects.create(
            universidad=self.universidad,
            nombre='Carrera F8',
            codigo='CF8',
        )
        self.ano = AnoAcademico.objects.create(carrera=self.carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=self.ano,
            nombre='Asignatura F8',
            codigo='ASF8',
        )
        self.otra_asignatura = Asignatura.objects.create(
            ano=self.ano,
            nombre='Otra Asignatura F8',
            codigo='OASF8',
        )

    def crear_solicitud(self, **kwargs):
        defaults = {
            'titulo': 'Apuntes de álgebra',
            'descripcion': 'Necesito apuntes del tema 3.',
            'asignatura': self.asignatura,
            'usuario': self.solicitante,
        }
        defaults.update(kwargs)
        return Solicitud.objects.create(**defaults)

    def crear_recurso(self, autor=None):
        return Recurso.objects.create(
            titulo='Recurso F8',
            descripcion='Recurso de prueba F8',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=autor or self.otro,
            estado=Recurso.Estado.PENDIENTE,
        )

    def test_urls_de_solicitudes_en_la_raiz(self):
        self.assertEqual(reverse('resources:solicitud_list'), '/solicitudes/')
        self.assertEqual(reverse('resources:solicitud_create'), '/solicitudes/nueva/')
        self.assertEqual(
            reverse('resources:solicitud_detalle', args=[7]),
            '/solicitudes/7/',
        )
        self.assertEqual(
            reverse('resources:cerrar_solicitud', args=[7]),
            '/solicitudes/7/cerrar/',
        )
        self.assertEqual(
            reverse('resources:recurso_create'),
            '/recursos/publicar/',
        )

    def test_listado_publico_muestra_solo_solicitudes_abiertas(self):
        abierta = self.crear_solicitud(titulo='Solicitud abierta F8')
        resuelta = self.crear_solicitud(
            titulo='Solicitud resuelta F8',
            estado=Solicitud.Estado.RESUELTA,
        )
        cerrada = self.crear_solicitud(
            titulo='Solicitud cerrada F8',
            estado=Solicitud.Estado.CERRADA,
        )

        response = self.client.get(reverse('resources:solicitud_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, abierta.titulo)
        self.assertNotContains(response, resuelta.titulo)
        self.assertNotContains(response, cerrada.titulo)

    def test_listado_filtra_por_asignatura(self):
        propia = self.crear_solicitud(titulo='Solicitud de asignatura F8')
        otra = self.crear_solicitud(
            titulo='Solicitud de otra asignatura F8',
            asignatura=self.otra_asignatura,
        )

        response = self.client.get(
            reverse('resources:solicitud_list'),
            {'asignatura': self.asignatura.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, propia.titulo)
        self.assertNotContains(response, otra.titulo)

    def test_detalle_es_publico(self):
        solicitud = self.crear_solicitud()

        response = self.client.get(
            reverse('resources:solicitud_detalle', args=[solicitud.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, solicitud.titulo)
        self.assertContains(response, solicitud.descripcion)

    def test_detalle_muestra_recurso_respuesta(self):
        solicitud = self.crear_solicitud()
        recurso = self.crear_recurso()
        solicitud.recurso_respuesta = recurso
        solicitud.estado = Solicitud.Estado.RESUELTA
        solicitud.save(update_fields=['recurso_respuesta', 'estado'])

        response = self.client.get(
            reverse('resources:solicitud_detalle', args=[solicitud.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, recurso.titulo)
        self.assertContains(
            response,
            reverse('resources:recurso_detalle', args=[recurso.pk]),
        )

    def test_crear_solicitud_requiere_login(self):
        response = self.client.get(reverse('resources:solicitud_create'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_usuario_autenticado_crea_solicitud(self):
        self.client.force_login(self.solicitante)

        response = self.client.post(
            reverse('resources:solicitud_create'),
            {
                'titulo': 'Material de física',
                'descripcion': 'Busco ejercicios resueltos.',
                'asignatura': self.asignatura.pk,
            },
        )

        solicitud = Solicitud.objects.get(titulo='Material de física')
        self.assertRedirects(
            response,
            reverse('resources:solicitud_detalle', args=[solicitud.pk]),
        )
        self.assertEqual(solicitud.usuario, self.solicitante)
        self.assertEqual(solicitud.estado, Solicitud.Estado.ABIERTA)

    def test_crear_solicitud_invalida_no_guarda(self):
        self.client.force_login(self.solicitante)

        response = self.client.post(
            reverse('resources:solicitud_create'),
            {'titulo': '', 'descripcion': '', 'asignatura': ''},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Solicitud.objects.exists())

    def test_crear_recurso_desde_solicitud_la_marca_resuelta(self):
        solicitud = self.crear_solicitud()
        self.client.force_login(self.otro)

        response = self.client.get(
            reverse('resources:recurso_create') + f'?solicitud={solicitud.pk}'
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Estás respondiendo a una solicitud')
        self.assertContains(
            response,
            f'<input type="hidden" name="solicitud" value="{solicitud.pk}">',
            html=True,
        )
        self.assertEqual(response.context['form'].initial['asignatura'], self.asignatura.pk)

        response = self.client.post(
            reverse('resources:recurso_create'),
            {
                'titulo': 'Video respuesta F8',
                'descripcion': 'Respuesta a la solicitud.',
                'tipo': Recurso.Tipo.VIDEOCLASE,
                'asignatura': self.asignatura.pk,
                'carrera': str(self.carrera.pk),
                'curso_academico': '2025-2026',
                'url_externa': 'https://www.youtube.com/watch?v=abc123',
                'solicitud': solicitud.pk,
            },
        )

        self.assertRedirects(response, reverse('resources:mis_recursos'))
        recurso = Recurso.objects.get(titulo='Video respuesta F8')
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.recurso_respuesta, recurso)
        self.assertEqual(solicitud.estado, Solicitud.Estado.RESUELTA)

    def test_no_se_puede_responder_solicitud_cerrada(self):
        solicitud = self.crear_solicitud(estado=Solicitud.Estado.CERRADA)
        self.client.force_login(self.otro)

        response = self.client.get(
            reverse('resources:recurso_create') + f'?solicitud={solicitud.pk}'
        )

        self.assertRedirects(
            response,
            reverse('resources:solicitud_detalle', args=[solicitud.pk]),
        )

    def test_autor_cierra_su_solicitud(self):
        solicitud = self.crear_solicitud()
        self.client.force_login(self.solicitante)

        response = self.client.post(
            reverse('resources:cerrar_solicitud', args=[solicitud.pk])
        )

        self.assertRedirects(
            response,
            reverse('resources:solicitud_detalle', args=[solicitud.pk]),
        )
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, Solicitud.Estado.CERRADA)

    def test_otro_usuario_no_puede_cerrar_solicitud(self):
        solicitud = self.crear_solicitud()
        self.client.force_login(self.otro)

        response = self.client.post(
            reverse('resources:cerrar_solicitud', args=[solicitud.pk])
        )

        self.assertEqual(response.status_code, 403)
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, Solicitud.Estado.ABIERTA)

    def test_cerrar_solicitud_requiere_post_y_login(self):
        solicitud = self.crear_solicitud()

        response = self.client.post(
            reverse('resources:cerrar_solicitud', args=[solicitud.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

        self.client.force_login(self.solicitante)
        response = self.client.get(
            reverse('resources:cerrar_solicitud', args=[solicitud.pk])
        )
        self.assertEqual(response.status_code, 405)

    def test_enlaces_de_solicitudes_en_busqueda_y_navbar(self):
        response = self.client.get(reverse('core:search'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            '¿No encuentras lo que buscas? Pide a la comunidad',
        )
        self.assertContains(response, reverse('resources:solicitud_create'))
        self.assertContains(response, reverse('resources:solicitud_list'))
