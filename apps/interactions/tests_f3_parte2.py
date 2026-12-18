from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Coleccion, ColeccionRecurso
from apps.resources.models import Recurso
from apps.users.models import User


class ColeccionesTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='colecciones@example.com',
            username='colecciones',
            password='ClaveSegura123',
            first_name='Ana',
            last_name='Colecciones',
        )
        self.otro = User.objects.create_user(
            email='otro-colecciones@example.com',
            username='otro-colecciones',
            password='ClaveSegura123',
        )

        universidad = Universidad.objects.create(nombre='Universidad Colecciones', siglas='UC')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Colecciones',
            codigo='CC',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Cálculo I',
            codigo='CAL',
        )

        self.coleccion = Coleccion.objects.create(
            usuario=self.usuario,
            nombre='Final de Cálculo I',
            descripcion='Recursos para preparar el examen final',
            publica=False,
        )
        self.coleccion_ajena = Coleccion.objects.create(
            usuario=self.otro,
            nombre='Colección ajena',
            publica=True,
        )
        self.recurso = self.crear_recurso('Recurso de Cálculo')
        self.recurso_2 = self.crear_recurso('Ejercicios de Cálculo')
        self.recurso_3 = self.crear_recurso('Resumen de Cálculo')

    def crear_recurso(self, titulo, estado=Recurso.Estado.APROBADO):
        return Recurso.objects.create(
            titulo=titulo,
            descripcion=f'Descripción de {titulo}',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.otro,
            estado=estado,
        )

    def agregar(self, recurso=None):
        recurso = recurso or self.recurso
        return ColeccionRecurso.objects.create(
            coleccion=self.coleccion,
            recurso=recurso,
        )

    def test_slug_automatico_y_colision_resuelta(self):
        self.assertEqual(self.coleccion.slug, 'final-de-calculo-i')
        otra = Coleccion.objects.create(
            usuario=self.usuario,
            nombre='Final de Cálculo I',
        )
        self.assertEqual(otra.slug, 'final-de-calculo-i-1')

    def test_no_se_puede_repetir_recurso_en_coleccion(self):
        self.agregar()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.agregar()

    def test_lista_requiere_login(self):
        response = self.client.get(reverse('interactions:colecciones_list'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_lista_muestra_solo_colecciones_del_usuario(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('interactions:colecciones_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Final de Cálculo I')
        self.assertNotContains(response, 'Colección ajena')

    def test_detalle_publico_es_visible_para_anonimos_y_muestra_recursos(self):
        self.coleccion.publica = True
        self.coleccion.save(update_fields=['publica'])
        self.agregar()

        response = self.client.get(
            reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Final de Cálculo I')
        self.assertContains(response, 'Recursos para preparar el examen final')
        self.assertContains(response, self.usuario.nombre_visible)
        self.assertContains(response, self.recurso.titulo)
        self.assertContains(response, 'Compartir')
        self.assertContains(response, 'navigator.clipboard.writeText')
        self.assertNotContains(
            response,
            reverse('interactions:coleccion_editar', args=[self.coleccion.pk]),
        )
        self.assertNotContains(
            response,
            reverse('interactions:coleccion_borrar', args=[self.coleccion.pk]),
        )

    def test_detalle_privado_solo_es_visible_para_el_dueno(self):
        url = reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])

        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.otro)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.usuario)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            reverse('interactions:coleccion_editar', args=[self.coleccion.pk]),
        )
        self.assertContains(
            response,
            reverse('interactions:coleccion_borrar', args=[self.coleccion.pk]),
        )

    def test_crear_coleccion_asigna_usuario_y_redirige_al_detalle(self):
        self.client.force_login(self.usuario)

        response = self.client.post(
            reverse('interactions:coleccion_create'),
            {
                'nombre': 'Nueva colección pública',
                'descripcion': 'Descripción de prueba',
                'publica': 'on',
            },
        )

        coleccion = Coleccion.objects.get(nombre='Nueva colección pública')
        self.assertRedirects(
            response,
            reverse('interactions:coleccion_detalle', args=[coleccion.pk]),
        )
        self.assertEqual(coleccion.usuario, self.usuario)
        self.assertTrue(coleccion.publica)
        self.assertEqual(coleccion.slug, 'nueva-coleccion-publica')

    def test_editar_coleccion_solo_dueno(self):
        url = reverse('interactions:coleccion_editar', args=[self.coleccion.pk])
        self.client.force_login(self.otro)

        response = self.client.post(
            url,
            {'nombre': 'Intento ajeno', 'descripcion': '', 'publica': 'on'},
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.usuario)
        response = self.client.post(
            url,
            {
                'nombre': 'Final de Cálculo I actualizado',
                'descripcion': 'Nueva descripción',
                'publica': 'on',
            },
        )
        self.assertRedirects(
            response,
            reverse('interactions:coleccion_detalle', args=[self.coleccion.pk]),
        )
        self.coleccion.refresh_from_db()
        self.assertEqual(self.coleccion.nombre, 'Final de Cálculo I actualizado')
        self.assertEqual(self.coleccion.descripcion, 'Nueva descripción')
        self.assertTrue(self.coleccion.publica)
        self.assertEqual(self.coleccion.slug, 'final-de-calculo-i')

    def test_borrar_coleccion_solo_dueno(self):
        url = reverse('interactions:coleccion_borrar', args=[self.coleccion.pk])
        self.client.force_login(self.otro)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Coleccion.objects.filter(pk=self.coleccion.pk).exists())

        self.client.force_login(self.usuario)
        response = self.client.post(url)
        self.assertRedirects(response, reverse('interactions:colecciones_list'))
        self.assertFalse(Coleccion.objects.filter(pk=self.coleccion.pk).exists())
        self.assertTrue(Recurso.objects.filter(pk=self.recurso.pk).exists())

    def test_dueno_agrega_recursos_y_evita_duplicados(self):
        self.client.force_login(self.usuario)
        url = reverse(
            'interactions:agregar_a_coleccion',
            args=[self.coleccion.pk, self.recurso.pk],
        )

        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ColeccionRecurso.objects.filter(
                coleccion=self.coleccion,
                recurso=self.recurso,
            ).exists()
        )
        self.assertEqual(
            ColeccionRecurso.objects.get(
                coleccion=self.coleccion,
                recurso=self.recurso,
            ).orden,
            0,
        )

        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            ColeccionRecurso.objects.filter(
                coleccion=self.coleccion,
                recurso=self.recurso,
            ).count(),
            1,
        )

        self.client.post(
            reverse(
                'interactions:agregar_a_coleccion',
                args=[self.coleccion.pk, self.recurso_2.pk],
            )
        )
        self.assertEqual(self.coleccion.recursos.count(), 2)
        self.assertEqual(
            ColeccionRecurso.objects.get(
                coleccion=self.coleccion,
                recurso=self.recurso_2,
            ).orden,
            1,
        )

    def test_no_dueno_o_anonimo_no_puede_agregar(self):
        url = reverse(
            'interactions:agregar_a_coleccion',
            args=[self.coleccion.pk, self.recurso.pk],
        )
        self.assertEqual(self.client.post(url).status_code, 302)

        self.client.force_login(self.otro)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertFalse(
            ColeccionRecurso.objects.filter(coleccion=self.coleccion).exists()
        )

    def test_solo_se_pueden_agregar_recursos_aprobados(self):
        pendiente = self.crear_recurso('Recurso pendiente', estado=Recurso.Estado.PENDIENTE)
        self.client.force_login(self.usuario)

        response = self.client.post(
            reverse(
                'interactions:agregar_a_coleccion',
                args=[self.coleccion.pk, pendiente.pk],
            )
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            ColeccionRecurso.objects.filter(coleccion=self.coleccion).exists()
        )

    def test_quitar_recurso_solo_dueno(self):
        self.agregar()
        url = reverse(
            'interactions:quitar_de_coleccion',
            args=[self.coleccion.pk, self.recurso.pk],
        )

        self.client.force_login(self.otro)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(
            ColeccionRecurso.objects.filter(coleccion=self.coleccion).exists()
        )

        self.client.force_login(self.usuario)
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            ColeccionRecurso.objects.filter(coleccion=self.coleccion).exists()
        )

    def test_detalle_de_recurso_ofrece_anadir_a_coleccion_solo_logueado(self):
        url = reverse('resources:recurso_detalle', args=[self.recurso.pk])

        anonimo = self.client.get(url)
        self.assertNotContains(anonimo, 'Añadir a colección')

        self.client.force_login(self.usuario)
        response = self.client.get(url)
        self.assertContains(response, 'Añadir a colección')
        self.assertContains(response, self.coleccion.nombre)
        self.assertContains(response, 'Crear nueva')
        self.assertContains(
            response,
            reverse(
                'interactions:agregar_a_coleccion',
                args=[self.coleccion.pk, self.recurso.pk],
            ),
        )

    def test_navbar_muestra_mis_colecciones_logueado(self):
        self.client.force_login(self.usuario)
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'Mis colecciones')
        self.assertContains(response, reverse('interactions:colecciones_list'))

    def test_urls_literal_y_compatibilidad_de_interacciones(self):
        self.assertEqual(reverse('interactions:colecciones_list'), '/colecciones/')
        self.assertEqual(
            reverse('interactions:coleccion_create'),
            '/colecciones/nueva/',
        )
        self.assertEqual(
            reverse('interactions:agregar_a_coleccion', args=[1, 2]),
            '/colecciones/1/agregar/2/',
        )
        self.assertEqual(
            reverse('interactions:valorar', args=[1]),
            '/interacciones/1/valorar/',
        )
