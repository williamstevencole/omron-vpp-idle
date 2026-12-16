"""Backends: a dónde se mandan los comandos de la consola.

- Simulador: intérprete local de un subconjunto de V+.
- BackendAce: el controlador eV+ (emulador de ACE o robot real).

Para agregar otro destino, escribir una clase que cumpla backends.base.Backend
(lo más fácil: heredar de BackendBase). La consola los pide a backends.fabrica.
"""

from .ace import BackendAce
from .base import Backend, BackendBase, Capacidad, ConProgramas, FichaRobot, Resultado
from .simulador import Simulador

__all__ = ["Backend", "BackendAce", "BackendBase", "Capacidad", "ConProgramas", "FichaRobot", "Resultado",
           "Simulador"]
