import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Recurso
from apps.users.models import User


class SeguridadS6RecursosTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.usuario = User.objects.create_user(
            email='s6-recursos@example.com',
            username='s6-recursos',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad S6R', siglas='US6R')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera S6R',
            codigo='CS6R',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura S6R',
            codigo='AS6R',
        )
        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(
            MEDIA_ROOT=self.tempdir.name,
            ALLOWED_HOSTS=['testserver'],
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)
        self.client.force_login(self.usuario)

    def test_publicaciones_exceden_el_limite_y_devuelven_429(self):
        url = reverse('resources:recurso_create')
        for indice in range(10):
            contenido = (
                b'%PDF-1.4\n'
                + f'1 0 obj\n<< /Titulo (Publicacion {indice}) >>\nendobj\n'.encode()
                + b'trailer\n<<>>\n%%EOF\n'
            )
            response = self.client.post(
                url,
                {
                    'titulo': f'Publicación S6 {indice}',
                    'descripcion': 'Publicación de prueba',
                    'tipo': Recurso.Tipo.APUNTE,
                    'asignatura': self.asignatura.pk,
                    'archivo': SimpleUploadedFile(
                        f'publicacion-{indice}.pdf',
                        contenido,
                        content_type='application/pdf',
                    ),
                },
            )
            self.assertEqual(response.status_code, 302)

        response = self.client.post(
            url,
            {
                'titulo': 'Publicación S6 sobrante',
                'descripcion': 'Publicación de prueba',
                'tipo': Recurso.Tipo.APUNTE,
                'asignatura': self.asignatura.pk,
                'archivo': SimpleUploadedFile(
                    'publicacion-sobrante.pdf',
                    b'%PDF-1.4\nsobrante\n%%EOF\n',
                    content_type='application/pdf',
                ),
            },
        )

        self.assertEqual(response.status_code, 429)
