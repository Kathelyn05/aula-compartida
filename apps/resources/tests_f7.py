from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Recurso
from apps.users.models import User


class AvalProfesorTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-f7@example.com',
            username='autor-f7',
            password='ClaveSegura123',
        )
        self.profesor = User.objects.create_user(
            email='profesor-f7@example.com',
            username='profesor-f7',
            password='ClaveSegura123',
            rol=User.Rol.PROFESOR,
        )
        self.otro_profesor = User.objects.create_user(
            email='profesor2-f7@example.com',
            username='profesor2-f7',
            password='ClaveSegura123',
            rol=User.Rol.PROFESOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad F7', siglas='UF7')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera F7',
            codigo='CF7',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura F7',
            codigo='ASF7',
        )

    def crear_recurso(self, titulo='Recurso F7', estado=Recurso.Estado.APROBADO, autor=None):
        return Recurso.objects.create(
            titulo=titulo,
            descripcion='Recurso de prueba F7',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=autor or self.autor,
            estado=estado,
        )

    def test_rol_profesor_expone_propiedad_y_no_es_moderador(self):
        self.assertTrue(self.profesor.es_profesor)
        self.assertFalse(self.profesor.es_moderador)
        self.assertFalse(self.profesor.es_administrador)
        self.assertFalse(self.autor.es_profesor)

    def test_profesor_puede_avalar_recurso(self):
        recurso = self.crear_recurso()
        self.client.force_login(self.profesor)

        response = self.client.post(
            reverse('resources:avalar_recurso', args=[recurso.pk])
        )

        self.assertRedirects(
            response,
            reverse('resources:recurso_detalle', args=[recurso.pk]),
        )
        recurso.refresh_from_db()
        self.assertEqual(recurso.avalado_por, self.profesor)
        self.assertIsNotNone(recurso.fecha_avalado)

    def test_url_alternativa_avalar_apunta_a_la_misma_vista(self):
        self.assertEqual(
            reverse('resources:avalar', args=[1]),
            reverse('resources:avalar_recurso', args=[1]),
        )

    def test_recurso_ya_avalado_no_se_modifica(self):
        recurso = self.crear_recurso()
        fecha_original = timezone.now() - timedelta(days=1)
        recurso.avalado_por = self.profesor
        recurso.fecha_avalado = fecha_original
        recurso.save(update_fields=['avalado_por', 'fecha_avalado'])

        self.client.force_login(self.otro_profesor)
        response = self.client.post(
            reverse('resources:avalar_recurso', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 302)
        recurso.refresh_from_db()
        self.assertEqual(recurso.avalado_por, self.profesor)
        self.assertEqual(recurso.fecha_avalado, fecha_original)

    def test_profesor_no_puede_avalar_recurso_propio(self):
        recurso = self.crear_recurso(autor=self.profesor)
        self.client.force_login(self.profesor)

        response = self.client.post(
            reverse('resources:avalar_recurso', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 403)
        recurso.refresh_from_db()
        self.assertIsNone(recurso.avalado_por)
        self.assertIsNone(recurso.fecha_avalado)

    def test_profesor_no_puede_avalar_recurso_no_aprobado(self):
        self.client.force_login(self.profesor)

        for estado in (
            Recurso.Estado.PENDIENTE,
            Recurso.Estado.RECHAZADO,
            Recurso.Estado.RETIRADO,
        ):
            recurso = self.crear_recurso(
                titulo=f'Recurso {estado} F7',
                estado=estado,
            )
            with self.subTest(estado=estado):
                response = self.client.post(
                    reverse('resources:avalar_recurso', args=[recurso.pk])
                )
                self.assertEqual(response.status_code, 403)
                recurso.refresh_from_db()
                self.assertIsNone(recurso.avalado_por)
                self.assertIsNone(recurso.fecha_avalado)

    def test_editar_recurso_avalado_limpia_aval_al_volver_a_revision(self):
        recurso = self.crear_recurso(titulo='Recurso avalado editable F7')
        recurso.avalado_por = self.profesor
        recurso.fecha_avalado = timezone.now()
        recurso.save(update_fields=['avalado_por', 'fecha_avalado'])
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('resources:recurso_editar', args=[recurso.pk]),
            {
                'titulo': recurso.titulo,
                'descripcion': 'Descripción modificada F7',
                'tipo': Recurso.Tipo.APUNTE,
                'asignatura': self.asignatura.pk,
            },
        )

        self.assertRedirects(
            response,
            reverse('resources:recurso_detalle', args=[recurso.pk]),
        )
        recurso.refresh_from_db()
        self.assertEqual(recurso.estado, Recurso.Estado.PENDIENTE)
        self.assertIsNone(recurso.avalado_por)
        self.assertIsNone(recurso.fecha_avalado)

    def test_detalle_no_muestra_boton_avalar_recurso_propio_ni_no_aprobado(self):
        propio_aprobado = self.crear_recurso(
            titulo='Recurso propio aprobado F7',
            autor=self.profesor,
        )
        propio_pendiente = self.crear_recurso(
            titulo='Recurso propio pendiente F7',
            estado=Recurso.Estado.PENDIENTE,
            autor=self.profesor,
        )
        self.client.force_login(self.profesor)

        for recurso in (propio_aprobado, propio_pendiente):
            with self.subTest(recurso=recurso.titulo):
                response = self.client.get(
                    reverse('resources:recurso_detalle', args=[recurso.pk])
                )
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'Avalar este recurso')
                self.assertNotContains(
                    response,
                    reverse('resources:avalar_recurso', args=[recurso.pk]),
                )

    def test_usuario_normal_no_puede_avalar(self):
        recurso = self.crear_recurso()
        self.client.force_login(self.autor)

        response = self.client.post(
            reverse('resources:avalar_recurso', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 403)
        recurso.refresh_from_db()
        self.assertIsNone(recurso.avalado_por)

    def test_anonimo_redirige_al_login(self):
        recurso = self.crear_recurso()

        response = self.client.post(
            reverse('resources:avalar_recurso', args=[recurso.pk])
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)
        recurso.refresh_from_db()
        self.assertIsNone(recurso.avalado_por)

    def test_detalle_muestra_aval_y_boton_segun_usuario(self):
        recurso = self.crear_recurso(titulo='Recurso avalable F7')

        self.client.force_login(self.profesor)
        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )
        self.assertContains(response, 'Avalar este recurso')
        self.assertContains(
            response,
            reverse('resources:avalar_recurso', args=[recurso.pk]),
        )
        self.assertNotContains(response, 'Avalado por el profesor')

        self.client.force_login(self.autor)
        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )
        self.assertNotContains(response, 'Avalar este recurso')

        recurso.avalado_por = self.profesor
        recurso.fecha_avalado = timezone.now()
        recurso.save(update_fields=['avalado_por', 'fecha_avalado'])

        self.client.logout()
        response = self.client.get(
            reverse('resources:recurso_detalle', args=[recurso.pk])
        )
        self.assertContains(
            response,
            f'Avalado por el profesor {self.profesor.nombre_visible}',
        )
        self.assertNotContains(response, 'Avalar este recurso')

    def test_busqueda_filtra_solo_recursos_avalados(self):
        avalado = self.crear_recurso(titulo='Recurso avalado F7')
        avalado.avalado_por = self.profesor
        avalado.fecha_avalado = timezone.now()
        avalado.save(update_fields=['avalado_por', 'fecha_avalado'])
        self.crear_recurso(titulo='Recurso sin aval F7')

        response = self.client.get(reverse('core:search'), {'avalados': '1'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recurso avalado F7')
        self.assertNotContains(response, 'Recurso sin aval F7')
        self.assertEqual(response.context['filtros']['avalados'], '1')

    def test_home_muestra_recursos_avalados(self):
        recurso = self.crear_recurso(titulo='Recurso avalado en inicio F7')
        recurso.avalado_por = self.profesor
        recurso.fecha_avalado = timezone.now()
        recurso.save(update_fields=['avalado_por', 'fecha_avalado'])

        response = self.client.get(reverse('core:home'))

        self.assertContains(response, 'Recursos avalados por profesores')
        self.assertContains(response, 'Recurso avalado en inicio F7')
