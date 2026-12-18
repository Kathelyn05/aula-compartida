from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Reporte
from apps.resources.models import Recurso
from apps.users.models import User


class Bloque2ReportesYErroresTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email='autor-bloque2@example.com',
            username='autor-bloque2',
            password='ClaveSegura123',
        )
        self.otro = User.objects.create_user(
            email='otro-bloque2@example.com',
            username='otro-bloque2',
            password='ClaveSegura123',
        )
        universidad = Universidad.objects.create(nombre='Universidad Bloque2', siglas='UB2')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Bloque2',
            codigo='CB2',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='Primer año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Bloque2',
            codigo='AB2',
        )
        self.recurso = Recurso.objects.create(
            titulo='Recurso Bloque2',
            descripcion='Recurso para pruebas del bloque 2',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
        )

    def test_no_se_puede_duplicar_reporte_en_base_de_datos(self):
        Reporte.objects.create(
            recurso=self.recurso,
            usuario=self.otro,
            motivo=Reporte.Motivo.INCORRECTO,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Reporte.objects.create(
                    recurso=self.recurso,
                    usuario=self.otro,
                    motivo=Reporte.Motivo.INCORRECTO,
                )

        self.assertEqual(
            Reporte.objects.filter(
                recurso=self.recurso,
                usuario=self.otro,
                motivo=Reporte.Motivo.INCORRECTO,
            ).count(),
            1,
        )

    def test_reporte_duplicado_por_carrera_se_maneja_sin_error_500(self):
        self.client.force_login(self.otro)
        url = reverse('interactions:reportar', args=[self.recurso.pk])
        payload = {
            'motivo': Reporte.Motivo.INCORRECTO,
            'descripcion': 'Reporte concurrente',
        }

        with patch(
            'apps.interactions.views.Reporte.objects.create',
            side_effect=IntegrityError('duplicate key'),
        ):
            response = self.client.post(url, payload, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ya reportaste este recurso')
        self.assertFalse(Reporte.objects.exists())

    def test_reporte_secuencial_duplicado_muestra_aviso(self):
        self.client.force_login(self.otro)
        url = reverse('interactions:reportar', args=[self.recurso.pk])
        payload = {'motivo': Reporte.Motivo.DUPLICADO, 'descripcion': ''}

        self.client.post(url, payload)
        response = self.client.post(url, payload, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ya reportaste este recurso')
        self.assertEqual(
            Reporte.objects.filter(
                recurso=self.recurso,
                usuario=self.otro,
                motivo=Reporte.Motivo.DUPLICADO,
            ).count(),
            1,
        )

    def test_reporte_con_otro_motivo_si_se_permite(self):
        self.client.force_login(self.otro)
        url = reverse('interactions:reportar', args=[self.recurso.pk])

        self.client.post(url, {'motivo': Reporte.Motivo.INCORRECTO})
        self.client.post(url, {'motivo': Reporte.Motivo.DERECHOS})

        self.assertEqual(
            Reporte.objects.filter(recurso=self.recurso, usuario=self.otro).count(),
            2,
        )

    def test_recurso_inexistente_en_interacciones_devuelve_404(self):
        self.client.force_login(self.otro)
        recurso_inexistente = 999999
        urls = [
            reverse('interactions:valorar', args=[recurso_inexistente]),
            reverse('interactions:comentar', args=[recurso_inexistente]),
            reverse('interactions:toggle_favorito', args=[recurso_inexistente]),
            reverse('interactions:reportar', args=[recurso_inexistente]),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.post(url, {'puntuacion': 5})
                self.assertEqual(response.status_code, 404)
