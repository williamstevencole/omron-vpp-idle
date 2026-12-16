"""Selector de opciones con flechas: ↑/↓ para moverse y Enter para elegir.

También se puede elegir con el número de la opción (1, 2, ...), que elige de una vez.
La pantalla de la consola (pantalla.py, elegir()) lo muestra en lugar del prompt: lo
dibuja con dibujar() y le da las teclas de teclas_selector.
"""

from dataclasses import dataclass

from prompt_toolkit.filters import to_filter
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style

from ..paleta import ACENTO, TENUE

ESTILO_SELECTOR = Style.from_dict({
    "pregunta": "bold",
    "cursor": f"{ACENTO} bold",
    "elegida": f"{ACENTO} bold",
    "numero": TENUE,
    "opcion": "",
    "descripcion": TENUE,
    "ayuda": f"{TENUE} italic",
})


@dataclass
class Opcion:
    valor: str
    etiqueta: str
    descripcion: str = ""


class Selector:
    def __init__(self, pregunta, opciones, inicial=0):
        if not opciones:
            raise ValueError("El selector necesita al menos una opción")
        self.pregunta = pregunta
        self.opciones = list(opciones)
        self.indice = max(0, min(inicial, len(self.opciones) - 1))

    def subir(self):
        self.indice = (self.indice - 1) % len(self.opciones)

    def bajar(self):
        self.indice = (self.indice + 1) % len(self.opciones)

    def elegida(self):
        return self.opciones[self.indice].valor

    def dibujar(self):
        partes = [("class:pregunta", f"{self.pregunta}\n")]
        ancho = max(len(o.etiqueta) for o in self.opciones)
        for i, o in enumerate(self.opciones):
            actual = i == self.indice
            partes.append(("class:cursor", " ❯ " if actual else "   "))
            partes.append(("class:numero", f"{i + 1}. "))
            partes.append(("class:elegida" if actual else "class:opcion", o.etiqueta.ljust(ancho)))
            if o.descripcion:
                partes.append(("class:descripcion", f"   {o.descripcion}"))
            partes.append(("", "\n"))
        partes.append(("class:ayuda", " ↑↓ mover · Enter elegir · Esc cancelar"))
        return partes


def teclas_selector(actual, responder, filtro=True):
    """Las teclas de un selector (la pantalla las suma a las suyas):
    ↑ k Shift+Tab suben, ↓ j Tab bajan, Enter elige, Esc cancela y un número (1-9)
    elige esa opción de una vez.

    actual():                  el Selector que se ve.
    responder(event, valor):   lo elegido (None si se canceló).
    filtro:                    cuándo están activas (la pantalla: con un selector abierto).
    """
    kb = KeyBindings()
    filtro = to_filter(filtro)

    @kb.add("up", filter=filtro)
    @kb.add("k", filter=filtro)
    @kb.add("s-tab", filter=filtro)
    def _arriba(event):
        actual().subir()

    @kb.add("down", filter=filtro)
    @kb.add("j", filter=filtro)
    @kb.add("tab", filter=filtro)
    def _abajo(event):
        actual().bajar()

    @kb.add("enter", filter=filtro)
    def _elegir(event):
        responder(event, actual().elegida())

    @kb.add("escape", filter=filtro, eager=True)
    def _cancelar(event):
        responder(event, None)

    for n in range(1, 10):
        @kb.add(str(n), filter=filtro)
        def _numero(event, i=n - 1):
            s = actual()
            if i < len(s.opciones):
                s.indice = i
                responder(event, s.elegida())

    return kb
