from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.users.models import User


class SeguridadS6Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.password = 'ClaveSegura123'
        self.usuario = User.objects.create_user(
            email='s6@example.com',
            username='s6',
            password=self.password,
        )

    def test_axes_bloquea_login_web_tras_cinco_intentos_fallidos(self):
        url = reverse('login')
        for _ in range(4):
            response = self.client.post(
                url,
                {'username': self.usuario.email, 'password': 'incorrecta'},
            )
            self.assertEqual(response.status_code, 200)

        response = self.client.post(
            url,
            {'username': self.usuario.email, 'password': 'incorrecta'},
        )
        self.assertEqual(response.status_code, 429)

        response = self.client.post(
            url,
            {'username': self.usuario.email, 'password': self.password},
        )

        self.assertEqual(response.status_code, 429)

    def test_axes_bloquea_login_api_tras_cinco_intentos_fallidos(self):
        url = reverse('auth-login')
        for _ in range(5):
            response = self.client.post(
                url,
                {'email': self.usuario.email, 'password': 'incorrecta'},
                content_type='application/json',
            )
            self.assertEqual(response.status_code, 401)

        response = self.client.post(
            url,
            {'email': self.usuario.email, 'password': self.password},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)
        self.assertNotIn('access', response.json())
        self.assertNotIn('refresh', response.json())

    def test_drf_limita_peticiones_anonimas(self):
        url = reverse('auth-register')
        for _ in range(60):
            response = self.client.post(url, {}, content_type='application/json')
            self.assertEqual(response.status_code, 400)

        response = self.client.post(url, {}, content_type='application/json')

        self.assertEqual(response.status_code, 429)
