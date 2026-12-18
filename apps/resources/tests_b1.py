import hashlib
import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Archivo, Recurso
from apps.users.models import User


class CicloVidaArchivosTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-b1@example.com',
            username='autor-b1',
            password='ClaveSegura123',
        )
        self.administrador = User.objects.create_superuser(
            email='admin-b1@example.com',
            username='admin-b1',
            password='ClaveSegura123',
            rol=User.Rol.ADMINISTRADOR,
        )
        universidad = Universidad.objects.create(nombre='Universidad B1', siglas='UB1')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera B1',
            codigo='CB1',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura B1',
            codigo='ASB1',
        )

        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(
            MEDIA_ROOT=self.tempdir.name,
            ALLOWED_HOSTS=['testserver'],
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

    def crear_recurso(self, titulo='Recurso B1'):
        return Recurso.objects.create(
            titulo=titulo,
            descripcion='Recurso de prueba B1',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )

    def crear_archivo(self, recurso, nombre='archivo-b1.pdf'):
        contenido = b'contenido de prueba B1'
        return Archivo.objects.create(
            recurso=recurso,
            archivo=SimpleUploadedFile(nombre, contenido, content_type='application/pdf'),
            nombre_original=nombre,
            tipo_mime='application/pdf',
            tamano_bytes=len(contenido),
            hash_sha256=hashlib.sha256(contenido).hexdigest(),
            es_vigente=True,
        )

    def test_borrar_archivo_de_b2_al_borrar_recurso(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path
        self.assertTrue(os.path.exists(ruta))
        self.client.force_login(self.autor)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('resources:recurso_borrar', args=[recurso.pk])
            )

        self.assertRedirects(response, reverse('resources:mis_recursos'))
        self.assertFalse(Recurso.objects.filter(pk=recurso.pk).exists())
        self.assertFalse(Archivo.objects.filter(pk=archivo.pk).exists())
        self.assertFalse(os.path.exists(ruta))

    def test_borrar_archivo_de_b2_al_borrar_recurso_desde_admin(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path
        self.client.force_login(self.administrador)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('admin:resources_recurso_delete', args=[recurso.pk]),
                {'post': 'yes'},
            )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Recurso.objects.filter(pk=recurso.pk).exists())
        self.assertFalse(Archivo.objects.filter(pk=archivo.pk).exists())
        self.assertFalse(os.path.exists(ruta))

    def test_borrar_archivo_de_b2_al_borrar_archivo_desde_admin(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path
        self.client.force_login(self.administrador)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('admin:resources_archivo_delete', args=[archivo.pk]),
                {'post': 'yes'},
            )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Archivo.objects.filter(pk=archivo.pk).exists())
        self.assertFalse(os.path.exists(ruta))

    def test_borrar_usuario_conserva_recurso_y_archivo(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path

        with self.captureOnCommitCallbacks(execute=True):
            self.autor.delete()

        recurso.refresh_from_db()
        self.assertIsNone(recurso.autor)
        self.assertTrue(Recurso.objects.filter(pk=recurso.pk).exists())
        self.assertTrue(Archivo.objects.filter(pk=archivo.pk).exists())
        self.assertTrue(os.path.exists(ruta))

    def test_archivo_no_se_borra_si_transaccion_falla(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path
        recurso_pk = recurso.pk
        archivo_pk = archivo.pk

        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                recurso.delete()
                raise RuntimeError('fallo simulado de base de datos')

        self.assertTrue(Recurso.objects.filter(pk=recurso_pk).exists())
        self.assertTrue(Archivo.objects.filter(pk=archivo_pk).exists())
        self.assertTrue(os.path.exists(ruta))

    def test_borrar_archivo_directo_dispara_senal(self):
        recurso = self.crear_recurso()
        archivo = self.crear_archivo(recurso)
        ruta = archivo.archivo.path

        with self.captureOnCommitCallbacks(execute=True):
            archivo.delete()

        self.assertFalse(Archivo.objects.filter(pk=archivo.pk).exists())
        self.assertFalse(os.path.exists(ruta))
