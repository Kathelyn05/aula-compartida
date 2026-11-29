# Revisión del proyecto: AulaCompartida

Revisión de solo lectura del repositorio `aula-compartida`, rama `main` (último commit `2740e7d`, «fix: llenar la Bd para el despliegue»). Esta rama incluye los *merges* de `origin/ana` (`955117b`), `origin/amanda` (`2945b48`) y `origin/aitana` (`5f15b5c`). No he modificado, instalado ni ejecutado nada del repositorio: ni `manage.py`, ni `build.sh`, ni `seed_demo`, ni los tests. Todos los hallazgos se han comprobado leyendo el código de `main` y llevan referencia `archivo:línea`. Lo que no se puede comprobar solo con el código va marcado como **(inferido)**.

La única comprobación automática se hizo sobre una **copia** (`git archive main apps config`) en una carpeta temporal: `python -I -m py_compile` de todos los `.py`. Todo compila.

Las rutas son relativas a `aula-compartida/`.

---

## 0. Resumen

**Qué hace.** Es una plataforma web para que los estudiantes de la UCLV compartan material de estudio organizado por **Universidad → Carrera → Año → Asignatura**:

- **Recursos.** Apuntes, ejercicios resueltos, libros, exámenes y videoclases, cada uno con un archivo (PDF, Office o imagen, hasta 20 MB). Se guarda el hash SHA-256 para detectar duplicados y se lleva un contador de descargas.
- **Flujo de publicación.** Lo que publica un usuario queda en estado **pendiente**. Desde el admin de Django se puede aprobar, rechazar o retirar, también en bloque. Además, el autor tiene «Mis recursos», donde puede editar y borrar lo suyo.
- **Descubrimiento.** *Home* con los recursos recientes y una ficha por carrera, listados públicos de carreras y asignaturas, y una búsqueda con filtros (carrera, asignatura, tipo), orden y paginación que no distingue tildes.
- **Interacciones.** Valoraciones de 1 a 5, comentarios (el autor puede borrar los suyos), favoritos y reportes con motivo.
- **Cuentas.** Registro e inicio de sesión con correo (sesión web), más una API JWT paralela (`/api/auth/`). Hay un campo `rol` (usuario, moderador, administrador).

**Stack.**

- Python 3.11 + Django 5.2, PostgreSQL (psycopg 3), `django-environ`, `dj-database-url`, DRF + SimpleJWT.
- Plantillas Django con Tailwind cargado desde el CDN (`templates/base.html:8`) y unas pocas líneas de JS sin dependencias (menú de perfil y filtro de asignaturas).
- Despliegue en Render (`render.yaml`, `build.sh`, Gunicorn, WhiteNoise) con los archivos subidos en Backblaze B2 vía `django-storages` (`config/settings.py:173-185`).
- Unas 3.100 líneas de Python sin contar migraciones (incluidos los tests y el *seed*). Hay 38 tests, todos en `apps/resources` (27) y `apps/users` (11).

**Valoración general.** Es un proyecto **funcional, con un dominio bien modelado y una interfaz limpia y en español**. El recorrido principal (registrarse → publicar → buscar → descargar → valorar) funciona de punta a punta. El control de propiedad está bien resuelto en editar, borrar y borrar comentario: **no he encontrado ningún IDOR de escritura**. No hay ningún `|safe` ni `mark_safe`, así que tampoco hay XSS.

El problema de fondo es que **la moderación es solo aparente**:

1. Un recurso aprobado se puede editar y **cambiarle el archivo por cualquier otro sin que vuelva a revisión**. Además, un test da por bueno este comportamiento (S1).
2. Los recursos **pendientes** (sin revisar) se ven y se descargan con solo conocer su id, y los ids son secuenciales (S2).
3. El campo `rol` no se usa en ningún sitio. Para moderar hace falta ser superusuario, porque el admin quita los grupos y los permisos (S9).

A esto se suman tres problemas de proceso. En un commit «feat» se **borraron las 118 líneas de tests de `interactions`** que había escrito Aitana. En el historial quedaron **documentos subidos por usuarios** (`media/`). Y faltan los ajustes de seguridad para producción (cookies `Secure`, HSTS, proxy SSL).

**Puntos fuertes**

- **Modelo académico con restricciones reales en la BD.** `unique_together` en cada nivel, un `CheckConstraint` para el año (1-6), `PROTECT` entre `Recurso` y `Asignatura` para no perder material al borrar una asignatura, e índices `(estado, asignatura)` y `-fecha_creacion` (`apps/academic/models.py:26-54`; `apps/resources/models.py:22,34-37`). Valoraciones y favoritos únicos por usuario con `UniqueConstraint` (`apps/interactions/models.py:15-17,41-43`).
- **Permisos de escritura correctos.** Editar devuelve 403 si no eres el autor (`apps/resources/views.py:105-109`), borrar también (`:153-155`), igual que borrar un comentario (`apps/interactions/views.py:63-64`). Todas las acciones de interacción exigen `@login_required` y `@require_POST`. El logout es por POST con `csrf_token` (`templates/partials/navbar.html:36-37`). El rol **no se puede elegir al registrarse** (`apps/users/forms.py:96-100`; `apps/users/serializers.py:21`).
- **Subida de archivos razonable para un curso.** Lista blanca de extensiones, límite de 20 MB (`apps/resources/forms.py:9-10,50-61`), hash SHA-256 para avisar de duplicados (`apps/resources/views.py:18-23,67`) y descarga siempre como `attachment` a través de una vista que cuenta las descargas con `F()`, sin condiciones de carrera (`apps/resources/views.py:201-210`).
- **Despliegue reproducible.** `render.yaml` crea la BD, genera la `SECRET_KEY` (`generateValue: true`) y pide las claves de B2 con `sync: false`, así que **no hay ningún secreto en el repositorio** (`render.yaml:16-33`; `.gitignore:6`). `seed_demo` es idempotente (`get_or_create`), trae la oferta real de carreras de la UCLV y **no crea cuentas con contraseñas conocidas** (`apps/core/management/commands/seed_demo.py:235-249`).
- **Buenos detalles de interfaz.** Estados vacíos con una llamada a la acción en *home*, asignatura, «Mis recursos» y búsqueda (`templates/home.html:49-52`; `templates/academic/asignatura_detail.html:29-34`; `templates/resources/mis_recursos.html:57-63`; `templates/search.html:78-84`). La paginación conserva los filtros, la búsqueda ignora las tildes y el formulario de edición avisa de que cambiar el archivo borra los comentarios (`templates/resources/recurso_editar.html:54`).

