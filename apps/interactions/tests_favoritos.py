from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Favorito
from apps.resources.models import Recurso
from apps.users.models import User


class FavoritosListViewTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='favoritos@example.com',
            username='favoritos',
            password='ClaveSegura123',
            first_name='Usuario',
            last_name='Favoritos',
        )
        self.otro = User.objects.create_user(
            email='otro-favoritos@example.com',
            username='otro-favoritos',
            password='ClaveSegura123',
        )

        universidad = Universidad.objects.create(nombre='Universidad Favoritos', siglas='UF')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Favoritos',
            codigo='CF',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Favoritos',
            codigo='ASF',
        )

        self.recurso = Recurso.objects.create(
            titulo='Recurso favorito de prueba',
            descripcion='Descripción del recurso favorito',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.otro,
            estado=Recurso.Estado.APROBADO,
        )
        self.recurso_ajeno = Recurso.objects.create(
            titulo='Recurso favorito ajeno',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.otro,
            estado=Recurso.Estado.APROBADO,
        )
        Favorito.objects.create(recurso=self.recurso, usuario=self.usuario)
        Favorito.objects.create(recurso=self.recurso_ajeno, usuario=self.otro)

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse('mis_favoritos'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_usuario_ve_solo_sus_favoritos(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('mis_favoritos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.recurso.titulo)
        self.assertNotContains(response, self.recurso_ajeno.titulo)
        self.assertEqual(list(response.context['favoritos']), [self.usuario.favoritos.get()])

    def test_estado_vacio(self):
        Favorito.objects.filter(usuario=self.usuario).delete()
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('mis_favoritos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Aún no tienes favoritos')

    def test_quitar_favorito_desde_la_pagina(self):
        self.client.force_login(self.usuario)

        response = self.client.post(
            reverse('interactions:toggle_favorito', args=[self.recurso.pk]),
            {'next': reverse('mis_favoritos')},
        )

        self.assertRedirects(response, reverse('mis_favoritos'))
        self.assertFalse(
            Favorito.objects.filter(recurso=self.recurso, usuario=self.usuario).exists()
        )
