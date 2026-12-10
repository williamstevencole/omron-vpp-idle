"""El contrato de todos los backends: a quién se le mandan los comandos.

Un backend es cualquier objeto con:
    ejecutar(linea: str) -> Resultado
    estado_corto() -> str          (texto para la barra de estado; no debe ser lento)
y opcionalmente cerrar().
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