---

## 1. Usabilidad

En el código hay tres roles: `usuario`, `moderador` y `administrador` (`apps/users/models.py:6-9`). No existen «estudiante» ni «profesor». En la práctica solo hay dos experiencias: **usuario registrado** y **superusuario en el admin de Django**.

### 1.1 Roles y cuentas

| # | Problema | Dónde | Recomendación |
|---|---|---|---|
| U1 | **El rol no hace nada.** `es_moderador` y `es_administrador` no se usan en ninguna vista ni plantilla. Un «moderador» ve exactamente lo mismo que un usuario: no tiene cola de pendientes ni puede ocultar comentarios. El perfil le muestra «Rol: Moderador» sin que eso le dé nada. | `apps/users/models.py:26-32` (sin usos); `templates/dashboard.html:16` | Crear una página `/moderacion/` protegida con `UserPassesTestMixin` (`es_moderador`) con los pendientes, los reportes abiertos y acciones de aprobar, rechazar u ocultar. Ver F1. |
| U2 | **El autor no sabe por qué se rechazó su recurso, ni puede corregirlo.** «Mis recursos» muestra el estado «Rechazado», pero no hay ningún campo de motivo. Si edita el recurso, el estado sigue siendo «rechazado» para siempre: no hay forma de volver a enviarlo a revisión. | `apps/resources/models.py:13-17` (sin motivo); `apps/resources/views.py:111-145` (no toca `estado`); `templates/resources/mis_recursos.html:37-38` | Añadir `motivo_moderacion` y, al editar un recurso rechazado, devolverlo a `PENDIENTE` (lo mismo para los aprobados, ver S1). |
| U3 | **La ficha del recurso no dice que está pendiente.** El autor (o cualquiera con el enlace) ve un recurso pendiente igual que uno publicado: botón «Descargar», valoraciones y comentarios. Solo se distinguen los estados retirado y rechazado. | `apps/resources/views.py:183-186`; `templates/resources/recurso_detail.html:57-60` | Mostrar al autor un aviso «Pendiente de revisión» y devolver 404 a los demás (S2). |
| U4 | **Los favoritos no se pueden consultar.** Se puede marcar un recurso, pero no existe ninguna página «Mis favoritos». El perfil solo tiene los datos de la cuenta y un enlace a «Explorar». | `apps/interactions/views.py:71-82`; `templates/dashboard.html` (sin favoritos); `templates/partials/navbar.html:34-35` | Añadir `/perfil/favoritos/` (una `ListView` de `request.user.favoritos`) y enlazarla desde el menú del perfil. |
| U5 | **No hay forma de editar el perfil ni cambiar la contraseña desde la web**, y tampoco hay «¿Olvidaste tu contraseña?». El cambio de contraseña solo existe en la API JWT, que no usa ninguna pantalla. El registro no pide nombre, así que en toda la web se ve el correo de cada usuario (S5). | `apps/users/urls.py:7-20`; `apps/users/api_urls.py:18`; `apps/users/forms.py:33-55` | Usar `PasswordChangeView` y `PasswordResetView` de Django, y una vista para editar el nombre visible. |

### 1.2 Publicar, buscar y descargar

| # | Problema | Dónde | Recomendación |
|---|---|---|---|
| U6 | **No se puede publicar una videoclase.** El tipo «Videoclase (enlace)» aparece en el desplegable, pero el formulario no tiene el campo `url_externa` y exige un archivo. El botón «Ver videoclase» solo aparece en el recurso sembrado por `seed_demo`. | `apps/resources/forms.py:19,23`; `apps/resources/models.py:11,25`; `templates/resources/recurso_detail.html:48-55` | Añadir `url_externa` al formulario, con un `clean()` que exija la URL si `tipo == videoclase` y el archivo en los demás casos. |
| U7 | **«Publicar el primero» no recuerda la asignatura.** Desde una asignatura vacía se llega al formulario con el desplegable sin elegir, entre cientos de asignaturas de todas las carreras. | `templates/academic/asignatura_detail.html:31`; `apps/resources/forms.py:37-39` | Enlazar a `?asignatura=<pk>` y leer ese valor como `initial` en `RecursoCreateView.get`. Agrupar el desplegable por carrera (`<optgroup>`) o añadirle búsqueda. |
| U8 | **El aviso de duplicado llega cuando ya no sirve.** «Ya existe un archivo idéntico en el sistema» aparece **después** de crear el recurso, sin enlace al original. | `apps/resources/views.py:67,91-96` | Comprobar antes de guardar y mostrar «Este archivo ya está en *X*. ¿Publicar de todas formas?» con un enlace, o directamente no permitirlo. |
| U9 | **Se oferta un filtro por año que no existe.** La vista filtra por `ano` y calcula la lista de años, pero en la búsqueda no hay ningún selector de año. La lista de asignaturas incluye todas las de todas las carreras. | `apps/core/views.py:65-67,111`; `templates/search.html:13-34` | Añadir el selector de año (dependiente de la carrera, como ya se hace con la asignatura) o quitar la consulta. |
| U10 | **Paginación con caracteres especiales.** Los enlaces «Anterior» y «Siguiente» se construyen con `{{ k }}={{ v }}` sin codificar. Una búsqueda como `C&C` o `C#` pierde parte del texto al cambiar de página. | `templates/search.html:66,73` | Usar `{% querystring page=page_obj.next_page_number %}` (disponible desde Django 5.1) o `urlencode`. |
| U11 | **Tras borrar un recurso se vuelve a la *home*, no a «Mis recursos»,** aunque el borrado suele hacerse desde esa tabla. | `apps/resources/views.py:151` | `success_url = reverse_lazy('resources:mis_recursos')`. |
| U12 | **Cambiar el archivo borra todos los comentarios y valoraciones** sin posibilidad de deshacerlo. El aviso existe, pero corregir una errata del PDF hace perder la opinión de la comunidad. | `apps/resources/views.py:135-137`; `templates/resources/recurso_editar.html:54` | Guardar versiones del archivo (el modelo ya admite varios `Archivo` por recurso) y marcar las valoraciones anteriores como «de la versión 1», en lugar de borrarlas. Ver F5. |

