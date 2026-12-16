"""El contrato de todos los backends: a quién se le mandan los comandos.

Un backend es cualquier objeto con:
    ejecutar(linea: str) -> Resultado
    estado_corto() -> str          (texto para la barra de estado; no debe ser lento)
y opcionalmente cerrar(), ficha() -> FichaRobot (para /robot) y la propiedad
estado_enlace -> EstadoEnlace (si los datos en caché están al día).

Los backends que guardan programas (simulador y ACE) cumplen además
ConProgramas; con eso funcionan /programa y el editor. Con ConPosiciones
funcionan /puntos, /aqui, /punto, /ir y /jog.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Resultado:
    texto: str = ""
    ok: bool = True
    tipo: str = "info"  # info | movimiento | error


@dataclass
class FichaRobot:
    """Qué robot es y dónde están sus articulaciones (lo que muestra /robot)."""
    conexion: str                  # Simulador | Emulador de ACE | ROBOT REAL
    direccion: str = ""            # 127.0.0.1:1020
    modelo: str = "?"              # i4 350L 180mm Robot.
    tipo: str = ""                 # SCARA | 6 ejes
    codigo: str = ""               # código de producto del robot
    controlador: str = "?"
    version: str = ""              # software eV+
    estado: str = "?"
    velocidad: float = None
    potencia: str = ""             # solo el simulador la sabe sin consultar
    pose: tuple = ()
    juntas: tuple = ()
    articulaciones: list = field(default_factory=list)  # omron_ace.identidad.Articulacion (con límites)
    origen_limites: str = ""       # de dónde salen los límites: "leídos del controlador (INRANGE)"...
    nota: str = ""


@dataclass(frozen=True)
class EstadoEnlace:
    """Salud del enlace con el controlador (backend.estado_enlace), para no mostrar
    datos viejos como si fueran en vivo."""
    error: str = ""         # la última lectura de posición falló con esto ("" = salió bien)
    hace: float = 0.0       # s desde la última lectura buena; None = nunca hubo una

    VENCIDO = 2.0           # s sin una lectura buena para dar los datos por viejos

    @property
    def vencido(self) -> bool:
        return bool(self.error) or self.hace is None or self.hace > self.VENCIDO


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


class ConPosiciones(Protocol):
    def posiciones(self) -> list:
        """Las posiciones guardadas, como omron_ace.posiciones.Posicion."""

    def alcance_de(self, nombre):
        """Motivos por los que no se alcanza ([] = alcanzable), o None si no se sabe."""

    def guardar_posicion(self, nombre) -> None:
        """nombre = la posición actual (HERE)."""

    def definir_posicion(self, nombre, valores) -> None:
        """nombre = TRANS(valores), sin mover el robot."""

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0) -> tuple:
        """Jog: mueve en línea recta desde la posición actual y devuelve la nueva."""

    def mover_articulacion(self, junta, cambio) -> tuple:
        """Jog: mueve una sola articulación (grados o mm) y devuelve las articulaciones.
        Quien lo implementa deja en 'juntas' los valores actuales."""


class ConJogContinuo(Protocol):
    def jog_mover(self, eje, signo, velocidad) -> tuple:
        """Mueve (o sigue moviendo) 'eje' ("j1".."j6" o dx, dy, dz, droll) en la dirección 'signo' a
        'velocidad' % de la velocidad de jog. Hay que llamarlo seguido mientras la tecla
        está apretada. Devuelve la posición."""

    def jog_detener(self) -> None:
        """Detiene el movimiento (se soltó la tecla)."""

    def jog_terminar(self) -> None:
        """Se cerró /jog: deja el robot listo para los demás comandos."""
