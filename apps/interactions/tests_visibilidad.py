from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Favorito, Reporte, Valoracion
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
