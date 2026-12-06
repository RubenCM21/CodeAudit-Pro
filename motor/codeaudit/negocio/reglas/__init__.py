"""Al importar el paquete se registran todas las reglas."""
from . import diseno, errores, flujo, lenguajes, nulos, practicas, recursos, seguridad  # noqa: F401
from .base import REGLAS

__all__ = ["REGLAS"]