### 1.3 Comentarios, valoraciones y mensajes

| # | Problema | Dónde | Recomendación |
|---|---|---|---|
| U13 | **El autor puede valorar su propio recurso** (5 estrellas) y comentarlo como si fuera otra persona. Se puede valorar y comentar también recursos pendientes, rechazados o retirados. | `apps/interactions/views.py:21-31,42-54` | Rechazar la valoración si `recurso.autor == request.user` y limitar las interacciones a `estado=APROBADO`. Marcar los comentarios del autor con la insignia «Autor». |
| U14 | **Moderar comentarios solo es posible desde el admin.** En la web, solo el autor del comentario ve «Eliminar». Los reportes no le dan al usuario ningún seguimiento («Tu reporte se ha enviado» y nada más). | `templates/interactions/comentarios_lista.html:18-24`; `apps/interactions/admin.py:7-30` | Integrar ambas cosas en el panel de moderación (U1, F1). |
| U15 | **El formulario de reporte se muestra dos veces**, con dos títulos «Reportar recurso» seguidos: el `<summary>` del `<details>` y el `<h2>` del parcial. | `templates/resources/recurso_detail.html:101-105`; `templates/interactions/reporte_form.html:4` | Quitar el `<h2>` del parcial o el `<summary>`. |

### 1.4 Navegación, accesibilidad y diseño adaptable

| # | Problema | Dónde | Recomendación |
|---|---|---|---|
| U16 | **La barra de navegación no se adapta al móvil.** Logo, «Inicio», «Explorar», el botón «Publicar recurso» y el avatar van en una sola fila sin menú hamburguesa. A 375 px no caben (aproximadamente 480 px de contenido) **(inferido)**. | `templates/partials/navbar.html:2-8` | Ocultar «Inicio» y «Explorar» bajo `sm:` y moverlos al menú del perfil, o añadir un menú desplegable. |
| U17 | **La tabla de «Mis recursos» se corta en el móvil.** Tiene seis columnas dentro de un contenedor `overflow-hidden`, así que lo que no cabe desaparece, incluidos los botones de acción. | `templates/resources/mis_recursos.html:15-16` | `overflow-x-auto`, o tarjetas en lugar de tabla por debajo de `md:`. |
| U18 | **Los campos de búsqueda no tienen `<label>`.** Solo tienen `placeholder` o una primera opción con el nombre del filtro, así que un lector de pantalla anuncia «cuadro de edición» sin decir para qué es. | `templates/search.html:10,13,20,29,37`; `templates/home.html:13` | Añadir `<label class="sr-only">` o `aria-label`. |
| U19 | **El menú de perfil no se cierra con Escape** ni lleva el foco al primer elemento. El borrado de comentarios usa `confirm()` nativo. | `templates/partials/navbar.html:52-66`; `templates/interactions/comentarios_lista.html:21` | Escuchar `keydown` y gestionar el foco. Es menor. |
| U20 | **El login y el registro van pegados a la barra y a los bordes**: el contenedor no tiene margen vertical ni lateral. | `templates/registration/login.html:6`; `templates/registration/register.html:6` | `px-4 py-10` en el contenedor. |
| U21 | **La *home* muestra las 28 carreras como etiquetas** debajo del buscador, lo que empuja los recursos recientes hacia abajo, sobre todo en el móvil. «Asignaturas destacadas» se calcula pero no se pinta en ningún sitio. | `apps/core/views.py:34-42`; `templates/home.html:21-29` | Mostrar 6-8 carreras más «Ver todas» (la vista `academic:carrera_list` ya existe) y pintar las asignaturas destacadas o quitar esa consulta. |

---

## 2. Expansión de features

Ordenadas por el valor que aportan a una plataforma de aula compartida. Varias reutilizan modelos que ya existen (`Reporte`, `Favorito`, varios `Archivo` por recurso, `rol`).

| # | Prioridad | Feature | Por qué / cómo |
|---|---|---|---|
| F1 | **P1** | **Panel de moderación en la web** | Una página para quien tenga `es_moderador`: pendientes con vista previa, reportes agrupados por recurso, acciones de aprobar, rechazar (con motivo), retirar u ocultar comentario, y un historial de quién hizo qué. Da sentido al campo `rol` (U1, S9) y deja el admin solo para los datos maestros. |
| F2 | **P1** | **Notificaciones al autor** | «Tu recurso fue aprobado o rechazado (motivo)», «Tienes un comentario nuevo», «Tu recurso recibió 3 reportes». Un modelo `Notificacion(usuario, texto, url, leida)` y un contador en el avatar. Por correo, más adelante. |
| F3 | **P1** | **Mis favoritos y colecciones** | La página de favoritos que falta (U4), y después «colecciones» con nombre («Final de Cálculo I») que se puedan compartir con los compañeros por enlace. |
| F4 | **P1** | **Búsqueda en la BD con PostgreSQL** | Sustituir el filtrado en Python (B6) por `SearchVector` + `SearchRank`, con la extensión `unaccent`, sobre título, descripción y asignatura. Escala y permite ordenar por relevancia. |
| F5 | **P2** | **Versiones del archivo** | El modelo ya admite varios `Archivo` por recurso (`apps/resources/models.py:44`). En lugar de borrar el anterior y los comentarios (U12), guardar el historial («v2: corregido el ejercicio 3») y descargar la última por defecto. |
| F6 | **P2** | **Vista previa** | Mostrar la primera página del PDF o la imagen en la ficha (con `<iframe>`/`<embed>` desde una URL firmada de B2, ver S3) para decidir antes de descargar 20 MB. |
| F7 | **P2** | **Profesor o «material avalado»** | Un rol `profesor` verificado por el admin que pueda marcar un recurso como «Revisado por el profesor de la asignatura». Es la señal de calidad más útil para un estudiante. |
| F8 | **P2** | **Solicitudes de material** | «Busco el examen final de Señales y Sistemas de 2025»: otros usuarios responden publicando el recurso enlazado a la solicitud. Ayuda a cubrir las asignaturas vacías. |
| F9 | **P2** | **Perfil público y reputación** | Aportes, descargas acumuladas y valoración media del autor. Con un umbral de reputación se podría publicar sin moderación previa (una vez cerrado S1). |
| F10 | **P3** | **Etiquetas y curso académico** | Etiquetas libres (tema 3, parcial, 2024-2025) y el curso del material, para filtrar exámenes por año. |
| F11 | **P3** | **Correo institucional verificado** | Confirmar el correo al registrarse y, opcionalmente, limitarlo a `@uclv.cu` (o marcar esas cuentas como verificadas). Reduce el spam y las cuentas falsas (S6). |
| F12 | **P3** | **Estadísticas para la carrera** | Para moderadores: asignaturas sin material, recursos más descargados por año y reportes por motivo. Ya se tienen los datos (`contador_descargas`, `Reporte`). |

