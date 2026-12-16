"""Selector con flechas: se maneja con un teclado simulado (sin terminal)."""

import pytest
from prompt_toolkit.application import Application
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.output import DummyOutput

from vplus_idle.consola.selector import Opcion, Selector, teclas_selector

OPCIONES = [Opcion("a", "Uno"), Opcion("b", "Dos", "con descripción"), Opcion("c", "Tres")]
ABAJO, ARRIBA, ENTER, ESC = "\x1b[B", "\x1b[A", "\r", "\x1b"


def elegir(teclas, inicial=0):
    """Las teclas del selector (teclas_selector, como las usa la pantalla) en una
    aplicación mínima: devuelve lo elegido (None si se canceló)."""
    s = Selector("¿Cuál?", OPCIONES, inicial)
    kb = teclas_selector(lambda: s, lambda event, valor: event.app.exit(result=valor))
    with create_pipe_input() as entrada:
        entrada.send_text(teclas)
        app = Application(layout=Layout(Window(FormattedTextControl(s.dibujar))), key_bindings=kb,
                          input=entrada, output=DummyOutput())
        app.ttimeoutlen = 0.01   # Esc solo: no esperar a ver si sigue una secuencia
        return app.run()


@pytest.mark.parametrize("teclas, inicial, esperado", [
    (ENTER, 0, "a"),                       # Enter elige la opción inicial
    (ENTER, 1, "b"),
    (ABAJO + ENTER, 0, "b"),
    (ABAJO + ABAJO + ENTER, 0, "c"),
    (ABAJO * 3 + ENTER, 0, "a"),           # al pasar la última vuelve a la primera
    (ARRIBA + ENTER, 0, "c"),
    ("3", 0, "c"),                         # el número elige de una vez
    (ESC, 0, None),                        # Esc cancela
])
def test_selector(teclas, inicial, esperado):
    assert elegir(teclas, inicial) == esperado


def test_selector_dibuja_la_opcion_actual():
    s = Selector("¿Cuál?", OPCIONES, 1)
    texto = "".join(t for _, t in s.dibujar())
    assert "¿Cuál?" in texto and " ❯ 2. Dos" in texto and "con descripción" in texto
    assert "Enter elegir" in texto


def test_selector_sin_opciones():
    with pytest.raises(ValueError):
        Selector("¿Cuál?", [])
