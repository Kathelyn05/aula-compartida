from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Reporte
from apps.resources.models import Recurso
from apps.users.models import User


class ModeracionTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='usuario@example.com',
            username='usuario',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador@example.com',
            username='moderador',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )

        universidad = Universidad.objects.create(nombre='Universidad Moderación', siglas='UM')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Moderación',
            codigo='CM',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Moderación',
            codigo='ASM',
        )

        self.recurso = Recurso.objects.create(
            titulo='Recurso pendiente de moderación',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.PENDIENTE,
        )

    def test_usuario_normal_no_puede_entrar_al_panel(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 403)

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_moderador_ve_el_panel(self):
        self.client.force_login(self.moderador)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recurso pendiente de moderación')

    def test_moderador_puede_aprobar_recurso(self):
        self.client.force_login(self.moderador)

        response = self.client.post(reverse('moderation:aprobar', args=[self.recurso.pk]))

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.APROBADO)
        self.assertEqual(self.recurso.motivo_moderacion, '')

    def test_moderador_puede_rechazar_con_motivo(self):
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:rechazar', args=[self.recurso.pk]),
            {'motivo': 'El archivo no corresponde a la asignatura.'},
        )

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.RECHAZADO)
        self.assertEqual(
            self.recurso.motivo_moderacion,
            'El archivo no corresponde a la asignatura.',
        )

    def test_moderador_puede_retirar_recurso(self):
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:retirar', args=[self.recurso.pk]),
            {'motivo': 'Posible infracción de derechos de autor.'},
        )

        self.recurso.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(self.recurso.estado, Recurso.Estado.RETIRADO)
        self.assertEqual(
            self.recurso.motivo_moderacion,
            'Posible infracción de derechos de autor.',
        )

    def test_usuario_normal_no_puede_aprobar(self):
        self.client.force_login(self.usuario)

        response = self.client.post(reverse('moderation:aprobar', args=[self.recurso.pk]))

        self.recurso.refresh_from_db()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.recurso.estado, Recurso.Estado.PENDIENTE)

    def test_moderador_puede_resolver_reporte(self):
        reporte = Reporte.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            motivo=Reporte.Motivo.INCORRECTO,
            descripcion='Falta información.',
        )
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:resolver_reporte', args=[reporte.pk])
        )

        reporte.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertEqual(reporte.estado, Reporte.Estado.RESUELTO)

    def test_moderador_puede_ocultar_comentario(self):
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario ofensivo.',
        )
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:ocultar_comentario', args=[comentario.pk])
        )

        comentario.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertFalse(comentario.activo)

    def test_dashboard_muestra_comentarios_activos_para_moderacion(self):
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario visible para revisión.',
        )
        self.client.force_login(self.moderador)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertContains(response, 'Comentarios reportados')
        self.assertContains(response, comentario.texto)
        self.assertContains(response, 'Mantener visible')

    def test_comentario_oculto_desaparece_del_panel_y_del_detalle(self):
        self.recurso.estado = Recurso.Estado.APROBADO
        self.recurso.save(update_fields=['estado'])
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario que será ocultado.',
        )
        self.client.force_login(self.moderador)

        self.client.post(reverse('moderation:ocultar_comentario', args=[comentario.pk]))

        panel = self.client.get(reverse('moderation:dashboard'))
        detalle = self.client.get(reverse('resources:recurso_detalle', args=[self.recurso.pk]))
        self.assertNotContains(panel, comentario.texto)
        self.assertNotContains(detalle, comentario.texto)

    def test_moderador_puede_mantener_comentario_visible(self):
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario que se mantiene visible.',
        )
        self.client.force_login(self.moderador)

        response = self.client.post(
            reverse('moderation:mantener_comentario', args=[comentario.pk])
        )

        comentario.refresh_from_db()
        self.assertRedirects(response, reverse('moderation:dashboard'))
        self.assertTrue(comentario.activo)

    def test_usuario_normal_no_puede_mantener_comentario(self):
        comentario = Comentario.objects.create(
            recurso=self.recurso,
            usuario=self.usuario,
            texto='Comentario protegido.',
        )
        self.client.force_login(self.usuario)

        response = self.client.post(
            reverse('moderation:mantener_comentario', args=[comentario.pk])
        )

        self.assertEqual(response.status_code, 403)


class EstadisticasModeracionTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='usuario.estadisticas@example.com',
            username='usuarioestadisticas',
            password='ClaveSegura123',
        )
        self.moderador = User.objects.create_user(
            email='moderador.estadisticas@example.com',
            username='moderadorestadisticas',
            password='ClaveSegura123',
            rol=User.Rol.MODERADOR,
        )
        self.inactivo = User.objects.create_user(
            email='inactivo.estadisticas@example.com',
            username='inactivoestadisticas',
            password='ClaveSegura123',
            is_active=False,
        )

        universidad = Universidad.objects.create(
            nombre='Universidad Estadísticas',
            siglas='UE',
        )
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Estadísticas',
            codigo='CE',
        )
        ano = AnoAcademico.objects.create(
            carrera=carrera,
            numero=1,
            nombre='1º año',
        )
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura con recursos',
            codigo='ACR',
        )
        self.asignatura_vacia = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura vacía',
            codigo='AVA',
        )
        self.asignatura_inactiva = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura inactiva vacía',
            codigo='AIN',
            activa=False,
        )

        self.aprobado_uno = Recurso.objects.create(
            titulo='Recurso más descargado',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.APROBADO,
            contador_descargas=10,
        )
        self.aprobado_dos = Recurso.objects.create(
            titulo='Recurso aprobado examen',
            tipo=Recurso.Tipo.EXAMEN,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.APROBADO,
            contador_descargas=4,
        )
        self.aprobado_tres = Recurso.objects.create(
            titulo='Recurso aprobado segundo',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.moderador,
            estado=Recurso.Estado.APROBADO,
            contador_descargas=7,
        )
        self.pendiente = Recurso.objects.create(
            titulo='Recurso pendiente',
            tipo=Recurso.Tipo.LIBRO,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.PENDIENTE,
            contador_descargas=1,
        )
        self.rechazado = Recurso.objects.create(
            titulo='Recurso rechazado',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.RECHAZADO,
        )
        self.retirado = Recurso.objects.create(
            titulo='Recurso retirado',
            tipo=Recurso.Tipo.VIDEOCLASE,
            asignatura=self.asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.RETIRADO,
        )

        Reporte.objects.create(
            recurso=self.aprobado_uno,
            usuario=self.usuario,
            motivo=Reporte.Motivo.INCORRECTO,
        )
        Reporte.objects.create(
            recurso=self.aprobado_dos,
            usuario=self.moderador,
            motivo=Reporte.Motivo.INCORRECTO,
        )
        Reporte.objects.create(
            recurso=self.aprobado_uno,
            usuario=self.usuario,
            motivo=Reporte.Motivo.DUPLICADO,
        )

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse('moderation:estadisticas'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_usuario_normal_no_puede_ver_estadisticas(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('moderation:estadisticas'))

        self.assertEqual(response.status_code, 403)

    def test_moderador_ve_estadisticas_correctas(self):
        self.client.force_login(self.moderador)

        response = self.client.get(reverse('moderation:estadisticas'))

        self.assertEqual(response.status_code, 200)
        context = response.context

        self.assertEqual(context['total_recursos'], 6)
        self.assertEqual(context['total_aprobados'], 3)
        self.assertEqual(context['total_pendientes'], 1)
        self.assertEqual(context['total_rechazados'], 1)
        self.assertEqual(context['total_retirados'], 1)
        self.assertEqual(context['total_usuarios'], 3)
        self.assertEqual(context['usuarios_activos'], 2)
        self.assertEqual(context['total_descargas'], 22)

        self.assertEqual(
            list(context['top_recursos']),
            [self.aprobado_uno, self.aprobado_tres, self.aprobado_dos],
        )
        self.assertEqual(
            list(context['asignaturas_vacias']),
            [self.asignatura_vacia],
        )

        reportes = {
            item['motivo']: item['total']
            for item in context['reportes_por_motivo']
        }
        self.assertEqual(reportes, {'incorrecto': 2, 'duplicado': 1})
        self.assertEqual(context['total_reportes'], 3)

        tipos = {
            item['tipo']: item['total']
            for item in context['recursos_por_tipo']
        }
        self.assertEqual(
            tipos,
            {'apunte': 3, 'examen': 1, 'libro': 1, 'videoclase': 1},
        )

        self.assertContains(response, 'Top 10 recursos más descargados')
        self.assertContains(
            response,
            reverse('resources:recurso_detalle', args=[self.aprobado_uno.pk]),
        )
        self.assertContains(response, 'Reportes por motivo')
        self.assertContains(response, 'Material incorrecto')
        self.assertContains(response, 'Asignaturas vacías')
        self.assertContains(
            response,
            reverse(
                'academic:asignatura_detail',
                args=[self.asignatura_vacia.pk],
            ),
        )
        self.assertContains(response, 'Recursos por tipo')
        self.assertContains(response, 'Volver al panel de moderación')

    def test_dashboard_enlaza_a_estadisticas(self):
        self.client.force_login(self.moderador)

        response = self.client.get(reverse('moderation:dashboard'))

        self.assertContains(response, 'Ver estadísticas')
        self.assertContains(response, reverse('moderation:estadisticas'))
