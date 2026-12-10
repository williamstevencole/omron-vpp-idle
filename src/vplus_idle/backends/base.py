"""El contrato de todos los backends: a quién se le mandan los comandos.

Un backend es cualquier objeto con:
    ejecutar(linea: str) -> Resultado
    estado_corto() -> str          (texto para la barra de estado; no debe ser lento)
y opcionalmente cerrar().

Los backends que guardan programas (simulador y ACE) cumplen además
ConProgramas; con eso funcionan /programa y el editor.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Resultado:
    texto: str = ""
    ok: bool = True
    tipo: str = "info"  # info | movimiento | error


class Backend(Protocol):
    def ejecutar(self, linea: str) -> Resultado: ...

    def estado_corto(self) -> str: ...


class ConProgramas(Protocol):
    def modulos(self) -> dict:
        """{módulo: [programas]} del usuario."""

    def leer_programa(self, nombre: str):
        """Las líneas de .PROGRAM a .END, o None si no existe."""

    def guardar_programa(self, lineas, modulo=None) -> list:
        """Guarda (o reemplaza) el programa. Devuelve las líneas con error de sintaxis."""