---

## 3. Errores y mejoras de arquitectura

### 3.1 Bugs concretos

| # | Archivo:línea | Problema | Efecto | Recomendación |
|---|---|---|---|---|
| B1 | `apps/resources/views.py:115-134` | Al cambiar el archivo, el **antiguo se borra de B2 dentro de `transaction.atomic()`**, antes de subir el nuevo. Si falla la subida a B2 o el `create`, la transacción deshace el borrado del registro en la BD, pero no el del archivo en B2. | El recurso queda apuntando a un archivo que ya no existe, y la descarga da 404 (`:196-199`). | Subir primero el nuevo y borrar el antiguo **después** del commit: `transaction.on_commit(lambda: storage.delete(nombre_antiguo))`. |
| B2 | `apps/resources/views.py:157-161` | El borrado borra los archivos de B2 **antes** de borrar el recurso (`super().form_valid`), fuera de una transacción. | Si falla el `delete()` de la BD, el recurso sigue existiendo sin archivo. | El mismo patrón que en B1: borrar en la BD y, en `on_commit`, borrar en el almacenamiento. |
| B3 | `apps/resources/admin.py:63,127`; `apps/resources/models.py:23,44`; `apps/core/management/commands/seed_demo.py:304` | Los archivos **solo** se borran en la vista de borrado del autor. El `delete_selected` del admin (tanto de `Recurso` como de `Archivo`), borrar un usuario (en cascada, `autor` usa `CASCADE`) (y, si algún recurso demo llegara a tener archivo, `seed_demo --clear`) borran las filas pero dejan el archivo. | Archivos huérfanos en B2 que nadie puede borrar y que se pagan. Además, los recursos «retirados» o «rechazados» siguen ocupando espacio para siempre. | Una señal `post_delete` en `Archivo` que llame a `instance.archivo.delete(save=False)` dentro de `on_commit`, y así cubrir todos los caminos. Un comando `limpiar_huerfanos` que compare el *bucket* con la tabla. |
| B4 | `apps/resources/forms.py:19,23` | `url_externa` no está en el formulario y el archivo es obligatorio. | El tipo «Videoclase» no se puede publicar como enlace (U6). | Ver U6. |
| B5 | `apps/resources/models.py:24` | El estado por defecto es `APROBADO`. La vista de creación lo pone a `PENDIENTE` a mano (`views.py:77`). | Lo que se cree por otro camino (el admin, la *shell*, el *seed*, una futura API) queda **publicado sin revisión**. | `default=Estado.PENDIENTE` (con una migración) y poner `APROBADO` explícitamente donde haga falta. |
| B6 | `apps/core/views.py:79-95` | Con `q`, la búsqueda **carga en memoria todos los recursos aprobados** (con el `Avg`) y filtra y ordena en Python. La paginación se hace sobre la lista. | Con unos miles de recursos, cada búsqueda lee la tabla entera en cada petición. Funciona en la demo, pero no escala. | Ver F4: `unaccent` + `icontains`, o `SearchVector`, en la BD. |
| B7 | `apps/core/views.py:100` vs `:90` | El orden «Mejor valorados» sin `q` usa `order_by('-promedio')`. En PostgreSQL, **`NULL` va primero en orden descendente**, así que los recursos sin valorar salen **arriba**. Con `q` se usa `promedio or 0` y salen abajo. | Orden incoherente y el contrario del esperado en la búsqueda sin texto. | `F('promedio').desc(nulls_last=True)`. |
| B8 | `apps/core/views.py:40` | «Asignaturas destacadas» se calcula con `Count('recursos')`, que cuenta también los pendientes, rechazados y retirados. Además, no se usa en la plantilla (U21). | Datos incorrectos y una consulta inútil en cada visita a la *home*. | `Count('recursos', filter=Q(recursos__estado='aprobado'))`, o quitarla. |
| B9 | `apps/resources/views.py:178-181` | `except Exception` alrededor de `get_object()`. | Cualquier error (de BD, de programación) se muestra como «Recurso no encontrado» con un 404 y no llega a los logs. | Capturar solo `Http404`. |
| B10 | `apps/interactions/templatetags/interaction_tags.py:10-55`; `templates/resources/recurso_detail.html:89-104` | `datos_interacciones` se ejecuta **cinco veces** por ficha (en cada parcial), y cada vez consulta la valoración del usuario, el favorito y el recuento de valoraciones (el `promedio` y el recuento solo se pasan a uno de los cinco `include`). | Unas 15 consultas repetidas por página **(inferido por lectura; no se midió)**. | Calcular el contexto una vez en `RecursoDetailView.get_context_data` y pasarlo a los parciales, o usar `{% with %}` en la plantilla padre. |
| B11 | `apps/resources/views.py:117-134` | Si se vuelve a subir **el mismo** archivo (mismo hash), igualmente se borra el antiguo de B2 y se sube otra copia. | Un borrado y una subida inútiles a B2, y durante ese intervalo se aplica el riesgo de B1 (si falla la subida, el recurso queda sin archivo). | Si `not archivo_cambiado`, no tocar el almacenamiento. |
| B12 | `apps/interactions/views.py:95-105` | La comprobación «ya reportaste este recurso» es un `exists()` seguido de un `create()`, sin restricción en la BD. | Con doble clic o dos pestañas se crean reportes duplicados. | `UniqueConstraint(recurso, usuario, motivo)` y capturar `IntegrityError`. |
| B13 | `apps/core/management/commands/seed_demo.py:235-266` | El *seed* crea recursos «aprobados» **sin ningún `Archivo`**, y solo si ya existe un superusuario. En un despliegue nuevo de Render no lo hay, así que no se crea ningún recurso. | O no hay recursos de demo, o los que hay muestran «No hay archivos disponibles». | Crear un `Archivo` de ejemplo (un PDF pequeño generado en memoria) y un usuario «demo» **sin contraseña utilizable** (`set_unusable_password()`) como autor. |

