"""Comandos de la consola: todo lo que empieza con / (lo atiende el IDLE, no el robot).

- base.py:        el registro (@comando, COMANDOS, entradas) y ejecutar_comando.
- ayuda.py:       /ayuda y /limpiar.
- conexion.py:    /ace, /conectar, /desconectar.
- robot.py:       /robot, /estado, /alcance, /velocidad, /potencia, /parar, /panico.
- programas.py:   /programa, /cargar, /guardar, /correr.
- movimiento.py:  /puntos, /aqui, /punto, /ir, /jog.
- actualizar.py:  /actualizar (versiones nuevas desde GitHub Releases).

Cada archivo registra sus comandos al importarse: por eso se importan todos aquí,
antes de que alguien arme la ayuda o el autocompletado. Cómo se agrega uno: base.py.
"""

from . import ayuda, conexion, robot, programas, movimiento, actualizar  # noqa: F401 - registran sus comandos
from .ayuda import panel_ayuda
from .base import COMANDOS, GRUPOS, comando, ejecutar_comando, entradas

__all__ = ["COMANDOS", "GRUPOS", "comando", "ejecutar_comando", "entradas", "panel_ayuda"]
