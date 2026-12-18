from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils.text import slugify


class Valoracion(models.Model):
    recurso = models.ForeignKey('resources.Recurso', on_delete=models.CASCADE, related_name='valoraciones')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='valoraciones')
    puntuacion = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    fecha = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Valoración'
        verbose_name_plural = 'Valoraciones'
        constraints = [
            models.UniqueConstraint(fields=['recurso', 'usuario'], name='una_valoracion_por_usuario'),
        ]


class Comentario(models.Model):
    recurso = models.ForeignKey('resources.Recurso', on_delete=models.CASCADE, related_name='comentarios')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='comentarios')
    texto = models.TextField()
    activo = models.BooleanField(default=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Comentario'
        verbose_name_plural = 'Comentarios'
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['recurso', 'activo', '-fecha']),
        ]


class Favorito(models.Model):
    recurso = models.ForeignKey('resources.Recurso', on_delete=models.CASCADE, related_name='favoritos')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favoritos')
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Favorito'
        verbose_name_plural = 'Favoritos'
        constraints = [
            models.UniqueConstraint(fields=['recurso', 'usuario'], name='un_favorito_por_usuario'),
        ]


class Coleccion(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='colecciones',
    )
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    slug = models.SlugField(unique=True)
    publica = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)
    recursos = models.ManyToManyField(
        'resources.Recurso',
        through='ColeccionRecurso',
        related_name='en_colecciones',
    )

    class Meta:
        verbose_name = 'Colección'
        verbose_name_plural = 'Colecciones'
        ordering = ['-fecha']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nombre) or 'coleccion'
            slug = base
            contador = 1
            while (
                Coleccion.objects
                .filter(slug=slug)
                .exclude(pk=self.pk)
                .exists()
            ):
                slug = f'{base}-{contador}'
                contador += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class ColeccionRecurso(models.Model):
    coleccion = models.ForeignKey(Coleccion, on_delete=models.CASCADE)
    recurso = models.ForeignKey('resources.Recurso', on_delete=models.CASCADE)
    orden = models.IntegerField(default=0)
    fecha_agregado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Recurso de colección'
        verbose_name_plural = 'Recursos de colección'
        unique_together = (('coleccion', 'recurso'),)
        ordering = ['orden', 'fecha_agregado']

    def __str__(self):
        return f'{self.coleccion.nombre} - {self.recurso.titulo}'


class Reporte(models.Model):
    class Motivo(models.TextChoices):
        INCORRECTO = 'incorrecto', 'Material incorrecto'
        DUPLICADO = 'duplicado', 'Duplicado'
        DERECHOS = 'derechos', 'Derechos de autor'
        OFENSIVO = 'ofensivo', 'Contenido ofensivo'
        OTRO = 'otro', 'Otro'

    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        RESUELTO = 'resuelto', 'Resuelto'
        DESCARTADO = 'descartado', 'Descartado'

    recurso = models.ForeignKey('resources.Recurso', on_delete=models.CASCADE, related_name='reportes')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reportes')
    motivo = models.CharField(max_length=20, choices=Motivo.choices)
    descripcion = models.TextField(blank=True, max_length=1000)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Reporte'
        verbose_name_plural = 'Reportes'
        ordering = ['-fecha']
        constraints = [
            models.UniqueConstraint(
                fields=['recurso', 'usuario', 'motivo'],
                name='un_reporte_por_recurso_usuario_motivo',
            ),
        ]
        indexes = [
            models.Index(fields=['estado']),
        ]
