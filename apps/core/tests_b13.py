import hashlib
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.management.commands.seed_demo import DEMO_EMAIL, DEMO_PREFIX, RECURSOS_DEMO
from apps.resources.models import Archivo, Recurso
from apps.users.models import User


class SeedDemoArchivosTests(TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.tempdir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

    def _ejecutar_seed(self, *args):
        salida = StringIO()
        call_command('seed_demo', *args, stdout=salida)
        return salida.getvalue()

    def test_seed_demo_crea_usuario_demo_y_archivo_por_recurso(self):
        self._ejecutar_seed()

        demo = User.objects.get(email=DEMO_EMAIL)
        self.assertFalse(demo.is_superuser)
        self.assertFalse(demo.has_usable_password())
        self.assertEqual(demo.rol, User.Rol.USUARIO)

        recursos = Recurso.objects.filter(
            titulo__startswith=DEMO_PREFIX,
        )
        self.assertEqual(recursos.count(), len(RECURSOS_DEMO))

        for recurso in recursos:
            with self.subTest(recurso=recurso.titulo):
                self.assertEqual(recurso.autor, demo)
                self.assertEqual(recurso.estado, Recurso.Estado.APROBADO)
                archivos = list(recurso.archivos.all())
                self.assertEqual(len(archivos), 1)
                archivo = archivos[0]
                self.assertTrue(archivo.es_vigente)
                self.assertEqual(archivo.tipo_mime, 'application/pdf')
                self.assertTrue(archivo.archivo.storage.exists(archivo.archivo.name))
                with archivo.archivo.open('rb') as contenido:
                    datos = contenido.read()
                self.assertTrue(datos.startswith(b'%PDF-1.4'))
                self.assertEqual(
                    archivo.hash_sha256,
                    hashlib.sha256(datos).hexdigest(),
                )
                self.assertEqual(archivo.tamano_bytes, len(datos))

    def test_seed_demo_es_idempotente_con_archivos(self):
        self._ejecutar_seed()
        total_recursos = Recurso.objects.filter(titulo__startswith=DEMO_PREFIX).count()
        total_archivos = Archivo.objects.count()
        nombres = list(
            Archivo.objects.order_by('pk').values_list('archivo', flat=True)
        )

        self._ejecutar_seed()

        self.assertEqual(
            Recurso.objects.filter(titulo__startswith=DEMO_PREFIX).count(),
            total_recursos,
        )
        self.assertEqual(Archivo.objects.count(), total_archivos)
        self.assertEqual(
            list(Archivo.objects.order_by('pk').values_list('archivo', flat=True)),
            nombres,
        )

    def test_archivo_demo_se_puede_descargar(self):
        self._ejecutar_seed()
        archivo = Archivo.objects.filter(es_vigente=True).first()
        url = reverse('resources:archivo_descargar', args=[archivo.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            b''.join(response.streaming_content).startswith(b'%PDF-1.4'),
            True,
        )
