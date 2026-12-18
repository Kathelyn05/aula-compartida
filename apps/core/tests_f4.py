from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Etiqueta, Recurso
from apps.users.models import User


class BusquedaFullTextTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-f4@example.com',
            username='autor-f4',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad F4', siglas='UF4')
        self.carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera F4',
            codigo='CF4',
        )
        self.ano = AnoAcademico.objects.create(
            carrera=self.carrera,
            numero=1,
            nombre='1º año',
        )
        self.calculo_uno = Asignatura.objects.create(
            ano=self.ano,
            nombre='Cálculo I',
            codigo='CAL1-F4',
        )
        self.calculo_dos = Asignatura.objects.create(
            ano=self.ano,
            nombre='Cálculo II',
            codigo='CAL2-F4',
        )
        self.fisica = Asignatura.objects.create(
            ano=self.ano,
            nombre='Física I',
            codigo='FIS1-F4',
        )

    def crear_recurso(self, titulo, **kwargs):
        defaults = {
            'descripcion': '',
            'tipo': Recurso.Tipo.APUNTE,
            'asignatura': self.calculo_uno,
            'autor': self.autor,
            'estado': Recurso.Estado.APROBADO,
        }
        defaults.update(kwargs)
        return Recurso.objects.create(titulo=titulo, **defaults)

    def test_busqueda_sin_tildes_encuentra_titulo_con_tildes(self):
        calculo_uno = self.crear_recurso('Cálculo I', asignatura=self.calculo_uno)
        calculo_dos = self.crear_recurso('Cálculo II', asignatura=self.calculo_dos)
        algebra = self.crear_recurso(
            'Álgebra Lineal',
            asignatura=self.fisica,
        )

        response = self.client.get(reverse('core:search'), {'q': 'calculo'})

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual(
            {r.pk for r in resultados},
            {calculo_uno.pk, calculo_dos.pk},
        )
        self.assertNotIn(algebra.pk, {r.pk for r in resultados})

    def test_busqueda_de_varias_palabras_respeta_todos_los_terminos(self):
        calculo_uno = self.crear_recurso('Cálculo I', asignatura=self.calculo_uno)
        calculo_dos = self.crear_recurso('Cálculo II', asignatura=self.calculo_dos)

        response = self.client.get(
            reverse('core:search'),
            {'q': 'calculo II'},
        )

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual([r.pk for r in resultados], [calculo_dos.pk])

    def test_busqueda_encuentra_en_descripcion_y_asignatura(self):
        por_descripcion = self.crear_recurso(
            'Guía de derivadas',
            descripcion='Ejercicios de cálculo diferencial.',
            asignatura=self.calculo_uno,
        )
        por_asignatura = self.crear_recurso(
            'Material complementario',
            asignatura=self.calculo_dos,
        )

        response_descripcion = self.client.get(
            reverse('core:search'),
            {'q': 'calculo diferencial'},
        )
        self.assertContains(response_descripcion, por_descripcion.titulo)

        response_asignatura = self.client.get(
            reverse('core:search'),
            {'q': 'calculo ii'},
        )
        self.assertContains(response_asignatura, por_asignatura.titulo)

    def test_busqueda_sin_resultados_muestra_estado_vacio(self):
        self.crear_recurso('Cálculo I')

        response = self.client.get(
            reverse('core:search'),
            {'q': 'material inexistente xyz'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No se encontraron recursos con esos filtros.')
        self.assertFalse(list(response.context['recursos']))

    def test_busqueda_combina_con_filtros_actuales(self):
        examen = self.crear_recurso(
            'Cálculo I examen',
            tipo=Recurso.Tipo.EXAMEN,
            curso_academico='2025-2026',
        )
        apunte = self.crear_recurso(
            'Cálculo I apuntes',
            tipo=Recurso.Tipo.APUNTE,
            curso_academico='2024-2025',
        )
        etiqueta = Etiqueta.objects.create(nombre='Derivadas F4')
        examen.etiquetas.add(etiqueta)

        response = self.client.get(
            reverse('core:search'),
            {
                'q': 'calculo',
                'tipo': Recurso.Tipo.EXAMEN,
                'asignatura': self.calculo_uno.pk,
                'curso': '2025-2026',
                'etiqueta': etiqueta.slug,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, examen.titulo)
        self.assertNotContains(response, apunte.titulo)

    def test_busqueda_con_q_ordena_por_relevancia(self):
        en_descripcion = self.crear_recurso(
            'Material de repaso',
            descripcion='Cálculo diferencial para principiantes.',
        )
        en_titulo = self.crear_recurso(
            'Cálculo diferencial',
            descripcion='Guía de estudio.',
        )

        response = self.client.get(
            reverse('core:search'),
            {'q': 'calculo diferencial'},
        )

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual([r.pk for r in resultados], [en_titulo.pk, en_descripcion.pk])
        self.assertGreater(resultados[0].rank, resultados[1].rank)

    def test_busqueda_sin_q_mantiene_orden_por_fecha(self):
        antiguo = self.crear_recurso('Recurso antiguo F4')
        reciente = self.crear_recurso('Recurso reciente F4')

        response = self.client.get(reverse('core:search'))

        self.assertEqual(response.status_code, 200)
        resultados = list(response.context['recursos'])
        self.assertEqual([r.pk for r in resultados], [reciente.pk, antiguo.pk])
