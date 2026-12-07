import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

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
