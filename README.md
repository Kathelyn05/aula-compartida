# AulaCompartida

Plataforma universitaria para que estudiantes y profesores publiquen, descubran y compartan material académico: apuntes, ejercicios, libros, exámenes y videoclases. Incluye búsqueda avanzada, valoraciones, comentarios, favoritos, colecciones, solicitudes de material, notificaciones internas y un panel de moderación.

## Stack tecnológico

- Python 3.11 y Django 5.2
- PostgreSQL 14+ (búsqueda full-text con `SearchVector`, `SearchQuery` y `unaccent`)
- Django REST Framework y SimpleJWT para la API de autenticación
- Plantillas Django con Tailwind CSS mediante CDN
- Almacenamiento local en desarrollo o Backblaze B2 con `django-storages` y `boto3`
- WhiteNoise para estáticos y Gunicorn para producción
- Render como plataforma de despliegue

## Requisitos

- Python 3.11+
- PostgreSQL 14+
- `pip` y acceso a una base de datos PostgreSQL con permiso para crear extensiones (la migración de búsqueda ejecuta `CREATE EXTENSION IF NOT EXISTS unaccent`)

## Instalación local

```bash
git clone <url-del-repositorio> aula-compartida
cd aula-compartida

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edita `.env` con tus datos locales de PostgreSQL (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) y crea la base de datos:

```bash
createdb aula_compartida
python manage.py migrate
python manage.py runserver
```

Por defecto `DEBUG=True` y `USE_B2=False`: los archivos se guardan en `media/` y se sirven desde `/media/`.

## Crear superusuario

```bash
python manage.py createsuperuser
```

Accede al panel de administración en `/admin/`.

## Crear moderador

Crea o actualiza un usuario moderador de forma idempotente:

```bash
python manage.py create_moderator
```

Valores por defecto en local: `moderador@aulacompartida.com` / `Moderador12345`. Se pueden personalizar con `MODERATOR_EMAIL`, `MODERATOR_PASSWORD`, `MODERATOR_USERNAME`, `MODERATOR_FIRST_NAME` y `MODERATOR_LAST_NAME`.

En producción (`DEBUG=False`) `MODERATOR_PASSWORD` es obligatoria. En Render se puede ejecutar durante el despliegue con `CREATE_MODERATOR=True`.

## Datos de demostración

Poblar la base de datos con la oferta académica de la UCLV y recursos de ejemplo:

```bash
python manage.py seed_demo
```

Eliminar los datos creados por el comando y volver a crearlos:

```bash
python manage.py seed_demo --clear
```

## Ejecutar tests

Los tests requieren PostgreSQL porque usan la búsqueda full-text y la extensión `unaccent`:

```bash
python manage.py check
python manage.py test
```

También se puede ejecutar un módulo concreto, por ejemplo:

```bash
python manage.py test apps.interactions
```

## Despliegue en Render

El repositorio incluye `render.yaml` con un Blueprint para el servicio web, la base de datos PostgreSQL y el comando de build `./build.sh`.

Variables principales a configurar en Render:

- `DEBUG=False`
- `SECRET_KEY`
- `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`
- `DATABASE_URL` (la aporta el Blueprint desde la base de datos)
- `USE_B2=True`
- `B2_ACCESS_KEY_ID`, `B2_SECRET_ACCESS_KEY`, `B2_BUCKET_NAME`, `B2_ENDPOINT_URL`, `B2_REGION_NAME` (obligatorias si `USE_B2=True`; si falta alguna la aplicación no arranca)
- `SEED_DEMO=True` para ejecutar `seed_demo` durante el build (opcional)
- `CREATE_MODERATOR=True` junto con `MODERATOR_PASSWORD` y el resto de `MODERATOR_*` para ejecutar `create_moderator` durante el build (opcional)

El health check de Render usa `/healthz/`, que devuelve `{"status": "ok"}` sin consultar la base de datos.

## Estructura del proyecto

```
apps/
  academic/       Carreras, años académicos y asignaturas
  core/           Inicio, búsqueda, notificaciones, comandos y healthz
  interactions/   Valoraciones, comentarios, favoritos, reportes y colecciones
  moderation/     Panel de moderación y estadísticas
  resources/      Recursos, archivos, versiones y solicitudes
  users/          Usuarios, perfiles y API de autenticación
config/           Configuración de Django y URLs raíz
templates/        Plantillas HTML organizadas por aplicación
build.sh          Build para Render (instala, migra y ejecuta tareas opcionales)
render.yaml       Blueprint de Render
```

## API REST

Existe una API de autenticación bajo `/api/auth/` con JWT:

- `POST /api/auth/register/`
- `POST /api/auth/login/`
- `POST /api/auth/refresh/`
- `POST /api/auth/logout/`
- `GET /api/auth/me/`
- `POST /api/auth/change-password/`

La web usa autenticación por sesión de Django; la API no se utiliza desde las vistas web y está separada de la lógica de la interfaz.

## Funcionalidades implementadas

- Registro, login, logout, perfiles públicos, edición de perfil y cambio de contraseña
- Roles de usuario, profesor, moderador y administrador
- Publicación, edición y borrado de recursos; carga de archivos con validación de tamaño, extensión y hash duplicado
- Versiones de archivos, vista previa de PDF e imágenes, videoclases con enlace externo y aval de profesores
- Búsqueda full-text en PostgreSQL con filtros por carrera, año, asignatura, tipo, etiqueta, curso y avalados; orden por relevancia, fecha, valoración y descargas
- Solicitudes de material y respuesta mediante recursos publicados
- Valoraciones, comentarios, favoritos, reportes y colecciones de recursos
- Notificaciones internas por comentarios, reportes, aprobaciones, rechazos y retiradas
- Panel de moderación para aprobar, rechazar y retirar recursos, ocultar comentarios y resolver reportes
- Estadísticas de moderación y panel de administración de Django

## Trabajo futuro

- Mejoras y ampliaciones en las funcionalidades F4, F6, F7, F8, F10, F11 y en las colecciones F3
- Extraer lógica de negocio compleja de las vistas a una capa `services.py`
- Compilar Tailwind CSS para producción en lugar de usar el CDN
- Configurar integración continua (lint y tests automáticos)
- Limpiar el historial de Git
- Implementar un comando `limpiar_huerfanos` para detectar y eliminar archivos huérfanos en Backblaze B2, con soporte para `--dry-run`

## Licencia

Proyecto académico de AulaCompartida. No se distribuye bajo una licencia de código abierto específica.
