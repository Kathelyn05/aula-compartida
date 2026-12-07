# AulaCompartida

## Datos de demostración

Poblar la base de datos con la oferta académica de la UCLV y recursos de ejemplo:

```bash
python manage.py seed_demo
```

Eliminar los datos creados por el comando y volver a crearlos:

```bash
python manage.py seed_demo --clear
```

## Usuario moderador

Crear o actualizar el usuario moderador de forma idempotente:

```bash
python manage.py create_moderator
```

Valores por defecto en local:

- Email: `moderador@aulacompartida.com`
- Contraseña: `Moderador12345`
- Usuario: `moderador`

Se pueden sobrescribir con las variables de entorno `MODERATOR_EMAIL`,
`MODERATOR_PASSWORD`, `MODERATOR_USERNAME`, `MODERATOR_FIRST_NAME` y
`MODERATOR_LAST_NAME`.

En producción (`DEBUG=False`), `MODERATOR_PASSWORD` es obligatoria. En Render se
puede ejecutar desde `build.sh` definiendo `CREATE_MODERATOR=True`.
