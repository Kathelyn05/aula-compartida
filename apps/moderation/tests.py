from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Reporte
from apps.resources.models import Recurso
from apps.users.models import User


class ModeracionTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='usuario@example.com',
            username='usuario',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador@example.com',
            username='moderador',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad Moderación', siglas='UM')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Moderación',
            codigo='CM',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Moderación',
            codigo='ASM',
        )

        self.recurso = Recurso.objects.create(
            titulo='Recurso pendiente de moderación',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.PENDIENTE,
        )

    def test_usuario_normal_no_puede_entrar_al_panel(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 403)

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_moderador_ve_el_panel(self):
        self.client.force_login(self.moderador)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recurso pendiente de moderación')

    def test_moderador_puede_aprobar_recurso(self):
        self.client.force_login(self.moderador)

        response = self.client.post(reverse('moderation:aprobar', args=[self.recurso.pk]))

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.APROBADO)
        self.assertEqual(self.recurso.motivo_moderacion, '')

    def test_moderador_puede_rechazar_con_motivo(self):
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:rechazar', args=[self.recurso.pk]),
            {'motivo': 'El archivo no corresponde a la asignatura.'},
        )

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.RECHAZADO)
        self.assertEqual(
            self.recurso.motivo_moderacion,
            'El archivo no corresponde a la asignatura.',
        )

    def test_moderador_puede_retirar_recurso(self):
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:retirar', args=[self.recurso.pk]),
            {'motivo': 'Posible infracción de derechos de autor.'},
        )

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.RETIRADO)
        self.assertEqual(
            self.recurso.motivo_moderacion,
            'Posible infracción de derechos de autor.',
        )

    def test_usuario_normal_no_puede_aprobar(self):
        self.client.force_login(self.usuario)

        response = self.client.post(reverse('moderation:aprobar', args=[self.recurso.pk]))

        self.recurso.refresh_from_db()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.recurso.estado, Recurso.Estado.PENDIENTE)

    def test_moderador_puede_resolver_reporte(self):
        reporte = Reporte.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            motivo=Reporte.Motivo.INCORRECTO,
            descripcion='Falta información.',
        )
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:resolver_reporte', args=[reporte.pk])
        )

        reporte.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(reporte.estado, Reporte.Estado.RESUELTO)

    def test_moderador_puede_ocultar_comentario(self):
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario ofensivo.',
        )
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:ocultar_comentario', args=[comentario.pk])
        )

        comentario.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertFalse(comentario.activo)
