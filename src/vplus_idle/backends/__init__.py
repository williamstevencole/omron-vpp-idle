"""Backends: a dónde se mandan los comandos de la consola.

- Simulador: intérprete local de un subconjunto de V+.
- BackendAce: el controlador eV+ (emulador de ACE o robot real).

Para agregar otro destino, escribir una clase que cumpla backends.base.Backend.
"""

from .ace import BackendAce
from .base import Backend, ConProgramas, FichaRobot, Resultado
from .simulador import Simulador

__all__ = ["Backend", "BackendAce", "ConProgramas", "FichaRobot", "Resultado", "Simulador"]
