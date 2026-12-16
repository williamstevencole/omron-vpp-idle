"""El contrato de una vista del área izquierda de la pantalla (el jog, el editor).

La pantalla (consola/pantalla.py, Pantalla.en_area) dibuja una Vista debajo de la
franja de Cubo, en lugar de la salida y el prompt; la franja y el panel del robot
siguen a la vista. Sin pantalla (pruebas, tubería) la vista corre sola: correr().

Está aquí, y no en consola/, porque el editor (editor/) también la cumple y no debe
importar la consola.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Protocol, runtime_checkable

if TYPE_CHECKING:
    from prompt_toolkit.key_binding import KeyBindingsBase
    from prompt_toolkit.layout import Container
    from prompt_toolkit.styles import BaseStyle


@dataclass(frozen=True)
class EstadoBanda:
    """Lo que dice la franja de Cubo (consola/banda.py)."""

    animo: str               # una clave de paleta.TONOS (o un ánimo de Cubo, como "feliz")
    titular: str
    linea2: str = ""         # qué se está haciendo
    linea3: str = ""         # una pista
    progreso: float | None = None   # 0..1: barra ━━━ debajo (un movimiento con datos)
    detalle: str = ""        # al lado de la barra, p. ej. "Z 191.2 → 150.0"
    viejo: bool = False      # sin datos al día del controlador: linea2 atenuada, linea3 en ámbar


@runtime_checkable
class Vista(Protocol):
    """Lo que una vista le da a Pantalla.en_area.

    al_terminar lo asigna la pantalla (o correr(), sin pantalla): la vista llama
    self.al_terminar(resultado) para cerrarse, y en_area devuelve ese resultado.
    """

    al_terminar: Callable[[Any], None] | None

    def contenedor(self) -> Container:
        """El Container de prompt_toolkit que ocupa el área."""

    def teclas(self) -> KeyBindingsBase | None:
        """Sus teclas: mientras la vista está abierta tienen prioridad."""

    def foco(self) -> Any:
        """Lo que se enfoca al abrir (None: el contenedor)."""

    def estilo(self) -> BaseStyle | None:
        """Un Style que se suma al de la pantalla, o None."""

    def banda(self) -> EstadoBanda | None:
        """Lo que dice la franja mientras la vista está abierta (None: lo de siempre)."""

    def al_abrir(self) -> None:
        """Al mostrarse (en el bucle de la pantalla: no debe tardar)."""

    def al_cerrar(self) -> None:
        """Después de quitarse, en el hilo de trabajo (puede tardar: parar hilos, al robot)."""

    def correr(self) -> Any:
        """Sin pantalla: corre como su propia aplicación y devuelve el resultado."""
