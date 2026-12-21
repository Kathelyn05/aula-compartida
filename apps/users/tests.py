from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.interactions.models import Comentario, Valoracion
from apps.resources.models import Recurso

User = get_user_model()


class RegistroWebTests(TestCase):
    def test_registro_guarda_nombre_y_apellidos(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "ana.perez@example.com",
                "username": "anaperez",
                "first_name": "Ana",
                "last_name": "Pérez",
                "password1": "ClaveSegura123",
                "password2": "ClaveSegura123",
            },
        )

        self.assertEqual(response.status_code, 302)
        usuario = User.objects.get(email="ana.perez@example.com")
        self.assertEqual(usuario.first_name, "Ana")
        self.assertEqual(usuario.last_name, "Pérez")
        self.assertEqual(usuario.nombre_visible, "Ana Pérez")

    def test_registro_sin_nombre_usa_username(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "sin.nombre@example.com",
                "password1": "ClaveSegura123",
                "password2": "ClaveSegura123",
            },
        )

        self.assertEqual(response.status_code, 302)
        usuario = User.objects.get(email="sin.nombre@example.com")
        self.assertEqual(usuario.first_name, "")
        self.assertEqual(usuario.nombre_visible, usuario.username)


class PerfilWebTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            email="perfil@example.com",
            username="perfil",
            password="ClaveSegura123",
            first_name="Nombre",
            last_name="Anterior",
        )
        self.client.force_login(self.usuario)

    def test_editar_perfil_actualiza_nombre_y_apellidos(self):
        response = self.client.post(
            reverse("profile_update"),
            {"first_name": "Nuevo", "last_name": "Apellido"},
        )

        self.assertRedirects(response, reverse("perfil"))
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.first_name, "Nuevo")
        self.assertEqual(self.usuario.last_name, "Apellido")
        self.assertEqual(self.usuario.nombre_visible, "Nuevo Apellido")

    def test_editar_perfil_requiere_login(self):
        self.client.logout()

        response = self.client.get(reverse("profile_update"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_cambiar_password_con_password_actual(self):
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "ClaveSegura123",
                "new_password1": "NuevaClave456",
                "new_password2": "NuevaClave456",
            },
        )

        self.assertRedirects(response, reverse("password_change_done"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("NuevaClave456"))
        self.assertFalse(self.usuario.check_password("ClaveSegura123"))


class AuthAPITests(APITestCase):
    def setUp(self):
        self.email = "ana@universidad.edu"
        self.password = "ClaveSegura123"
        self.register_payload = {
            "email": self.email,
            "username": "ana",
            "password": self.password,
        }

    def register(self, **overrides):
        payload = {**self.register_payload, **overrides}
        return self.client.post(reverse("auth-register"), payload)

    def login(self, email=None, password=None):
        return self.client.post(
            reverse("auth-login"),
            {"email": email or self.email, "password": password or self.password},
        )

    def test_register_creates_user_with_hashed_password(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email=self.email)
        self.assertNotEqual(user.password, self.password)
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(user.check_password(self.password))
        self.assertNotIn("password", response.data)

    def test_register_rejects_duplicate_email(self):
        self.register()
        response = self.register(username="otra")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_register_rejects_duplicate_username(self):
        self.register()
        response = self.register(email="otra@universidad.edu")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_register_rejects_duplicate_username_case_insensitive(self):
        self.register()
        response = self.register(email="otra@universidad.edu", username="ANA")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_register_rejects_weak_password(self):
        response = self.register(password="123")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_login_returns_tokens_and_is_case_insensitive(self):
        self.register()
        response = self.login(email="ANA@Universidad.edu")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_login_with_wrong_password_fails(self):
        self.register()
        response = self.login(password="OtraClave123")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_requires_token(self):
        response = self.client.get(reverse("auth-me"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_returns_authenticated_user(self):
        self.register()
        access = self.login().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = self.client.get(reverse("auth-me"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], self.email)
        self.assertNotIn("password", response.data)

    def test_refresh_rotates_and_blacklists_previous_token(self):
        self.register()
        refresh = self.login().data["refresh"]

        response = self.client.post(reverse("auth-refresh"), {"refresh": refresh})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertNotEqual(response.data["refresh"], refresh)

        reused = self.client.post(reverse("auth-refresh"), {"refresh": refresh})
        self.assertEqual(reused.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh_token(self):
        self.register()
        tokens = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        response = self.client.post(reverse("auth-logout"), {"refresh": tokens["refresh"]})
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        retry = self.client.post(reverse("auth-refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(retry.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_without_refresh_returns_400(self):
        self.register()
        access = self.login().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = self.client.post(reverse("auth-logout"), {})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password(self):
        self.register()
        access = self.login().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = self.client.post(
            reverse("auth-change-password"),
            {"current_password": self.password, "new_password": "NuevaClave456"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(self.login().status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            self.login(password="NuevaClave456").status_code, status.HTTP_200_OK
        )


class PerfilPublicoTests(TestCase):
    def setUp(self):
        self.autor = User.objects.create_user(
            email="autor.perfil@example.com",
            username="autorperfil",
            password="ClaveSegura123",
            first_name="Ana",
            last_name="Pérez",
        )
        self.otro = User.objects.create_user(
            email="otro.perfil@example.com",
            username="otroperfil",
            password="ClaveSegura123",
        )
        self.moderador = User.objects.create_user(
            email="moderador.perfil@example.com",
            username="moderadorperfil",
            password="ClaveSegura123",
            rol=User.Rol.MODERADOR,
        )
        self.admin = User.objects.create_user(
            email="admin.perfil@example.com",
            username="adminperfil",
            password="ClaveSegura123",
            rol=User.Rol.ADMINISTRADOR,
        )

        universidad = Universidad.objects.create(nombre="Universidad Perfil", siglas="UP")
        carrera = Carrera.objects.create(
            universidad=universidad,
            nombre="Carrera Perfil",
            codigo="CP",
        )
        ano = AnoAcademico.objects.create(carrera=carrera, numero=1, nombre="1º año")
        self.asignatura = Asignatura.objects.create(
            ano=ano,
            nombre="Asignatura Perfil",
            codigo="AP",
        )

        self.recurso_aprobado = Recurso.objects.create(
            titulo="Recurso público del autor",
            descripcion="Material visible en el perfil.",
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=Recurso.Estado.APROBADO,
            contador_descargas=7,
        )
        self.recurso_pendiente = Recurso.objects.create(
            titulo="Recurso pendiente oculto",
            tipo=Recurso.Tipo.APUNTE,
            asignatura=self.asignatura,
            autor=self.autor,
            estado=Recurso.Estado.PENDIENTE,
        )
        Valoracion.objects.create(
            recurso=self.recurso_aprobado,
            usuario=self.otro,
            puntuacion=4,
        )
        Valoracion.objects.create(
            recurso=self.recurso_aprobado,
            usuario=self.moderador,
            puntuacion=5,
        )
        Comentario.objects.create(
            recurso=self.recurso_aprobado,
            usuario=self.otro,
            texto="Comentario visible en el perfil.",
        )

    def test_perfil_publico_es_accesible_sin_login_y_muestra_reputacion(self):
        response = self.client.get(
            reverse("perfil_publico", args=[self.autor.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["perfil_usuario"], self.autor)
        self.assertContains(response, "Ana Pérez")
        self.assertContains(response, "Recurso público del autor")
        self.assertNotContains(response, "Recurso pendiente oculto")
        self.assertNotContains(response, self.autor.email)
        self.assertEqual(response.context["total_recursos"], 1)
        self.assertEqual(response.context["total_descargas"], 7)
        self.assertAlmostEqual(response.context["promedio_valoraciones"], 4.5)
        self.assertEqual(len(response.context["recursos_aprobados"]), 1)

    def test_perfil_publico_muestra_badge_de_rol(self):
        response_mod = self.client.get(
            reverse("perfil_publico", args=[self.moderador.pk])
        )
        response_admin = self.client.get(
            reverse("perfil_publico", args=[self.admin.pk])
        )

        self.assertContains(response_mod, "Moderador")
        self.assertContains(response_admin, "Administrador")

    def test_enlace_editar_perfil_solo_para_el_dueno(self):
        url = reverse("perfil_publico", args=[self.autor.pk])
        enlace_editar = reverse("profile_update")

        response_anonimo = self.client.get(url)
        html_anonimo = response_anonimo.content.decode()
        self.assertNotIn(enlace_editar, html_anonimo.split("<main", 1)[1])

        self.client.force_login(self.autor)
        response_dueno = self.client.get(url)
        html_dueno = response_dueno.content.decode()
        self.assertIn(enlace_editar, html_dueno.split("<main", 1)[1])

        self.client.force_login(self.otro)
        response_otro = self.client.get(url)
        html_otro = response_otro.content.decode()
        self.assertNotIn(enlace_editar, html_otro.split("<main", 1)[1])

    def test_detalle_y_comentarios_enlazan_al_perfil_publico(self):
        response = self.client.get(
            reverse("resources:recurso_detalle", args=[self.recurso_aprobado.pk])
        )

        self.assertContains(
            response,
            reverse("perfil_publico", args=[self.autor.pk]),
        )
        self.assertContains(
            response,
            reverse("perfil_publico", args=[self.otro.pk]),
        )

    def test_dashboard_enlaza_al_perfil_publico_del_usuario(self):
        self.client.force_login(self.autor)

        response = self.client.get(reverse("perfil"))

        self.assertContains(response, "Ver mi perfil público")
        self.assertContains(
            response,
            reverse("perfil_publico", args=[self.autor.pk]),
        )
