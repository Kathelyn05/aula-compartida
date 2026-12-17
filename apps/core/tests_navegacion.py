from django.test import TestCase
from django.urls import reverse

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Recurso
from apps.users.models import User


class NavegacionResponsiveTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email='nav@example.com',
            username='nav',
            password='ClaveSegura123',
        )

    def test_navbar_oculta_enlaces_en_movil_y_los_incluye_en_el_menu_de_perfil(self):
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'hidden items-center gap-3 sm:flex md:gap-5')
        self.assertNotContains(response, 'mobile-menu-button')
        self.assertContains(response, 'id="profile-menu"')
        self.assertContains(response, 'aria-controls="profile-menu"')
        self.assertContains(response, "event.key === 'Escape'")
        self.assertContains(response, 'profileButton.focus()')
        self.assertContains(response, 'Inicio')
        self.assertContains(response, 'Explorar')
        self.assertContains(response, 'Publicar recurso')

    def test_mis_recursos_muestra_tabla_en_escritorio_y_tarjetas_en_movil(self):
        universidad = Universidad.objects.create(nombre='Universidad Nav', siglas='UN')
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre='Carrera Nav',
            codigo='CN',
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre='1º año')
        asignatura = Asignatura.objects.create(
            ano=ano,
            nombre='Asignatura Nav',
            codigo='AN',
        )
        Recurso.objects.create(
            titulo='Recurso responsive',
            tipo=Recurso.Tipo.APUNTE,
            asignatura=asignatura,
            autor=self.usuario,
            estado=Recurso.Estado.APROBADO,
        )
        self.client.force_login(self.usuario)

        response = self.client.get(reverse('resources:mis_recursos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'hidden bg-white rounded-xl shadow-sm border border-gray-100 md:block',
        )
        self.assertContains(response, 'space-y-4 md:hidden')
        self.assertNotContains(response, 'overflow-x-auto')
        self.assertContains(response, 'Recurso responsive', count=2)


class AutenticacionEspaciadoTests(TestCase):
    def test_login_y_registro_tienen_padding_exterior(self):
        login_response = self.client.get(reverse('login'))
        register_response = self.client.get(reverse('register'))

        self.assertContains(login_response, 'mx-auto max-w-md px-4 py-10')
        self.assertContains(register_response, 'mx-auto max-w-md px-4 py-10')


class BusquedaAccesibleTests(TestCase):
    def test_filtros_de_busqueda_tienen_labels_accesibles(self):
        response = self.client.get(reverse('core:search'))

        self.assertContains(response, 'for="id_q"')
        self.assertContains(response, 'id="id_q"')
        self.assertContains(response, 'Buscar por palabra clave')
        self.assertContains(response, 'for="filtro-carrera"')
        self.assertContains(response, 'Filtrar por carrera')
        self.assertContains(response, 'for="filtro-ano"')
        self.assertContains(response, 'Filtrar por año')
        self.assertContains(response, 'for="filtro-asignatura"')
        self.assertContains(response, 'Filtrar por asignatura')
        self.assertContains(response, 'for="filtro-tipo"')
        self.assertContains(response, 'Filtrar por tipo de recurso')
        self.assertContains(response, 'for="filtro-orden"')
        self.assertContains(response, 'Ordenar resultados')

    def test_buscador_del_hero_tiene_label_accesible(self):
        response = self.client.get(reverse('core:home'))

        self.assertContains(response, 'for="home-q"')
        self.assertContains(response, 'id="home-q"')
        self.assertContains(response, 'Buscar recursos')


class HomeLimpiaTests(TestCase):
    def test_home_limita_carreras_y_muestra_enlace_para_ver_todas(self):
        universidad = Universidad.objects.create(nombre='Universidad Home', siglas='UH')
        for numero in range(1, 10):
            Carrera.objects.create(
                universidad=universidad,
                nombre=f'Carrera {numero:02d}',
                codigo=f'H{numero:02d}',
            )

        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['carreras']), 8)
        self.assertContains(response, 'Ver todas las carreras')
        self.assertContains(response, reverse('academic:carrera_list'))
        self.assertNotContains(response, 'Carrera 09')
        self.assertNotIn('asignaturas_destacadas', response.context)