### 3.2 Arquitectura

**Apps y dependencias.**

- La división en apps (`users`, `academic`, `resources`, `interactions`, `core`) es clara y casi sin ciclos. `core` y `academic` dependen de `resources` para los listados, e `interactions` de `resources`. Es razonable.
- `apps/academic/admin.py:49-70` **sustituye a nivel global** `AdminSite.get_app_list` para reordenar los modelos. Funciona, pero cambia el comportamiento de todo el admin desde el `admin.py` de una app, al cargarse un módulo. Es mejor un `AdminSite` propio en `config/` o usar `verbose_name` con prefijos.
- La API JWT (`apps/users/api_urls.py`, `serializers.py`, la mitad de `views.py`) **no la usa ninguna pantalla**. Es código duplicado (dos registros con reglas distintas: el web genera el `username` y el de la API lo exige) que hay que mantener y asegurar (S6). Si no está prevista una app móvil, conviene quitarla.

**Vistas y servicios.**

- Toda la lógica está en las vistas. La creación del `Archivo` (hash, mime, tamaño) está **copiada** entre `RecursoCreateView.post` y `RecursoUpdateView.form_valid` (`apps/resources/views.py:65-86` y `:117-134`).
- `RecursoEditForm` vive en `views.py` (`:26-36`) y no en `forms.py`.
- Conviene un `apps/resources/services.py` con `publicar_recurso()`, `reemplazar_archivo()` y `cambiar_estado()`, que sería el único sitio donde se decide el estado (S1, B5) y se borran archivos con `on_commit` (B1-B3).

**Modelos y migraciones.**

- Las migraciones están al día con los modelos que he revisado (`resources/0001` refleja los índices, la restricción única y `default='aprobado'`).
- `on_delete`:
  - `Recurso.asignatura` con `PROTECT` está bien.
  - `Recurso.autor` con `CASCADE` (`apps/resources/models.py:23`) hace que **borrar una cuenta borre todo su material** (y deje los archivos huérfanos, B3). En una plataforma de material compartido suele preferirse `SET_NULL` (con «Autor eliminado») o desactivar la cuenta.
  - En el resto de la cadena académica se usa `CASCADE`, pero queda frenado por el `PROTECT` de `Recurso`. Es coherente.
- El modelo permite **varios archivos por recurso** (`related_name='archivos'`, una restricción única por hash), pero la interfaz trabaja con uno solo (`recurso.archivos.first()` en `views.py:119` y `recurso_editar.html:45`). Hay que decidir: o un `OneToOneField`, o soportar varios (F5).
- Índices que faltan para los accesos reales:
  - `Comentario(recurso, activo, -fecha)`, que es la consulta de cada ficha.
  - `Reporte(estado)` para la cola de moderación.
  - `Valoracion.recurso` ya tiene índice por la FK.
- `Reporte` no tiene restricción de unicidad (B12) y `Reporte.descripcion` no tiene límite de longitud (`apps/interactions/forms.py:65-69`).

**Archivos en B2.** Lo resumen B1, B2, B3 y B11:

- Solo se limpia en el camino «feliz» del autor, y fuera del ciclo de la transacción.
- El nombre en B2 es `recursos/AAAA/MM/<nombre original>` (`apps/resources/models.py:45`), que es predecible (ver S3).
- **Recomendación:** generar un `upload_to` con UUID, poner la señal `post_delete` con `on_commit` y hacer el comando de limpieza.

**Tests.**

- **¿Se ejecutan con el *runner* por defecto? Sí, por análisis estático.** `tests_b2/` y `tests_b3/` tienen `__init__.py`, así que `unittest` entra en ellos y encuentra `test_borrado.py` y `test_mis_recursos.py`. `tests_b4_admin.py` y `tests_estado_publicacion.py` cumplen el patrón `test*.py`. **No he podido ejecutarlos** (revisión de solo lectura).
- Los tests **exigen PostgreSQL y un `.env`**. Sin `DATABASE_URL`, `env('DB_NAME')` no tiene valor por defecto y lanza `ImproperlyConfigured` (`config/settings.py:112-121`). No hay CI que los ejecute.
- **Cobertura muy desigual:**
  - `resources` tiene 27 tests.
  - `users` tiene 11, pero solo de la API JWT; el registro y el login **web**, que son los que se usan, no tienen ninguno.
  - `academic` y `core` tienen el `tests.py` vacío.
  - **`interactions` tiene 0.** El `apps/interactions/tests.py` de Aitana (118 líneas, `0eee4e1`) **se borró** en `9f14f74` («feat: eliminar comentario…»), un commit de otra persona cuyo mensaje no lo menciona.
- **Hay un test que fija un comportamiento inseguro.** `tests_estado_publicacion.py:90-112` (`test_editar_recurso_aprobado_existente_no_cambia_su_estado`) comprueba que un recurso aprobado **sigue aprobado** tras editarlo. Hay que invertirlo al corregir S1.
- **Tests duplicados.** `tests.py:148` y `tests_b2/test_borrado.py:68` se llaman igual y prueban lo mismo.
- `tests_b2` crea el `TemporaryDirectory` en el cuerpo de la clase (`test_borrado.py:15`), es decir, al importar el módulo, y no en `setUpClass`.
- Ningún test cubre el almacenamiento en B2 (todos usan `FileSystemStorage` porque `DEBUG=True`) ni los casos de abuso de S1 y S2.

