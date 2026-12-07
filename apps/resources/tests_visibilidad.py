import hashlib
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Archivo, Recurso
from apps.users.models import User


class VisibilidadRecursosTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-visibilidad@example.com',
            username='autor-visibilidad',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-visibilidad@example.com',
            username='otro-visibilidad',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador-visibilidad@example.com',
            username='moderador-visibilidad',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad Visibilidad', siglas='UV')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Visibilidad',
            codigo='CV',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Visibilidad',
            codigo='ASV',
        )

        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(
            MEDIA_ROOT=self.tempdir.name,
            ALLOWED_HOSTS=['testserver'],
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

    def crear_recurso(self, estado=Recurso.Estado.PENDIENTE, con_archivo=True):
        recurso = Recurso.objects.create(
            titulo=f'Recurso {estado} de visibilidad',
            descripcion='Descripción de prueba',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=estado,
        )
        if con_archivo:
            contenido = b'contenido de prueba'
            Archivo.objects.create(
                recurso=recurso,
                archivo=SimpleUploadedFile(
                    'visibilidad.pdf',
                    contenido,
                    content_type='application/pdf',
                ),
                nombre_original='visibilidad.pdf',
                tipo_mime='application/pdf',
                tamano_bytes=len(contenido),
                hash_sha256=hashlib.sha256(contenido).hexdigest(),
            )
        return recurso

    def test_anonimo_no_puede_ver_recurso_pendiente(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_otro_usuario_no_puede_ver_recurso_pendiente(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)
        self.client.force_login(self.otro)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_autor_ve_su_recurso_pendiente_con_aviso(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)
        self.client.force_login(self.autor)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Solo tú puedes verlo')

    def test_moderador_ve_recurso_pendiente_con_aviso(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)
        self.client.force_login(self.moderador)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Estás viendo este recurso como moderador')

    def test_anonimo_no_puede_descargar_archivo_pendiente(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)
        archivo = recurso.archivos.get()

        response = self.client.get(
            reverse('resources:archivo_descargar', args=[archivo.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_otro_usuario_no_puede_descargar_archivo_pendiente(self):
        recurso = self.crear_recurso(Recurso.Estado.PENDIENTE)
        archivo = recurso.archivos.get()
        self.client.force_login(self.otro)

        response = self.client.get(
            reverse('resources:archivo_descargar', args=[archivo.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_autor_puede_descargar_archivo_de_recurso_retirado(self):
        recurso = self.crear_recurso(Recurso.Estado.RETIRADO)
        archivo = recurso.archivos.get()
        self.client.force_login(self.autor)

        response = self.client.get(
            reverse('resources:archivo_descargar', args=[archivo.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'contenido de prueba')

    def test_otro_usuario_no_puede_ver_recurso_retirado(self):
        recurso = self.crear_recurso(Recurso.Estado.RETIRADO)
        self.client.force_login(self.otro)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_anonimo_puede_ver_recurso_aprobado(self):
        recurso = self.crear_recurso(Recurso.Estado.APROBADO)

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
