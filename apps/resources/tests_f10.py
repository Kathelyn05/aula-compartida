from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Etiqueta, Recurso
from apps.users.models import User


class EtiquetasYCursoAcademicTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='autor-f10@example.com',
            username='autorf10',
            password='ClaveSegura123',
        )

        universidad = Universidad.objects.create(
            nombre='Universidad F10',
            siglas='UF10',
        )
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera F10',
            codigo='CF10',
        )
        ano = AnoAcademico.objects.create(
            carrera=carrera,
            numero=1,
            nombre='1º año',
        )
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura F10',
            codigo='ASF10',
        )
        self.client.force_login(self.usuario)

    def crear_recurso(
        self,
        titulo='Recurso F10',
        curso_academico='',
        estado=Recurso.Estado.APROBADO,
    ):
        return Recurso.objects.create(
            titulo=titulo,
            descripcion='Descripción de prueba F10',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=estado,
            curso_academico=curso_academico,
        )

    def test_etiqueta_genera_slug_automaticamente_y_evita_colisiones(self):
        etiqueta = Etiqueta.objects.create(nombre='Tema 3 Parcial')
        etiqueta_colision = Etiqueta.objects.create(nombre='Tema-3 Parcial')

        self.assertEqual(etiqueta.slug, 'tema-3-parcial')
        self.assertEqual(etiqueta_colision.slug, 'tema-3-parcial-1')

    def test_publicar_recurso_guarda_curso_y_etiquetas(self):
        tema = Etiqueta.objects.create(nombre='Tema 3')
        parcial = Etiqueta.objects.create(nombre='Parcial')

        formulario = self.client.get(reverse('resources:recurso_create'))
        self.assertContains(formulario, 'name="curso_academico"')
        self.assertContains(formulario, 'name="etiquetas"')

        response = self.client.post(
            reverse('resources:recurso_create'),
            {
                'titulo': 'Videoclase etiquetada F10',
                'descripcion': 'Contenido de prueba',
                'tipo': Recurso.Tipo.VIDEOCLASE,
                'asignatura': self.asignatura.pk,
                'curso_academico': '2024-2025',
                'etiquetas': [tema.pk, parcial.pk],
                'url_externa': 'https://www.youtube.com/watch?v=abc123',
            },
        )

        self.assertEqual(response.status_code, 302)
        recurso = Recurso.objects.get(titulo='Videoclase etiquetada F10')
        self.assertEqual(recurso.estado, Recurso.Estado.PENDIENTE)
        self.assertEqual(recurso.curso_academico, '2024-2025')
        self.assertEqual(
            set(recurso.etiquetas.values_list('nombre', flat=True)),
            {'Tema 3', 'Parcial'},
        )

        detalle = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )
        self.assertContains(detalle, 'Curso académico')
        self.assertContains(detalle, '2024-2025')
        self.assertContains(detalle, 'Tema 3')
        self.assertContains(
            detalle,
            f'href="/buscar/?etiqueta={tema.slug}"',
        )

    def test_curso_academico_con_formato_invalido_es_rechazado(self):
        response = self.client.post(
            reverse('resources:recurso_create'),
            {
                'titulo': 'Videoclase curso inválido F10',
                'descripcion': 'Contenido de prueba',
                'tipo': Recurso.Tipo.VIDEOCLASE,
                'asignatura': self.asignatura.pk,
                'curso_academico': '2024',
                'url_externa': 'https://www.youtube.com/watch?v=abc123',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('curso_academico', response.context['form'].errors)
        self.assertFalse(
            Recurso.objects.filter(titulo='Videoclase curso inválido F10').exists()
        )

    def test_busqueda_filtra_por_etiqueta_y_curso(self):
        tema = Etiqueta.objects.create(nombre='Tema 3')
        otro_tema = Etiqueta.objects.create(nombre='Tema 4')

        recurso_curso_actual = self.crear_recurso(
            titulo='Recurso curso actual F10',
            curso_academico='2024-2025',
        )
        recurso_curso_actual.etiquetas.add(tema)
        recurso_otro_curso = self.crear_recurso(
            titulo='Recurso otro curso F10',
            curso_academico='2023-2024',
        )
        recurso_otro_curso.etiquetas.add(otro_tema)
        self.crear_recurso(titulo='Recurso sin curso F10')
        recurso_pendiente = self.crear_recurso(
            titulo='Recurso pendiente curso F10',
            curso_academico='2022-2023',
            estado=Recurso.Estado.PENDIENTE,
        )
        recurso_pendiente.etiquetas.add(tema)

        por_etiqueta = self.client.get(
            reverse('core:search'),
            {'etiqueta': tema.slug},
        )
        self.assertEqual(por_etiqueta.status_code, 200)
        self.assertContains(por_etiqueta, 'Recurso curso actual F10')
        self.assertNotContains(por_etiqueta, 'Recurso otro curso F10')
        self.assertNotContains(por_etiqueta, 'Recurso sin curso F10')
        self.assertNotContains(por_etiqueta, 'Recurso pendiente curso F10')

        por_curso = self.client.get(
            reverse('core:search'),
            {'curso': '2024-2025'},
        )
        self.assertEqual(por_curso.status_code, 200)
        self.assertContains(por_curso, 'Recurso curso actual F10')
        self.assertNotContains(por_curso, 'Recurso otro curso F10')
        self.assertNotContains(por_curso, 'Recurso sin curso F10')

        context = por_curso.context
        self.assertEqual(context['filtros']['curso'], '2024-2025')
        self.assertEqual(
            set(context['cursos']),
            {'2024-2025', '2023-2024'},
        )
        self.assertEqual(
            {etiqueta.slug for etiqueta in context['etiquetas']},
            {tema.slug, otro_tema.slug},
        )

    def test_editar_recurso_actualiza_curso_y_etiquetas(self):
        etiqueta_original = Etiqueta.objects.create(nombre='Original')
        etiqueta_nueva = Etiqueta.objects.create(nombre='Nueva')
        recurso = self.crear_recurso(
            titulo='Recurso editable F10',
            curso_academico='2024-2025',
        )
        recurso.etiquetas.add(etiqueta_original)

        response = self.client.post(
            reverse('resources:recurso_editar', args=[recurso.pk]),
            {
                'titulo': 'Recurso editable F10',
                'descripcion': 'Descripción actualizada',
                'tipo': Recurso.Tipo.APUNTE,
                'asignatura': self.asignatura.pk,
                'curso_academico': '2024-2025',
                'etiquetas': [etiqueta_nueva.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        recurso.refresh_from_db()
        self.assertEqual(recurso.curso_academico, '2024-2025')
        self.assertEqual(
            list(recurso.etiquetas.values_list('nombre', flat=True)),
            ['Nueva'],
        )
        self.assertEqual(recurso.estado, Recurso.Estado.PENDIENTE)
