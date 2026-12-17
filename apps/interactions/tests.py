from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Reporte, Valoracion
from apps.resources.models import Recurso
from apps.users.models import User


class U13InteraccionesTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-u13@example.com',
            username='autor-u13',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-u13@example.com',
            username='otro-u13',
            password='ClaveSegura123',
        )

        universidad = Universidad.objects.create(nombre='Universidad U13', siglas='UU13')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera U13',
            codigo='CU13',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='Primer año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura U13',
            codigo='AU13',
        )

        self.recurso_aprobado = Recurso.objects.create(
            titulo='Recurso aprobado U13',
            descripcion='Descripción del recurso aprobado',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        self.recurso_pendiente = Recurso.objects.create(
            titulo='Recurso pendiente U13',
            descripcion='Descripción del recurso pendiente',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.PENDIENTE,
        )

    def test_autor_no_puede_valorar_su_recurso(self):
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('interactions:valorar', args=[self.recurso_aprobado.pk]),
            {'puntuacion': 5},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            Valoracion.objects.filter(
                recurso=self.recurso_aprobado,
                usuario=self.autor,
            ).exists()
        )

    def test_usuario_puede_valorar_recurso_aprobado(self):
        self.client.force_login(self.otro)

        response = self.client.post(
            reverse('interactions:valorar', args=[self.recurso_aprobado.pk]),
            {'puntuacion': 4},
        )

        self.assertRedirects(
            response,
            reverse('resources:recurso_detalle', args=[self.recurso_aprobado.pk]),
        )
        valoracion = Valoracion.objects.get(
            recurso=self.recurso_aprobado,
            usuario=self.otro,
        )
        self.assertEqual(valoracion.puntuacion, 4)

    def test_no_se_puede_valorar_recurso_pendiente(self):
        self.client.force_login(self.otro)

        response = self.client.post(
            reverse('interactions:valorar', args=[self.recurso_pendiente.pk]),
            {'puntuacion': 5},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Valoracion.objects.exists())

    def test_no_se_puede_comentar_recurso_pendiente(self):
        self.client.force_login(self.otro)

        response = self.client.post(
            reverse('interactions:comentar', args=[self.recurso_pendiente.pk]),
            {'texto': 'Comentario en recurso pendiente'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Comentario.objects.exists())

    def test_autor_puede_comentar_su_recurso(self):
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('interactions:comentar', args=[self.recurso_aprobado.pk]),
            {'texto': 'Comentario del propio autor'},
        )

        self.assertRedirects(
            response,
            reverse('resources:recurso_detalle', args=[self.recurso_aprobado.pk]),
        )
        comentario = Comentario.objects.get(recurso=self.recurso_aprobado)
        self.assertEqual(comentario.usuario, self.autor)
        self.assertEqual(comentario.texto, 'Comentario del propio autor')

    def test_autor_puede_reportar_su_recurso(self):
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('interactions:reportar', args=[self.recurso_aprobado.pk]),
            {
                'motivo': Reporte.Motivo.OTRO,
                'descripcion': 'El autor notifica un problema en su recurso',
            },
        )

        self.assertRedirects(
            response,
            reverse('resources:recurso_detalle', args=[self.recurso_aprobado.pk]),
        )
        self.assertTrue(
            Reporte.objects.filter(
                recurso=self.recurso_aprobado,
                usuario=self.autor,
            ).exists()
        )

    def test_detalle_oculta_valoracion_al_autor_y_muestra_insignia_autor(self):
        Comentario.objects.create(
            recurso=self.recurso_aprobado,
            usuario=self.autor,
            texto='Comentario con insignia de autor',
        )
        url = reverse('resources:recurso_detalle', args=[self.recurso_aprobado.pk])

        self.client.force_login(self.autor)
        response_autor = self.client.get(url)
        self.assertContains(response_autor, 'Eres el autor de este recurso.')
        self.assertNotContains(
            response_autor,
            reverse('interactions:valorar', args=[self.recurso_aprobado.pk]),
        )
        self.assertContains(response_autor, 'Autor')

        self.client.force_login(self.otro)
        response_otro = self.client.get(url)
        self.assertContains(
            response_otro,
            reverse('interactions:valorar', args=[self.recurso_aprobado.pk]),
        )
        self.assertContains(response_otro, 'Comentario con insignia de autor')
        self.assertContains(response_otro, 'Autor')

    def test_detalle_muestra_reportar_recurso_una_sola_vez(self):
        url = reverse('resources:recurso_detalle', args=[self.recurso_aprobado.pk])
        self.client.force_login(self.otro)

        response = self.client.get(url)

        self.assertContains(response, 'Reportar recurso', count=1)
        self.assertNotContains(
            response,
            '<h2 class="text-lg font-semibold text-gray-900 mb-4">Reportar recurso</h2>',
            html=True,
        )
