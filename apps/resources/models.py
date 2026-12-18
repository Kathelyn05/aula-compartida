import os

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify


class Recurso(models.Model):
    class Tipo(models.TextChoices):
        APUNTE = 'apunte', 'Apuntes y resúmenes'
        EJERCICIO = 'ejercicio', 'Ejercicios resueltos'
        LIBRO = 'libro', 'Libros y documentos'
        EXAMEN = 'examen', 'Exámenes anteriores'
        VIDEOCLASE = 'videoclase', 'Videoclase (enlace)'

    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente de revisión'
        APROBADO = 'aprobado', 'Aprobado'
        RECHAZADO = 'rechazado', 'Rechazado'
        RETIRADO = 'retirado', 'Retirado'

    titulo = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    asignatura = models.ForeignKey('academic.Asignatura', on_delete=models.PROTECT, related_name='recursos')
    curso_academico = models.CharField(
        max_length=9,
        blank=True,
        help_text='Ej: 2024-2025',
        validators=[
            RegexValidator(
                regex=r'^\d{4}-\d{4}$',
                message='Usa el formato AAAA-AAAA (ej.: 2024-2025).',
            )
        ],
    )
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='recursos',
    )
    avalado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='recursos_avalados',
    )
    fecha_avalado = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    motivo_moderacion = models.TextField(
        blank=True,
        default='',
        verbose_name='Motivo de moderación',
        help_text='Rellenado por el moderador al rechazar o retirar.',
    )
    url_externa = models.URLField(blank=True, help_text='Solo para videoclases')
    contador_descargas = models.PositiveIntegerField(default=0)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Recurso'
        verbose_name_plural = 'Recursos'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['estado', 'asignatura']),
            models.Index(fields=['-fecha_creacion']),
        ]

    def __str__(self):
        return self.titulo

    @property
    def nombre_autor(self):
        if self.autor:
            return self.autor.nombre_visible
        return 'Autor eliminado'


class Etiqueta(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(unique=True)
    recursos = models.ManyToManyField(
        Recurso,
        related_name='etiquetas',
        blank=True,
    )

    class Meta:
        verbose_name = 'Etiqueta'
        verbose_name_plural = 'Etiquetas'
        ordering = ['nombre']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nombre) or 'etiqueta'
            slug = base
            contador = 1
            while (
                Etiqueta.objects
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


class Solicitud(models.Model):
    class Estado(models.TextChoices):
        ABIERTA = 'abierta', 'Abierta'
        RESUELTA = 'resuelta', 'Resuelta'
        CERRADA = 'cerrada', 'Cerrada'

    titulo = models.CharField(max_length=200)
    descripcion = models.TextField()
    asignatura = models.ForeignKey(
        'academic.Asignatura',
        on_delete=models.PROTECT,
        related_name='solicitudes',
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='solicitudes',
    )
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.ABIERTA,
    )
    fecha = models.DateTimeField(auto_now_add=True)
    recurso_respuesta = models.ForeignKey(
        Recurso,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='solicitudes_respondidas',
    )

    class Meta:
        verbose_name = 'Solicitud'
        verbose_name_plural = 'Solicitudes'
        ordering = ['-fecha']

    def __str__(self):
        return self.titulo


class Archivo(models.Model):
    recurso = models.ForeignKey(Recurso, on_delete=models.CASCADE, related_name='archivos')
    archivo = models.FileField(upload_to='recursos/%Y/%m/')
    nombre_original = models.CharField(max_length=255)
    tipo_mime = models.CharField(max_length=100, blank=True)
    tamano_bytes = models.BigIntegerField(default=0)
    hash_sha256 = models.CharField(max_length=64, db_index=True)
    es_vigente = models.BooleanField(default=True, verbose_name='Versión vigente')
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Archivo'
        verbose_name_plural = 'Archivos'
        constraints = [
            models.UniqueConstraint(
                fields=['recurso'],
                condition=models.Q(es_vigente=True),
                name='un_archivo_vigente_por_recurso',
            ),
        ]

    def __str__(self):
        return self.nombre_original

    @property
    def extension(self):
        nombre = self.nombre_original or (self.archivo.name if self.archivo else '')
        return os.path.splitext(nombre)[1].lower()

    @property
    def es_imagen(self):
        return self.extension in {'.jpg', '.jpeg', '.png'}

    @property
    def es_pdf(self):
        return self.extension == '.pdf'
