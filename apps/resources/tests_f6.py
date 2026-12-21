from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Archivo, Recurso
from apps.users.models import User


class VistaPreviaArchivosTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-f6@example.com',
            username='autor-f6',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad F6', siglas='UF6')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera F6',
            codigo='CF6',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura F6',
            codigo='ASF6',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso F6',
            descripcion='Recurso de prueba F6',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        self.archivo = self.crear_archivo('guia.pdf')

    def crear_archivo(self, nombre):
        return Archivo.objects.create(
            recurso=self.recurso,
            archivo=f'recursos/2026/01/{nombre}',
            nombre_original=nombre,
            tipo_mime='application/octet-stream',
            tamano_bytes=1024,
            hash_sha256='a' * 64,
            es_vigente=True,
        )

    def test_detalle_muestra_vista_previa_de_pdf(self):
        response = self.client.get(
            reverse('resources:recurso_detalle', args=[self.recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<details')
        self.assertContains(response, 'Vista previa')
        self.assertContains(response, '<iframe')
        self.assertContains(response, 'title="Vista previa del PDF"')
        self.assertContains(response, f'src="{self.archivo.archivo.url}"')
        self.assertContains(response, 'h-64')
        self.assertContains(response, 'sm:h-96')

    def test_detalle_muestra_vista_previa_de_imagen(self):
        self.archivo.delete()
        archivo = self.crear_archivo('portada.PNG')

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[self.recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Vista previa')
        self.assertContains(response, f'<img src="{archivo.archivo.url}"')
        self.assertContains(response, 'max-w-full')
        self.assertNotContains(response, 'application/pdf')

    def test_detalle_no_muestra_vista_previa_de_office(self):
        self.archivo.delete()
        archivo = self.crear_archivo('documento.docx')

        response = self.client.get(
            reverse('resources:recurso_detalle', args=[self.recurso.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Descargar')
        self.assertNotContains(response, 'Vista previa')
        self.assertNotContains(response, 'application/pdf')
        self.assertNotContains(response, '<embed')
        self.assertNotContains(response, '<iframe')
        self.assertNotContains(response, archivo.archivo.url)

    def test_propiedades_de_tipo_de_archivo(self):
        self.assertTrue(self.archivo.es_pdf)
        self.assertFalse(self.archivo.es_imagen)

        imagen = Archivo(nombre_original='foto.JPEG')
        self.assertTrue(imagen.es_imagen)
        self.assertFalse(imagen.es_pdf)

        office = Archivo(nombre_original='presentacion.pptx')
        self.assertFalse(office.es_imagen)
        self.assertFalse(office.es_pdf)
