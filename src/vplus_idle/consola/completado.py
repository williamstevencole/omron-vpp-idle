"""Autocompletado: comandos /, palabras clave de V+ y nombres que el usuario creó."""

from prompt_toolkit.completion import Completer, Completion

from ..backends import Simulador
from ..lenguaje import TODAS
from .comandos import entradas


def completar_comando(palabra):
    """Las opciones del menú de /: el comando, sus argumentos en gris y qué hace.

    `display` es "/ir nombre" (los argumentos con la clase completion-args) y
    `display_meta` la descripción corta (clase completion-desc); se inserta solo
    el comando.
    """
    p = palabra.lower()
    for e in entradas():
        if " " not in e.nombre and e.nombre.startswith(p):
            display = [("class:completion-cmd", e.nombre)]
            if e.args:
                display.append(("class:completion-args", " " + e.args))
            yield Completion(e.nombre, -len(palabra), display=display,
                             display_meta=[("class:completion-desc", e.descripcion)])


class CompletadorVPlus(Completer):
    def __init__(self, idle):
        self.idle = idle

    def get_completions(self, documento, evento):
        palabra = documento.get_word_before_cursor(WORD=True)
        if not palabra:
            return
        # Un comando / solo al principio de la línea
        if palabra.startswith("/") and documento.text_before_cursor.lstrip() == palabra:
            yield from completar_comando(palabra)
            return
        candidatos = list(TODAS)
        b = self.idle.backend
        if isinstance(b, Simulador):
            candidatos += list(b.ubicaciones) + list(b.programas) + list(b.variables)
        p = palabra.upper()
        for c in sorted(set(candidatos)):
            if c.startswith(p) and c != p:
                yield Completion(c, -len(palabra))
