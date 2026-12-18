from django.contrib import admin
from django.utils.text import Truncator

from .models import Notificacion


@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'tipo', 'texto_truncado', 'leida', 'fecha')
    list_filter = ('tipo', 'leida')
    search_fields = ('usuario__email', 'texto')

    def texto_truncado(self, obj):
        return Truncator(obj.texto).chars(60)

    texto_truncado.short_description = 'Texto'
