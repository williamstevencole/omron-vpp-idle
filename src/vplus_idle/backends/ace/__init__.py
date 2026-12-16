"""BackendAce: el controlador eV+ (emulador de ACE o robot real) por omron_ace.

- backend.py:   BackendAce: conexión, comandos, programas y posiciones.
- conexion.py:  cargar la DLL de ACE y conectar sin colgarse (se abandona si no responde).
- lectura.py:   lo que se lee en segundo plano (posición, estado) y la salud del enlace.
- jog.py:       jog continuo (programa idle.jog) y en pasos (DRIVE, MOVES).

pythonnet y la DLL de ACE se cargan recién al conectar, así el modo simulador
funciona en una PC sin ACE.
"""

from .backend import BackendAce

__all__ = ["BackendAce"]
