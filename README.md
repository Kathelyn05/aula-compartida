# AulaCompartida

Plataforma universitaria para que estudiantes y profesores publiquen, descubran y compartan material académico: apuntes, ejercicios, libros, exámenes y videoclases. Incluye búsqueda avanzada, valoraciones, comentarios, favoritos, colecciones, solicitudes de material, notificaciones internas y un panel de moderación.

## Stack tecnológico

- Python 3.11 y Django 5.2
- PostgreSQL 14+ (búsqueda full-text con `SearchVector`, `SearchQuery` y `unaccent`)
- Django REST Framework y SimpleJWT para la API de autenticación
- Plantillas Django con Tailwind CSS compilado localmente y CSP con nonces mediante `django-csp`
- Almacenamiento local en desarrollo o Backblaze B2 con `django-storages` y `boto3`
- WhiteNoise para estáticos y Gunicorn para producción
- Render como plataforma de despliegue

## Requisitos

- Python 3.11+
- Node.js 18+ y `npm` (para compilar Tailwind CSS)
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
npm ci
cp .env.example .env
```

Edita `.env` con tus datos locales de PostgreSQL (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) y crea la base de datos:

```bash
createdb aula_compartida
npm run build:css
python manage.py migrate
python manage.py runserver
```

Tailwind CSS se compila a `static/css/app.css` a partir de `assets/css/input.css` y las plantillas. Tras cambiar clases en las plantillas, regenera el CSS con `npm run build:css`; para desarrollo puede usarse `npm run watch:css`.

En local, `.env.example` define `DEBUG=True` y `USE_B2=False`: los archivos se guardan en `media/` y se sirven desde `/media/`. Sin `DEBUG=True`, la aplicación exige una `SECRET_KEY` válida y configuración HTTPS de producción.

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

El health check de Render usa `/healthz/`, que devuelve `{"status": "ok"}` sin consultar la base de datos. `build.sh` compila Tailwind (`npm ci` y `npm run build:css`) si `npm` está disponible; el CSS resultante también queda versionado en `static/css/app.css`. Después ejecuta `collectstatic`, que en producción usa el almacenamiento con manifest de WhiteNoise.

## Seguridad

- **Configuración de producción (S4):** `DEBUG` es `False` por defecto; con `DEBUG=False` se exige `SECRET_KEY` y se activan redirección HTTPS, HSTS, cookies seguras, `SECURE_PROXY_SSL_HEADER`, `nosniff` y `Referrer-Policy`.
- **Orígenes CSRF (S7):** `CSRF_TRUSTED_ORIGINS` se valida al arrancar: solo se aceptan orígenes exactos con `https://`, sin `*` ni barra final. En `render.yaml` está fijado `https://aula-compartida.onrender.com`.
- **Validación de archivos (S8):** los archivos se validan por magic bytes con `filetype`, comprobando que el MIME detectado coincida con la extensión permitida; el tipo MIME guardado es el detectado por el servidor, no el declarado por el cliente.
- **Fuerza bruta y limitación de peticiones (S6):** `django-axes` bloquea tras 5 intentos fallidos durante 15 minutos (login web con HTTP 429; la API bloqueada devuelve 401 sin emitir tokens). `django-ratelimit` limita publicar recursos (`10/m`), comentar (`20/m`), valorar (`30/m`) y reportar (`10/m`). DRF limita `anon` a `60/min` y `user` a `600/min`; las respuestas 403 por límite devuelven JSON 429.
- **CSP y Tailwind (S11):** no se usa el CDN de Tailwind; el CSS se sirve desde `static/css/app.css`. `django-csp` envía una política con `default-src 'self'`, `script-src 'self'` más nonce por petición, `style-src 'self'`, `object-src 'none'` y `frame-ancestors 'none'`. Los scripts inline usan `{% load csp %}` y `{% script %}...{% endscript %}`; las confirmaciones usan `data-confirm` y no hay estilos inline. Las vistas previas PDF usan `<iframe>` y `frame-src` permite el origen de B2 cuando `USE_B2=True`.
- **Caché y límites (S6):** `LocMemCache` es por proceso; con varios workers de Gunicorn los límites de DRF y `django-ratelimit` no serían globales. Para producción con más de un worker se recomienda un backend compartido como Redis o Memcached.
- **Acceso a archivos (S3, pendiente):** por decisión del usuario no se modificó el acceso actual a medios/B2. Queda pendiente usar bucket privado, descarga autenticada o URLs firmadas (`AWS_QUERYSTRING_AUTH = True`), rutas no adivinables con UUID en `upload_to` y autorización en la descarga. No debe asumirse que este punto esté implementado.

### Limpieza del historial de Git (S10, manual)

El historial de Git contiene archivos de `media/` subidos en commits antiguos (`a29c64f`, `41fd86f` y `77a2a4f`), incluidos archivos de `media/recursos/2026/11/` con un nombre de persona. Siguen en `origin` aunque ya no estén en el árbol actual.

**No se ejecutó durante el desarrollo.** Limpiar el historial requiere reescribirlo y hacer `push --force` coordinado con todas las personas del equipo; no lo hagas si no hay coordinación o tiempo.

Para limpiarlo:

```bash
pip install git-filter-repo
git clone --mirror <url-del-repositorio> aula-compartida.git
cd aula-compartida.git
git filter-repo --path media --invert-paths
git push --force --mirror
```

Antes de reescribir el historial: rota credenciales expuestas (claves de B2, `SECRET_KEY`, contraseñas), conserva una copia de seguridad, avisa a los colaboradores y ten en cuenta que deberán volver a clonar el repositorio. `.gitignore` ya excluye `media/` (además de `.env`, `staticfiles/` y `node_modules/`), por lo que no deben volver a subirse archivos de usuarios.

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
assets/css/       Fuente de Tailwind CSS (input.css)
static/css/       CSS compilado (app.css)
package.json      Scripts de compilación de Tailwind
build.sh          Build para Render (instala, compila CSS, migra y ejecuta tareas opcionales)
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
- Implementar S3 (acceso autenticado a archivos, bucket privado y URLs firmadas)
- Configurar un backend de caché compartido para límites de peticiones en multiworker
- Configurar integración continua (lint y tests automáticos)
- Ejecutar manualmente la limpieza del historial de Git (S10): los commits `a29c64f`, `41fd86f` y `77a2a4f` contienen archivos de `media/`; usar `git filter-repo --path media --invert-paths` y `push --force` coordinado con todo el equipo
- Implementar un comando `limpiar_huerfanos` para detectar y eliminar archivos huérfanos en Backblaze B2, con soporte para `--dry-run`

## Licencia

Proyecto académico de AulaCompartida. No se distribuye bajo una licencia de código abierto específica.
