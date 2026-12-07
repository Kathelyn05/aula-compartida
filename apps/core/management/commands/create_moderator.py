import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Crea o actualiza un usuario moderador de forma idempotente.'

    def handle(self, *args, **options):
        User = get_user_model()

        email = os.getenv(
            'MODERATOR_EMAIL',
            'moderador@aulacompartida.com',
        ).strip().lower()
        username = (os.getenv('MODERATOR_USERNAME') or 'moderador').strip()
        first_name = (os.getenv('MODERATOR_FIRST_NAME') or 'Moderador').strip()
        last_name = (os.getenv('MODERATOR_LAST_NAME') or 'Demo').strip()
        password = os.getenv('MODERATOR_PASSWORD')

        if not settings.DEBUG and not password:
            raise CommandError('MODERATOR_PASSWORD es obligatoria en producción')
        if not password:
            password = 'Moderador12345'

        usuario = User.objects.filter(email__iexact=email).first()

        if usuario is not None:
            usuario.rol = User.Rol.MODERADOR
            usuario.is_staff = False
            usuario.is_superuser = False
            usuario.save(update_fields=['rol', 'is_staff', 'is_superuser'])
            self.stdout.write(
                self.style.SUCCESS(
                    f'Moderador ya existía, rol actualizado: {usuario.email}'
                )
            )
        else:
            username = self._unique_username(User, username, email)
            usuario = User.objects.create_user(
                email=email,
                username=username,
                password=password,
                first_name=first_name,
                last_name=last_name,
                rol=User.Rol.MODERADOR,
                is_staff=False,
                is_superuser=False,
            )
            self.stdout.write(
                self.style.SUCCESS(f'Moderador creado: {usuario.email}')
            )

        self.stdout.write(
            self.style.SUCCESS(f'Usuario moderador listo: {usuario.email}')
        )

    def _unique_username(self, User, base, email):
        base = base[:140] or 'moderador'
        username = base
        suffix = 2
        while (
            User.objects
            .filter(username__iexact=username)
            .exclude(email__iexact=email)
            .exists()
        ):
            username = f'{base}{suffix}'
            suffix += 1
        return username