**Despliegue en Render.**

- `build.sh` es correcto:
  - Tiene el modo `100755` en git y finales de línea LF en el *blob*. En la copia de trabajo de Windows está con CRLF por `core.autocrlf=true`; un `.gitattributes` con `*.sh text eol=lf` evitaría sustos.
  - Ejecuta `collectstatic` antes de `migrate`.
  - Usa `set -o errexit`.
- **El *seed* no se ejecuta en cada despliegue**, y está bien así. Pero tampoco se ejecuta nunca: depende de `SEED_DEMO=True` (`build.sh:8-10`), que no está en `render.yaml` ni documentado en el README. Además, sin superusuario no crea recursos (B13), y `build.sh` no tiene ninguna forma de crearlo (por ejemplo, `createsuperuser --noinput` con `DJANGO_SUPERUSER_*`).
- **El almacenamiento depende de `DEBUG`** (`config/settings.py:173`). Un entorno de pruebas con `DEBUG=True` guardaría los archivos en el disco efímero de Render y los perdería en cada despliegue. Si falta alguna variable `B2_*`, `os.getenv` devuelve `None` y `MEDIA_URL` queda como `"None/None/"` sin ningún error (`:174-182`). Es mejor un indicador `USE_B2` y validar que estén las cinco variables.
- **Estáticos.** WhiteNoise con `CompressedManifestStaticFilesStorage` está bien. Pero el CSS sale de `cdn.tailwindcss.com` (`templates/base.html:8`), un *script* que **no está pensado para producción** (compila en el navegador en cada visita) y que deja la app sin estilos si el CDN no carga. Conviene compilar Tailwind (CLI) a `static/`.
- **Gunicorn** arranca con la configuración por defecto (`render.yaml:7`): un *worker* síncrono y 30 s de *timeout*. La descarga pasa por Django (`FileResponse` leyendo de B2) y la subida de hasta 20 MB también, así que un par de descargas lentas bloquean el servicio **(inferido)**. Para las descargas, es mejor redirigir a una URL firmada de B2 (S3).
- `healthCheckPath: '/'` hace cuatro consultas a la BD por *health check*. Una ruta `/healthz` ligera es suficiente.
- **Plan *free*.** La BD gratuita de Render caduca pasados unos días (30 en la política actual) **(inferido, externo al código)**. Conviene tenerlo en cuenta para la defensa.

**README frente a la realidad.**

| README dice / omite | Realidad |
|---|---|
| Solo explica `seed_demo` y `--clear` (15 líneas en total). | No hay instalación, variables de entorno, PostgreSQL obligatorio, cómo crear el superusuario, cómo ejecutar los tests ni cómo desplegar en Render y B2. |
| «Poblar la base de datos con la oferta académica de la UCLV **y recursos de ejemplo**» | Los recursos solo se crean si ya hay un superusuario, y no tienen archivo (B13). |
| No menciona `SEED_DEMO` | `build.sh:8` depende de esa variable, que no está en `render.yaml`. |
| No menciona la API `/api/auth/` | Existe y está abierta (S6). |

**Higiene de git del equipo.**

- **Dos identidades para la misma persona.** `Kathelyn05` (2 commits) y `¨Kathelyn05¨` (13 commits). La segunda tiene diéresis en el nombre, por un error al configurar `user.name`. Las estadísticas por autor salen partidas.
- **Reparto.** Contando sin *merges*: Kathelyn 15 commits, Amanda 4, Aitana 2 y Ana 2. Los tres *merges* (`955117b`, `2945b48`, `5f15b5c`) son locales («Merge remote-tracking branch…»), sin *pull request* ni revisión.
- **Mensajes poco útiles.** Tres commits se llaman solo `fix` (`6fdd909`, `51dc4fd`, y `3e27d84` «fix media»), y dos se llaman igual (`d7bdc7b`, `daea9eb`). `6fdd909` cambia el nombre de una URL, un mensaje y una redirección. `9f14f74` mezcla una *feature* con el **borrado de los tests de otra compañera**.
- **Archivos subidos por usuarios en el historial.** `a29c64f` (directamente en `main`) y `41fd86f` y `77a2a4f` (rama de Amanda, llegaron con el *merge* `2945b48`; `9d53afa` borró uno que `77a2a4f` volvió a añadir) metieron cinco archivos en `media/recursos/2026/11/` (unos 4,6 MB; uno de los PDF tiene nombre de persona). En esas ramas `.gitignore` aún no incluía `media/` (lo añadió Ana en `0df27fa`, hoy línea 27). `51dc4fd` lo volvió a añadir en la línea 18, así que ahora está duplicado, y `3e27d84` quitó los archivos del árbol, pero **siguen en el historial** y en `origin`. Ver S10.

---

## 4. Seguridad

