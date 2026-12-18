"""El prompt de la pantalla: el recuadro con esquinas redondeadas y el texto gris
que se ve mientras está vacío.

    ╭──────────────────────────────────╮
    │ V+ ❯ Escribe V+, o / para ver…   │
    ╰──────────────────────────────────╯
"""

from prompt_toolkit.layout import HSplit, VSplit, Window
from prompt_toolkit.layout.processors import Processor, Transformation

PISTA_PROMPT = "Escribe V+, o / para ver los comandos"


class Pista(Processor):
    """Texto gris dentro del prompt vacío, como el placeholder de la maqueta.
    mostrar(): si corresponde (no mientras el prompt hace una pregunta)."""

    def __init__(self, mostrar):
        self.mostrar = mostrar

    def apply_transformation(self, ti):
        if ti.lineno == 0 and not ti.document.text and self.mostrar():
            return Transformation(ti.fragments + [("class:pista-prompt", PISTA_PROMPT)])
        return Transformation(ti.fragments)


def recuadro(prompt, activo, ancho=None):
    """El prompt dentro de un recuadro con esquinas redondeadas. El borde se aclara
    mientras activo() (el menú de completado está abierto). ancho(): las columnas del
    recuadro, para darle a cada parte su ancho exacto (más rápido de dibujar)."""
    def medida(resta):
        return (lambda: max(1, ancho() - resta)) if ancho else None

    def borde():
        return "class:marco.activo" if activo() else "class:marco"

    def esquina(c):
        return Window(width=1, height=1, char=c, style=borde)

    return HSplit([
        VSplit([esquina("╭"), Window(height=1, char="─", style=borde, width=medida(2)), esquina("╮")]),
        VSplit([esquina("│"), Window(width=1), Window(prompt, height=1, dont_extend_height=True, width=medida(4)),
                Window(width=1), esquina("│")], style="class:entrada"),
        VSplit([esquina("╰"), Window(height=1, char="─", style=borde, width=medida(2)), esquina("╯")]),
    ])
