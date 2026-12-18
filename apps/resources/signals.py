from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Archivo


@receiver(post_delete, sender=Archivo)
def borrar_archivo_de_b2(sender, instance, **kwargs):
    if not instance.archivo:
        return
    nombre = instance.archivo.name
    if not nombre:
        return
    storage = instance.archivo.storage
    transaction.on_commit(lambda n=nombre, s=storage: s.delete(n))