| Sev. | # | Hallazgo | Dónde | Recomendación |
|---|---|---|---|---|
| 🔴 | S1 | **Saltarse la moderación editando.** El formulario de edición no incluye `estado`, así que `form.save()` lo conserva. Un usuario publica un PDF inocente, espera a que lo aprueben y después **sube cualquier otro archivo** (o cambia el título y la descripción) **sin que vuelva a revisión**. El cambio de archivo incluso borra los comentarios y valoraciones que podrían alertar a otros (`:135-137`). El test `tests_estado_publicacion.py:90-112` comprueba justo esto como comportamiento correcto. | `apps/resources/views.py:100-145`; `apps/resources/forms.py:23`; `apps/resources/tests_estado_publicacion.py:90-112` | Si cambia el archivo (o el título, la descripción o la asignatura) de un recurso `APROBADO` o `RECHAZADO`, ponerlo en `PENDIENTE` (o publicar la versión nueva como pendiente y dejar la aprobada visible hasta revisarla). Bloquear la edición de los `RETIRADO`. Invertir el test. |
| 🟠 | S2 | **El contenido sin revisar es público.** `RecursoDetailView` no filtra por estado: un recurso **pendiente** se ve entero. `ArchivoDownloadView` solo bloquea los retirados y los rechazados (`:193`), así que **los pendientes se descargan sin iniciar sesión**. Los ids son secuenciales (`/recursos/<pk>/`, `/recursos/archivos/<pk>/descargar/`), así que basta con recorrerlos. Además, se pueden valorar, comentar y marcar como favoritos (U13). | `apps/resources/views.py:164-187,190-199`; `apps/resources/urls.py:19-20`; `apps/interactions/views.py:22,43,74,88` | Un *queryset* común `visibles_para(user)`: `APROBADO` para todos, más los propios del autor, más todos para los moderadores. Usarlo en el detalle, la descarga y las interacciones. Devolver 404 (no 403) para no confirmar que existe. |
| 🟠 | S3 | **Archivos accesibles directamente desde B2.** Con `AWS_QUERYSTRING_AUTH = False` y `MEDIA_URL` apuntando al *endpoint* público, la configuración da por hecho un *bucket* **público** **(inferido: depende de la configuración del *bucket* en B2, que no está en el repo)**. La clave del objeto es `recursos/AAAA/MM/<nombre original>`, fácil de adivinar. Si el *bucket* es público, retirar o rechazar un recurso **no impide descargarlo** desde B2, y el control de S2 se salta igualmente. | `config/settings.py:180-182`; `apps/resources/models.py:45` | *Bucket* privado, `AWS_QUERYSTRING_AUTH = True` con una caducidad corta, y que `ArchivoDownloadView` redirija a `archivo.archivo.url` (URL firmada) tras comprobar los permisos (además, libera a Gunicorn). `upload_to` con un UUID en lugar del nombre original. |
| 🟠 | S4 | **Configuración insegura por defecto y sin endurecer para producción.** `DEBUG` es `True` por defecto, y la `SECRET_KEY` por defecto (`django-insecure-…`) está en el repositorio. Si Render arranca sin las variables (o alguien despliega fuera de `render.yaml`), se firma con una clave pública. No hay `SECURE_PROXY_SSL_HEADER` (detrás del proxy de Render, `request.is_secure()` es `False`), ni `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS` o `SECURE_SSL_REDIRECT`. | `config/settings.py:29-35`, sin ningún `SECURE_*` ni `*_COOKIE_SECURE` | `DEBUG=False` por defecto. Si `not DEBUG` y la `SECRET_KEY` falta o empieza por `django-insecure`, lanzar `ImproperlyConfigured`. En producción: `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')`, cookies `Secure`, HSTS (empezar con 1 día y subir), `SECURE_SSL_REDIRECT`. Comprobarlo con `manage.py check --deploy`. |
| 🟠 | S5 | **El correo de cada usuario es público.** El registro no pide nombre, así que `get_full_name` está vacío y las plantillas muestran el **email** del autor en cada recurso y en cada comentario, también a los visitantes anónimos. Es fácil de recolectar para spam. | `apps/users/forms.py:33-55`; `templates/resources/recurso_detail.html:34`; `templates/interactions/comentarios_lista.html:12` | Mostrar `username` (o un nombre visible) y no usar nunca el email como valor por defecto. Pedir un nombre visible al registrarse. |
| 🟠 | S6 | **No hay ningún límite de peticiones.** Ni en el login web y `/admin/login/` (fuerza bruta), ni en el registro web o por API (`AllowAny`, sin verificar el correo), ni en los comentarios, reportes o subidas (20 MB cada una, sin límite diario: **coste en B2**). DRF no tiene `DEFAULT_THROTTLE_*`. | `config/settings.py:197-204`; `apps/users/views.py:51-62`; `apps/interactions/views.py:40-56`; `apps/resources/views.py:53-97` | `django-axes` para el login web y el admin. Límites en DRF (o quitar la API, ver 3.2). Un límite por usuario de subidas al día y de comentarios por minuto (con `django-ratelimit` o la caché). Verificar el correo (F11). |
| 🟡 | S7 | **Se confía en cualquier subdominio de `onrender.com`.** El código **fuerza** a añadir `https://*.onrender.com` a `CSRF_TRUSTED_ORIGINS`, aunque se configure otro valor, y `render.yaml` lo repite. Cualquier otra app de Render (de cualquier persona) pasa la comprobación de `Origin`. Sigue haciendo falta el *token*, y `onrender.com` está en la *Public Suffix List* **(inferido)**, así que el impacto es bajo, pero es una defensa que se pierde sin necesidad. | `config/settings.py:42-47`; `render.yaml:23` | Dejar solo `https://aula-compartida.onrender.com` (y el dominio propio, si lo hay). Con `SECURE_PROXY_SSL_HEADER` (S4) ni siquiera hace falta para el propio dominio. |
| 🟡 | S8 | **Validación de archivos solo por extensión.** No se comprueba el contenido (*magic bytes*). Se aceptan `.doc` y `.ppt`, formatos que admiten macros. El `tipo_mime` lo envía el cliente, se guarda tal cual y se sirve como `Content-Type`. El tamaño se comprueba **después** de recibir el archivo entero. Atenuantes: la descarga es `attachment` y `nosniff` está activo por defecto. | `apps/resources/forms.py:50-61`; `apps/resources/views.py:83,209` | Validar con `python-magic` o con las firmas de PDF, ZIP (OOXML) y JPEG/PNG. Calcular el MIME en el servidor. Valorar quitar `.doc` y `.ppt`. Rechazar por `CONTENT_LENGTH` antes de leer el cuerpo. |
| 🟡 | S9 | **El modelo de roles empuja a usar superusuarios.** `rol` no se comprueba en ninguna parte (U1). El admin de usuarios quita `groups` y `user_permissions` de los *fieldsets* y además se da de baja el admin de `Group`. Así que no hay forma de darle a un moderador **solo** permisos sobre `Recurso`, `Comentario` y `Reporte`: o es superusuario (con acceso a todo, incluido cambiar contraseñas y roles), o no puede moderar. | `apps/users/admin.py:21-34,51`; `apps/users/models.py:12-32` | Un grupo «Moderadores» con permisos mínimos (creado en una migración de datos) y una señal que sincronice `rol` → grupo + `is_staff`. Mejor aún, moderar desde la web (F1) sin dar acceso al admin. |
| 🟡 | S10 | **El historial de git contiene archivos subidos por usuarios**, uno de ellos con nombre de persona. Siguen en `origin` aunque ya no estén en el árbol. | commits `a29c64f` (en `main`), `41fd86f`, `9d53afa`, `77a2a4f` (*merge* `2945b48`); quitados en `3e27d84` | Si contienen datos personales: `git filter-repo --path media --invert-paths` y *push* forzado de forma coordinada en el equipo (todas las ramas). Si no, al menos tenerlo en cuenta y no volver a hacerlo (`.gitignore` ya lo cubre). |
| 🟡 | S11 | **El *script* de terceros se carga sin SRI ni CSP.** `cdn.tailwindcss.com` ejecuta JavaScript en todas las páginas, incluidas el login y el admin propio. Si el CDN se viera comprometido, tendría acceso total a la sesión. | `templates/base.html:8` | Compilar Tailwind a un CSS estático (ver 3.2) y añadir una CSP básica (`django-csp`). |
| ℹ️ | S12 | **Lo que está bien.** No hay XSS: ningún `|safe`, `mark_safe` ni `autoescape off`, y el *templatetag* `datos_interacciones` devuelve datos, no HTML. `url_externa` es un `URLField` (rechaza `javascript:`) y el enlace lleva `rel="noopener noreferrer"`. Todos los POST llevan `{% csrf_token %}` y el `CsrfViewMiddleware` está activo. El *clickjacking* está cubierto por `XFrameOptionsMiddleware`. No hay IDOR de escritura (editar, borrar recurso, borrar comentario). El rol no se puede elegir al registrarse. No hay cuentas sembradas con contraseña ni secretos en el repo (`B2_*` con `sync: false`). Las contraseñas usan los cuatro validadores de Django. Las dependencias están fijadas y son recientes (Django 5.2 LTS). Detalles: `django-filter` está en `requirements.txt` pero no se usa ni está en `INSTALLED_APPS`, y se instalan a la vez `psycopg` y `psycopg-binary`. No he ejecutado `pip-audit` porque la revisión era de solo lectura. | `templates/**`; `apps/resources/models.py:25`; `templates/resources/recurso_detail.html:50`; `config/settings.py:69-79,128-141`; `requirements.txt:7,13-14` | Quitar `django-filter` si no se va a usar y dejar solo `psycopg[binary]`. Añadir `pip-audit` a un CI mínimo (GitHub Actions con un servicio PostgreSQL), que además ejecute los tests. |

