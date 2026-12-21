import hashlib
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Archivo, Recurso
from apps.users.models import User

PDF_VALIDO = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n'


class Parte1Tests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='autor-parte1@example.com',
            username='autor-parte1',
            password='ClaveSegura123',
        )
        self.client.force_login(self.usuario)

        universidad = Universidad.objects.create(nombre='Universidad Parte 1', siglas='UP1')
        self.carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Parte 1',
            codigo='CP1',
        )
        self.ano_uno = AnoAcademico.objects.create(
            carrera=self.carrera,
            numero=1,
            nombre='Primer año',
        )
        self.ano_dos = AnoAcademico.objects.create(
            carrera=self.carrera,
            numero=2,
            nombre='Segundo año',
        )
        self.asignatura_uno = Asignatura.objects.create(
            ano=self.ano_uno,
            nombre='Asignatura Uno',
            codigo='AU1',
        )
        self.asignatura_dos = Asignatura.objects.create(
            ano=self.ano_dos,
            nombre='Asignatura Dos',
            codigo='AD2',
        )

        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(
            MEDIA_ROOT=self.tempdir.name,
            ALLOWED_HOSTS=['testserver'],
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

    def crear_recurso(self, titulo, asignatura=None, estado=Recurso.Estado.APROBADO):
        return Recurso.objects.create(
            titulo=titulo,
            descripcion='Descripción de prueba',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura or self.asignatura_uno,
            autor=self.usuario,
            estado=estado,
        )

    def crear_archivo(self, recurso, contenido, nombre='existente.pdf'):
        return Archivo.objects.create(
            recurso=recurso,
            archivo=SimpleUploadedFile(nombre, contenido, content_type='application/pdf'),
            nombre_original=nombre,
            tipo_mime='application/pdf',
            tamano_bytes=len(contenido),
            hash_sha256=hashlib.sha256(contenido).hexdigest(),
        )

    def datos_publicacion(self, **overrides):
        datos = {
            'titulo': 'Recurso de prueba Parte 1',
            'descripcion': 'Descripción de prueba',
            'tipo': Recurso.Tipo.APUNTE,
            'asignatura': self.asignatura_uno.pk,
        }
        datos.update(overrides)
        return datos

    def test_bloque1_detalle_enlaza_con_asignatura_preseleccionada(self):
        response = self.client.get(
            reverse('academic:asignatura_detail', args=[self.asignatura_uno.pk])
        )

        self.assertContains(
            response,
            f'{reverse("resources:recurso_create")}?asignatura={self.asignatura_uno.pk}',
        )

    def test_bloque1_formulario_preselecciona_asignatura_y_carrera(self):
        response = self.client.get(
            reverse('resources:recurso_create'),
            {'asignatura': self.asignatura_uno.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['form'].initial['asignatura'],
            self.asignatura_uno.pk,
        )
        self.assertEqual(
            str(response.context['form'].initial['carrera']),
            str(self.carrera.pk),
        )

    def test_bloque1_editar_agrupa_asignaturas_por_carrera(self):
        recurso = self.crear_recurso('Recurso para editar agrupado')

        response = self.client.get(
            reverse('resources:recurso_editar', args=[recurso.pk])
        )

        self.assertContains(response, f'<optgroup label="{self.carrera.nombre}">', html=False)

    def test_bloque2_duplicado_sin_confirmar_no_crea_recurso(self):
        existente = self.crear_recurso('Recurso existente duplicado')
        contenido = PDF_VALIDO
        self.crear_archivo(existente, contenido)
        total_inicial = Recurso.objects.count()

        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(
                titulo='Recurso duplicado nuevo',
                archivo=SimpleUploadedFile(
                    'duplicado.pdf',
                    contenido,
                    content_type='application/pdf',
                ),
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('confirmar_duplicado', response.context['form'].errors)
        self.assertEqual(Recurso.objects.count(), total_inicial)

    def test_bloque2_duplicado_confirmado_publica_el_recurso(self):
        existente = self.crear_recurso('Recurso existente confirmado')
        contenido = PDF_VALIDO
        self.crear_archivo(existente, contenido)
        total_inicial = Recurso.objects.count()

        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(
                titulo='Recurso duplicado confirmado',
                archivo=SimpleUploadedFile(
                    'duplicado.pdf',
                    contenido,
                    content_type='application/pdf',
                ),
                confirmar_duplicado='on',
            ),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Recurso.objects.count(), total_inicial + 1)
        recurso = Recurso.objects.get(titulo='Recurso duplicado confirmado')
        self.assertEqual(
            recurso.archivos.get().hash_sha256,
            hashlib.sha256(contenido).hexdigest(),
        )

    def test_bloque3_paginacion_conserva_filtros(self):
        for indice in range(13):
            self.crear_recurso(f'Recurso paginado {indice:02d}')

        response = self.client.get(
            reverse('core:search'),
            {'q': 'Recurso paginado', 'orden': 'recientes'},
        )

        contenido = response.content.decode()
        self.assertIn('page=2', contenido)
        self.assertIn('q=Recurso', contenido)
        self.assertIn('orden=recientes', contenido)

    def test_bloque5_filtro_por_ano_limita_resultados(self):
        primero = self.crear_recurso('Recurso del primer año', self.asignatura_uno)
        segundo = self.crear_recurso('Recurso del segundo año', self.asignatura_dos)

        response = self.client.get(reverse('core:search'), {'ano': self.ano_dos.pk})

        self.assertContains(response, segundo.titulo)
        self.assertNotContains(response, primero.titulo)
        self.assertContains(response, 'name="ano"')

    def test_bloque6_publica_videoclase_sin_archivo(self):
        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(
                titulo='Videoclase de prueba',
                tipo=Recurso.Tipo.VIDEOCLASE,
                url_externa='https://www.youtube.com/watch?v=abc123',
            ),
        )

        self.assertEqual(response.status_code, 302)
        recurso = Recurso.objects.get(titulo='Videoclase de prueba')
        self.assertEqual(recurso.tipo, Recurso.Tipo.VIDEOCLASE)
        self.assertEqual(recurso.url_externa, 'https://www.youtube.com/watch?v=abc123')
        self.assertEqual(recurso.archivos.count(), 0)

    def test_bloque6_videoclase_sin_enlace_falla(self):
        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(
                titulo='Videoclase sin enlace',
                tipo=Recurso.Tipo.VIDEOCLASE,
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('url_externa', response.context['form'].errors)
        self.assertFalse(Recurso.objects.filter(titulo='Videoclase sin enlace').exists())

    def test_bloque6_recurso_normal_rechaza_enlace_externo(self):
        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(
                titulo='Apunte con enlace',
                url_externa='https://www.youtube.com/watch?v=abc123',
                archivo=SimpleUploadedFile(
                    'apunte.pdf',
                    PDF_VALIDO,
                    content_type='application/pdf',
                ),
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('url_externa', response.context['form'].errors)
        self.assertFalse(Recurso.objects.filter(titulo='Apunte con enlace').exists())

    def test_bloque6_recurso_normal_sin_archivo_falla(self):
        response = self.client.post(
            reverse('resources:recurso_create'),
            self.datos_publicacion(titulo='Apunte sin archivo'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('archivo', response.context['form'].errors)
        self.assertFalse(Recurso.objects.filter(titulo='Apunte sin archivo').exists())

    def test_bloque6_detalle_muestra_enlace_y_no_descarga(self):
        recurso = Recurso.objects.create(
            titulo='Videoclase visible',
            descripcion='Videoclase de prueba',
            tipo=Recurso.Tipo.VIDEOCLASE,
            asignatura=self.asignatura_uno,
            autor=self.usuario,
            estado=Recurso.Estado.APROBADO,
            url_externa='https://www.youtube.com/watch?v=abc123',
        )

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )

        self.assertContains(response, 'Ver videoclase')
        self.assertNotContains(response, 'Descargar')
