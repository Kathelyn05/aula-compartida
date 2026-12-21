import hashlib
import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Valoracion
from apps.resources.models import Archivo, Recurso
from apps.users.models import User

PDF_VALIDO = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'
PDF_NUEVO = b'%PDF-1.4\n1 0 obj\n<< /Titulo (Nueva version) >>\nendobj\ntrailer\n<<>>\n%%EOF\n'


class Parte2Tests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-parte2@example.com',
            username='autor-parte2',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-parte2@example.com',
            username='otro-parte2',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador-parte2@example.com',
            username='moderador-parte2',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad Parte 2', siglas='UP2')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Parte 2',
            codigo='CP2',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='Primer año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Parte 2',
            codigo='AP2',
        )

        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(
            MEDIA_ROOT=self.tempdir.name,
            ALLOWED_HOSTS=['testserver'],
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

    def crear_recurso(self, estado=Recurso.Estado.APROBADO):
        return Recurso.objects.create(
            titulo='Recurso con versiones',
            descripcion='Descripción de prueba',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=estado,
        )

    def crear_archivo(self, recurso, contenido, nombre, es_vigente=True):
        return Archivo.objects.create(
            recurso=recurso,
            archivo=SimpleUploadedFile(nombre, contenido, content_type='application/pdf'),
            nombre_original=nombre,
            tipo_mime='application/pdf',
            tamano_bytes=len(contenido),
            hash_sha256=hashlib.sha256(contenido).hexdigest(),
            es_vigente=es_vigente,
        )

    def test_actualizar_archivo_conserva_version_anterior_y_comentarios(self):
        recurso = self.crear_recurso()
        contenido_anterior = b'contenido de la version anterior'
        archivo_anterior = self.crear_archivo(
            recurso,
            contenido_anterior,
            'anterior.pdf',
        )
        ruta_anterior = archivo_anterior.archivo.path
        Comentario.objects.create(
            recurso=recurso,
            usuario=self.otro,
            texto='Comentario que debe conservarse',
        )
        Valoracion.objects.create(
            recurso=recurso,
            usuario=self.otro,
            puntuacion=4,
        )
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('resources:recurso_editar', args=[recurso.pk]),
            {
                'titulo': recurso.titulo,
                'descripcion': recurso.descripcion,
                'tipo': recurso.tipo,
                'asignatura': self.asignatura.pk,
                'archivo': SimpleUploadedFile(
                    'nueva.pdf',
                    PDF_NUEVO,
                    content_type='application/pdf',
                ),
            },
        )

        self.assertEqual(response.status_code, 302)
        archivo_anterior.refresh_from_db()
        self.assertFalse(archivo_anterior.es_vigente)
        self.assertTrue(os.path.exists(ruta_anterior))
        self.assertEqual(recurso.archivos.count(), 2)
        archivo_nuevo = recurso.archivos.get(es_vigente=True)
        self.assertEqual(archivo_nuevo.nombre_original, 'nueva.pdf')
        self.assertEqual(archivo_nuevo.tipo_mime, 'application/pdf')
        self.assertEqual(
            archivo_nuevo.hash_sha256,
            hashlib.sha256(PDF_NUEVO).hexdigest(),
        )
        self.assertTrue(recurso.comentarios.filter(texto='Comentario que debe conservarse').exists())
        self.assertTrue(recurso.valoraciones.filter(usuario=self.otro).exists())
        recurso.refresh_from_db()
        self.assertEqual(recurso.estado, Recurso.Estado.PENDIENTE)

    def test_mismo_archivo_no_crea_otra_version(self):
        recurso = self.crear_recurso()
        contenido = PDF_VALIDO
        archivo = self.crear_archivo(recurso, contenido, 'actual.pdf')
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('resources:recurso_editar', args=[recurso.pk]),
            {
                'titulo': recurso.titulo,
                'descripcion': recurso.descripcion,
                'tipo': recurso.tipo,
                'asignatura': self.asignatura.pk,
                'archivo': SimpleUploadedFile(
                    'copia.pdf',
                    contenido,
                    content_type='application/pdf',
                ),
                'confirmar_duplicado': 'on',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(recurso.archivos.count(), 1)
        archivo.refresh_from_db()
        self.assertTrue(archivo.es_vigente)

    def test_descarga_version_anterior_solo_para_autor_y_moderadores(self):
        recurso = self.crear_recurso()
        anterior = self.crear_archivo(
            recurso,
            b'version anterior',
            'anterior.pdf',
            es_vigente=False,
        )
        actual = self.crear_archivo(
            recurso,
            b'version actual',
            'actual.pdf',
            es_vigente=True,
        )
        url_anterior = reverse('resources:archivo_descargar', args=[anterior.pk])
        url_actual = reverse('resources:archivo_descargar', args=[actual.pk])

        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(url_anterior).status_code, 404)
        response_actual = self.client.get(url_actual)
        self.assertEqual(response_actual.status_code, 200)
        b''.join(response_actual.streaming_content)

        self.client.force_login(self.autor)
        response_autor = self.client.get(url_anterior)
        self.assertEqual(response_autor.status_code, 200)
        b''.join(response_autor.streaming_content)

        self.client.force_login(self.moderador)
        response_moderador = self.client.get(url_anterior)
        self.assertEqual(response_moderador.status_code, 200)
        b''.join(response_moderador.streaming_content)

        self.client.logout()
        self.assertEqual(self.client.get(url_anterior).status_code, 404)

    def test_detalle_muestra_versiones_anteriores_con_enlace_solo_para_autor(self):
        recurso = self.crear_recurso()
        anterior = self.crear_archivo(
            recurso,
            b'version anterior',
            'anterior.pdf',
            es_vigente=False,
        )
        self.crear_archivo(
            recurso,
            b'version actual',
            'actual.pdf',
            es_vigente=True,
        )
        url = reverse('resources:recurso_detalle', args=[recurso.pk])
        url_anterior = reverse('resources:archivo_descargar', args=[anterior.pk])

        self.client.force_login(self.autor)
        response_autor = self.client.get(url)
        self.assertContains(response_autor, 'Versiones anteriores')
        self.assertContains(response_autor, 'anterior.pdf')
        self.assertContains(response_autor, url_anterior)

        self.client.force_login(self.otro)
        response_otro = self.client.get(url)
        self.assertContains(response_otro, 'Versiones anteriores')
        self.assertContains(response_otro, 'anterior.pdf')
        self.assertNotContains(response_otro, url_anterior)
        self.assertContains(
            response_otro,
            'Solo el autor y los moderadores pueden descargar versiones anteriores.',
        )

    def test_solo_puede_existir_un_archivo_vigente_por_recurso(self):
        recurso = self.crear_recurso()
        self.crear_archivo(recurso, b'version uno', 'uno.pdf', es_vigente=True)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_archivo(recurso, b'version dos', 'dos.pdf', es_vigente=True)
