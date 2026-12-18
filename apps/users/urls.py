from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from apps.interactions.views import FavoritosListView

from .forms import LoginForm, StyledPasswordChangeForm
from .views import DashboardView, PerfilPublicoView, ProfileUpdateView, RegisterView

urlpatterns = [
    path('perfil/', DashboardView.as_view(), name='perfil'),
    path('usuarios/<int:pk>/', PerfilPublicoView.as_view(), name='perfil_publico'),
    path('perfil/favoritos/', FavoritosListView.as_view(), name='mis_favoritos'),
    path('perfil/editar/', ProfileUpdateView.as_view(), name='profile_update'),
    path(
        'perfil/cambiar-password/',
        auth_views.PasswordChangeView.as_view(
            template_name='registration/password_change_form.html',
            success_url=reverse_lazy('password_change_done'),
            form_class=StyledPasswordChangeForm,
        ),
        name='password_change',
    ),
    path(
        'perfil/cambiar-password/hecho/',
        auth_views.PasswordChangeDoneView.as_view(
            template_name='registration/password_change_done.html',
        ),
        name='password_change_done',
    ),
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='registration/login.html',
            authentication_form=LoginForm,
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('register/', RegisterView.as_view(), name='register'),
]
