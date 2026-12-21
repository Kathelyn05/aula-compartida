import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse


class SeguridadS11Tests(TestCase):
    def test_home_usa_css_local_y_csp_con_nonce(self):
        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'css/app.css')
        self.assertNotContains(response, 'cdn.tailwindcss.com')

        csp = response['Content-Security-Policy']
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self' 'nonce-", csp)
        self.assertIn("style-src 'self'", csp)
        self.assertIn("frame-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertNotIn("'unsafe-inline'", csp)

        match = re.search(r"script-src[^;]*'nonce-([^']+)'", csp)
        self.assertIsNotNone(match)
        self.assertContains(response, f'nonce="{match.group(1)}"')

    def test_css_compilado_incluye_estilos_necesarios(self):
        css = (
            Path(settings.BASE_DIR) / 'static' / 'css' / 'app.css'
        ).read_text(encoding='utf-8')

        self.assertIn('.hidden{', css)
        self.assertIn('.bg-blue-600{', css)
        self.assertIn('.progress-bar', css)
