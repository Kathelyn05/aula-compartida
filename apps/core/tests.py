import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.core.models import Notificacion
from apps.resources.models import Recurso

User = get_user_model()

MODERATOR_ENV_KEYS = (
    'MODERATOR_EMAIL',
    'MODERATOR_PASSWORD',
    'MODERATOR_USERNAME',
    'MODERATOR_FIRST_NAME',
    'MODERATOR_LAST_NAME',
)


class CreateModeratorCommandTests(TestCase):
    @override_settings(DEBUG=True)
    def test_crea_moderador_con_valores_por_defecto(self):
        with patch.dict(os.environ, {}, clear=False):
            for key in MODERATOR_ENV_KEYS:
                os.environ.pop(key, None)

            call_command('create_moderator')

        usuario = User.objects.get(email='moderador@aulacompartida.com')
        self.assertEqual(usuario.username, 'moderador')
        self.assertEqual(usuario.first_name, 'Moderador')
        self.assertEqual(usuario.last_name, 'Demo')
        self.assertEqual(usuario.rol, User.Rol.MODERADOR)
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)
        self.assertTrue(usuario.check_password('Moderador12345'))

    @patch.dict(
        os.environ,
        {
            'MODERATOR_EMAIL': 'moderador.env@example.com',
            'MODERATOR_PASSWORD': 'ClaveModerador123',
            'MODERATOR_USERNAME': 'moderador-env',
            'MODERATOR_FIRST_NAME': 'Moderador',
            'MODERATOR_LAST_NAME': 'Env',
        },
        clear=False,
    )
    def test_crea_moderador_con_variables_de_entorno(self):
        call_command('create_moderator')
        call_command('create_moderator')

        self.assertEqual(User.objects.filter(email='moderador.env@example.com').count(), 1)
        usuario = User.objects.get(email='moderador.env@example.com')
        self.assertEqual(usuario.username, 'moderador-env')
        self.assertEqual(usuario.first_name, 'Moderador')
        self.assertEqual(usuario.last_name, 'Env')
        self.assertEqual(usuario.rol, User.Rol.MODERADOR)
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)
        self.assertTrue(usuario.check_password('ClaveModerador123'))

    @patch.dict(
        os.environ,
        {
            'MODERATOR_EMAIL': 'moderador.existente@example.com',
            'MODERATOR_PASSWORD': 'NuevaClave456',
            'MODERATOR_USERNAME': 'otro-username',
        },
        clear=False,
    )
    def test_usuario_existente_actualiza_rol_sin_cambiar_password(self):
        usuario = User.objects.create_user(
            email='moderador.existente@example.com',
            username='moderador-existente',
            password='ClaveOriginal123',
            rol=User.Rol.USUARIO,
            is_staff=True,
        )

        call_command('create_moderator')

        usuario.refresh_from_db()
        self.assertEqual(usuario.rol, User.Rol.MODERADOR)
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)
        self.assertTrue(usuario.check_password('ClaveOriginal123'))
        self.assertFalse(usuario.check_password('NuevaClave456'))
        self.assertEqual(usuario.username, 'moderador-existente')

    @override_settings(DEBUG=False)
    @patch.dict(
        os.environ,
        {
            'MODERATOR_EMAIL': 'moderador.produccion@example.com',
            'MODERATOR_PASSWORD': '',
        },
        clear=False,
    )
    def test_produccion_sin_password_lanza_error(self):
        with self.assertRaisesMessage(
            CommandError,
            'MODERATOR_PASSWORD es obligatoria en producción',
        ):
            call_command('create_moderator')

        self.assertFalse(
            User.objects.filter(email='moderador.produccion@example.com').exists()
        )


class NotificacionesTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-f2@example.com',
            username='autor-f2',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-f2@example.com',
            username='otro-f2',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador-f2@example.com',
            username='moderador-f2',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad F2', siglas='UF2')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera F2',
            codigo='CF2',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura F2',
            codigo='AF2',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso F2',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.PENDIENTE,
        )

    def _aprobar_recurso(self):
        self.recurso.estado = Recurso.Estado.APROBADO
        self.recurso.save(update_fields=['estado'])

    def test_aprobar_recurso_crea_notificacion(self):
        self.client.force_login(self.moderador)

        self.client.post(reverse('moderation:aprobar', args=[self.recurso.pk]))

        notificacion = Notificacion.objects.get(
            usuario=self.autor,
            tipo=Notificacion.Tipo.RECURSO_APROBADO,
        )
        self.assertIn('Recurso F2', notificacion.texto)
        self.assertEqual(
            notificacion.url,
            reverse('resources:recurso_detalle', args=[self.recurso.pk]),
        )

    def test_rechazar_recurso_crea_notificacion_con_motivo(self):
        self.client.force_login(self.moderador)

        self.client.post(
            reverse('moderation:rechazar', args=[self.recurso.pk]),
            {'motivo': 'No cumple los requisitos.'},
        )

        notificacion = Notificacion.objects.get(
            usuario=self.autor,
            tipo=Notificacion.Tipo.RECURSO_RECHAZADO,
        )
        self.assertIn('No cumple los requisitos.', notificacion.texto)

    def test_comentar_recurso_ajeno_crea_notificacion(self):
        self._aprobar_recurso()
        self.client.force_login(self.otro)

        self.client.post(
            reverse('interactions:comentar', args=[self.recurso.pk]),
            {'texto': 'Comentario de otro usuario.'},
        )

        notificacion = Notificacion.objects.get(
            usuario=self.autor,
            tipo=Notificacion.Tipo.COMENTARIO_NUEVO,
        )
        self.assertIn('otro-f2', notificacion.texto)
        self.assertIn('Recurso F2', notificacion.texto)

    def test_comentar_recurso_propio_no_crea_notificacion(self):
        self._aprobar_recurso()
        self.client.force_login(self.autor)

        self.client.post(
            reverse('interactions:comentar', args=[self.recurso.pk]),
            {'texto': 'Comentario del autor.'},
        )

        self.assertFalse(
            Notificacion.objects.filter(
                usuario=self.autor,
                tipo=Notificacion.Tipo.COMENTARIO_NUEVO,
            ).exists()
        )

    def test_reportar_recurso_ajeno_crea_notificacion(self):
        self._aprobar_recurso()
        self.client.force_login(self.otro)

        self.client.post(
            reverse('interactions:reportar', args=[self.recurso.pk]),
            {'motivo': 'incorrecto', 'descripcion': 'Falta información.'},
        )

        notificacion = Notificacion.objects.get(
            usuario=self.autor,
            tipo=Notificacion.Tipo.REPORTE_RECIBIDO,
        )
        self.assertIn('Material incorrecto', notificacion.texto)

    def test_marcar_notificaciones_leidas(self):
        Notificacion.objects.create(
            usuario=self.autor,
            tipo=Notificacion.Tipo.RECURSO_APROBADO,
            texto='Notificación uno',
        )
        Notificacion.objects.create(
            usuario=self.autor,
            tipo=Notificacion.Tipo.COMENTARIO_NUEVO,
            texto='Notificación dos',
        )
        Notificacion.objects.create(
            usuario=self.otro,
            tipo=Notificacion.Tipo.RECURSO_APROBADO,
            texto='Notificación de otro',
        )
        self.client.force_login(self.autor)

        response = self.client.post(reverse('core:notificaciones_leer'))

        self.assertRedirects(response, reverse('core:notificaciones_list'))
        self.assertFalse(
            Notificacion.objects.filter(usuario=self.autor, leida=False).exists()
        )
        self.assertTrue(
            Notificacion.objects.filter(usuario=self.otro, leida=False).exists()
        )

    def test_contador_no_leidas(self):
        Notificacion.objects.create(
            usuario=self.autor,
            tipo=Notificacion.Tipo.RECURSO_APROBADO,
            texto='No leída uno',
        )
        Notificacion.objects.create(
            usuario=self.autor,
            tipo=Notificacion.Tipo.COMENTARIO_NUEVO,
            texto='No leída dos',
        )
        Notificacion.objects.create(
            usuario=self.autor,
            tipo=Notificacion.Tipo.REPORTE_RECIBIDO,
            texto='Leída',
            leida=True,
        )
        Notificacion.objects.create(
            usuario=self.otro,
            tipo=Notificacion.Tipo.RECURSO_APROBADO,
            texto='No leída de otro',
        )
        self.client.force_login(self.autor)

        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.context['notificaciones_no_leidas'], 2)