---

## 5. Conclusión y próximos pasos

Han construido una plataforma **completa en su recorrido principal y agradable de usar**. El modelo académico es sólido, las plantillas están cuidadas y en español, los permisos de escritura son correctos y el despliegue en Render y B2 está planteado sin secretos en el repositorio. El salto que falta es **hacer que la moderación sea real**. Hoy, lo que no se ha revisado se descarga (S2), lo aprobado se puede sustituir sin revisión (S1) y el rol de moderador no existe en la práctica (S9, U1). Lo segundo es cuidar el ciclo de vida de los archivos en B2 (B1-B3) y **trabajar como equipo en git**: no borrar el trabajo de otra persona sin hablarlo, escribir mensajes descriptivos y usar *pull requests*.

**Prioridad 1 (antes de enseñarlo como producto o abrirlo a usuarios reales)**

1. **S1:** devolver a `PENDIENTE` todo recurso editado e invertir `tests_estado_publicacion.py:90-112`.
2. **S2 / S3:** un único *queryset* de visibilidad en el detalle, la descarga y las interacciones. *Bucket* privado con URL firmada y nombres con UUID.
3. **S4:** `DEBUG=False` y `SECRET_KEY` obligatoria en producción, `SECURE_PROXY_SSL_HEADER`, cookies `Secure` y HSTS. Pasar `check --deploy`.
4. **S5:** dejar de mostrar los correos.
5. **B1 / B2 / B3:** borrar los archivos de B2 en `on_commit` con una señal `post_delete`.
6. **Tests:** recuperar `apps/interactions/tests.py` desde `0eee4e1` (`git show 0eee4e1:apps/interactions/tests.py`), adaptarlo y añadir tests de S1 y S2.

**Prioridad 2**

7. **F1 / U1 / U2 / S9:** panel de moderación en la web basado en `rol`, motivo de rechazo y reenvío a revisión.
8. **S6:** límites en el login, el registro, los comentarios y las subidas, o quitar la API JWT si no se usa.
9. **B5, B7, B8, B9, B12:** estado por defecto `PENDIENTE`, `nulls_last`, recuento solo de aprobados, `except Http404` y la restricción única en los reportes.
10. **U4, U6 / B4, U13:** página de favoritos, publicar videoclases y no permitir que el autor valore lo suyo.
11. **Despliegue y README:** documentar `.env`, PostgreSQL, el superusuario, `SEED_DEMO`, B2 y los tests. Desacoplar B2 de `DEBUG` y validar las variables. Arreglar el *seed* (B13). Tailwind compilado (S11).
12. **Git:** unificar la identidad (`git config --global user.name "Kathelyn05"`), `.gitattributes`, mensajes descriptivos, PRs con revisión de al menos otra persona, y decidir si se limpia `media/` del historial (S10).

**Prioridad 3**

13. **U7-U12, U14-U21:** asignatura preseleccionada, duplicados antes de guardar, filtro por año, paginación codificada, la barra y la tabla en el móvil, etiquetas accesibles y la *home* más ligera.
14. **B6 / F4, B10, B11:** búsqueda en PostgreSQL, un solo cálculo de las interacciones por ficha y no volver a subir un archivo idéntico.
15. **F2, F3, F5-F12:** notificaciones, colecciones, versiones, vista previa, material avalado por profesores, solicitudes, reputación, etiquetas, correo institucional y estadísticas.
16. **S7, S8, S12:** `CSRF_TRUSTED_ORIGINS` exacto, validación del contenido de los archivos, limpieza de `requirements.txt` y `pip-audit` en CI.
