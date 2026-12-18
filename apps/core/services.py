from .models import Notificacion


def notificar(usuario, tipo, texto, url='', actor=None):
    if usuario is None:
        return None
    if actor is not None and actor.pk == usuario.pk:
        return None

    return Notificacion.objects.create(
        usuario=usuario,
        tipo=tipo,
        texto=texto[:255],
        url=url[:500],
    )
