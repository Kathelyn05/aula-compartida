from django.conf import settings
from django.db import models


class Notificacion(models.Model):
    class Tipo(models.TextChoices):
        RECURSO_APROBADO = 'recurso_aprobado', 'Recurso aprobado'
        RECURSO_RECHAZADO = 'recurso_rechazado', 'Recurso rechazado'
        RECURSO_RETIRADO = 'recurso_retirado', 'Recurso retirado'
        COMENTARIO_NUEVO = 'comentario_nuevo', 'Comentario nuevo'
        REPORTE_RECIBIDO = 'reporte_recibido', 'Reporte recibido'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificaciones',
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    texto = models.CharField(max_length=255)
    url = models.CharField(max_length=500, blank=True)
    leida = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Notificación'
        verbose_name_plural = 'Notificaciones'
        ordering = ['-fecha']
        indexes = [
            models.Index(fields=['usuario', 'leida', '-fecha']),
        ]

    def __str__(self):
        return f'{self.get_tipo_display()} · {self.usuario}'
