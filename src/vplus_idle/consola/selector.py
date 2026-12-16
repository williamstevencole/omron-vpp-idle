"""Selector de opciones con flechas: ↑/↓ para moverse y Enter para elegir.

Uso:
    valor = Selector("¿Conectar al robot real?", [
        Opcion("si", "Sí", "el robot se va a mover"),
        Opcion("no", "No"),
    ], inicial=1).correr()          # -> "si", "no" o None si se canceló (Esc / Ctrl+C)

También se puede elegir con el número de la opción (1, 2, ...), que elige de una vez.
No ocupa la pantalla completa: se dibuja debajo del prompt y se borra al terminar.
La pantalla completa de la consola (pantalla.py) usa dibujar() para mostrarlo dentro
de su propio layout, sin correr esta aplicación, y las mismas teclas (teclas_selector).
"""

from dataclasses import dataclass

from prompt_toolkit.application import Application
from prompt_toolkit.filters import to_filter
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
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
    def __init__(self, pregunta, opciones, inicial=0, input=None, output=None):
        if not opciones:
            raise ValueError("El selector necesita al menos una opción")
        self.pregunta = pregunta
        self.opciones = list(opciones)
        self.indice = max(0, min(inicial, len(self.opciones) - 1))
        self._entrada, self._salida = input, output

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

    def _teclas(self):
        kb = teclas_selector(lambda: self, lambda event, valor: event.app.exit(result=valor))

        @kb.add("c-c")
        @kb.add("c-d")
        def _cancelar(event):
            event.app.exit(result=None)

        return kb

    def correr(self):
        app = Application(
            layout=Layout(HSplit([
                Window(FormattedTextControl(self.dibujar, show_cursor=False), dont_extend_height=True),
            ])),
            key_bindings=self._teclas(),
            style=ESTILO_SELECTOR,
            full_screen=False,
            erase_when_done=True,
            input=self._entrada,
            output=self._salida,
        )
        return app.run()


def teclas_selector(actual, responder, filtro=True):
    """Las teclas de un selector, para su propia aplicación y para la pantalla:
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
