from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Reporte
from apps.resources.models import Recurso
from apps.users.models import User


class SeguridadS6InteraccionesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.usuario = User.objects.create_user(
            email='s6-interacciones@example.com',
            username='s6-interacciones',
            password='ClaveSegura123',
        )
        self.autor = User.objects.create_user(
            email='s6-autor@example.com',
            username='s6-autor',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad S6', siglas='US6')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera S6',
            codigo='CS6',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura S6',
            codigo='AS6',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso S6',
            descripcion='Recurso para pruebas de rate limit',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )
        self.client.force_login(self.usuario)

    def test_comentarios_exceden_el_limite_y_devuelven_429(self):
        url = reverse('interactions:comentar', args=[self.recurso.pk])
        for indice in range(20):
            response = self.client.post(url, {'texto': f'Comentario {indice}'})
            self.assertEqual(response.status_code, 302)

        response = self.client.post(url, {'texto': 'Comentario sobrante'})

        self.assertEqual(response.status_code, 429)

    def test_reportes_exceden_el_limite_y_devuelven_429(self):
        url = reverse('interactions:reportar', args=[self.recurso.pk])
        for _ in range(10):
            response = self.client.post(
                url,
                {'motivo': Reporte.Motivo.OTRO, 'descripcion': 'Reporte de prueba'},
            )
            self.assertEqual(response.status_code, 302)

        response = self.client.post(
            url,
            {'motivo': Reporte.Motivo.OTRO, 'descripcion': 'Reporte sobrante'},
        )

        self.assertEqual(response.status_code, 429)
