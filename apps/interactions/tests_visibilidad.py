from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import (
    Coleccion,
    ColeccionRecurso,
    Comentario,
    Favorito,
    Reporte,
    Valoracion,
)
from apps.resources.models import Recurso
from apps.users.models import User


class InteraccionesRecursoPendienteTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='interacciones@example.com',
            username='interacciones',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad Interacciones', siglas='UI')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Interacciones',
            codigo='CI',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Interacciones',
            codigo='ASI',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso pendiente para interacciones',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.PENDIENTE,
        )
        self.client.force_login(self.usuario)

    def test_no_se_puede_comentar_recurso_pendiente(self):
        response = self.client.post(
            reverse('interactions:comentar', args=[self.recurso.pk]),
            {'texto': 'Comentario de prueba'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Comentario.objects.exists())

    def test_no_se_puede_valorar_recurso_pendiente(self):
        response = self.client.post(
            reverse('interactions:valorar', args=[self.recurso.pk]),
            {'puntuacion': 5},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Valoracion.objects.exists())

    def test_no_se_puede_marcar_favorito_recurso_pendiente(self):
        response = self.client.post(
            reverse('interactions:toggle_favorito', args=[self.recurso.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Favorito.objects.exists())

    def test_no_se_puede_reportar_recurso_pendiente(self):
        response = self.client.post(
            reverse('interactions:reportar', args=[self.recurso.pk]),
            {'motivo': Reporte.Motivo.INCORRECTO, 'descripcion': 'Prueba'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Reporte.objects.exists())


class ListadosVisibilidadTests(TestCase):
    def setUp(self):
        self.duena = User.objects.create_user(
            email='duena-visibilidad@example.com',
            username='duena-visibilidad',
            password='ClaveSegura123',
        )
        self.autor = User.objects.create_user(
            email='autor-visibilidad@example.com',
            username='autor-visibilidad',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador-visibilidad@example.com',
            username='moderador-visibilidad',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )
        universidad = Universidad.objects.create(
            nombre='Universidad Visibilidad Listados',
            siglas='UVL',
        )
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Visibilidad Listados',
            codigo='CVL',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Visibilidad Listados',
            codigo='AVL',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso retirado de listados',
            descripcion='No debe mostrarse a visitantes',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        self.coleccion = Coleccion.objects.create(
            usuario=self.duena,
            nombre='Colección pública de visibilidad',
            publica=True,
        )
        ColeccionRecurso.objects.create(
            coleccion=self.coleccion,
            recurso=self.recurso,
        )
        Favorito.objects.create(usuario=self.duena, recurso=self.recurso)
        Favorito.objects.create(usuario=self.autor, recurso=self.recurso)

    def test_coleccion_publica_oculta_recurso_no_aprobado_a_visitantes(self):
        for estado in (
            Recurso.Estado.PENDIENTE,
            Recurso.Estado.RECHAZADO,
            Recurso.Estado.RETIRADO,
        ):
            self.recurso.estado = estado
            self.recurso.save(update_fields=['estado'])
            with self.subTest(estado=estado):
                response = self.client.get(
                    reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])
                )
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, self.recurso.titulo)
                self.assertEqual(len(response.context['elementos']), 0)

                self.client.force_login(self.moderador)
                response = self.client.get(
                    reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])
                )
                self.assertContains(response, self.recurso.titulo)
                self.assertEqual(len(response.context['elementos']), 1)
                self.client.logout()

    def test_coleccion_publica_oculta_recurso_ajeno_no_aprobado_a_la_duena(self):
        self.recurso.estado = Recurso.Estado.RETIRADO
        self.recurso.save(update_fields=['estado'])
        self.client.force_login(self.duena)

        response = self.client.get(
            reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.recurso.titulo)
        self.assertEqual(len(response.context['elementos']), 0)

        self.client.force_login(self.autor)
        response = self.client.get(
            reverse('interactions:coleccion_detalle', args=[self.coleccion.pk])
        )
        self.assertContains(response, self.recurso.titulo)

    def test_favoritos_oculta_recurso_ajeno_no_aprobado(self):
        self.recurso.estado = Recurso.Estado.RETIRADO
        self.recurso.save(update_fields=['estado'])
        self.client.force_login(self.duena)

        response = self.client.get(reverse('mis_favoritos'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.recurso.titulo)
        self.assertEqual(list(response.context['favoritos']), [])

        self.client.force_login(self.autor)
        response = self.client.get(reverse('mis_favoritos'))
        self.assertContains(response, self.recurso.titulo)
