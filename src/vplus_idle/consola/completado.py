"""Autocompletado: comandos /, palabras clave de V+ y nombres que el usuario creó."""

from prompt_toolkit.completion import Completer, Completion

from ..backends import Simulador
from ..lenguaje import TODAS
from .comandos import AYUDA_COMANDOS


class CompletadorVPlus(Completer):
    def __init__(self, idle):
        self.idle = idle

    def get_completions(self, documento, evento):
        palabra = documento.get_word_before_cursor(WORD=True)
        if not palabra:
            return
        # Un comando / solo al principio de la línea
        if palabra.startswith("/") and documento.text_before_cursor.lstrip() == palabra:
            for cmd, desc in AYUDA_COMANDOS.items():
                if " " not in cmd and cmd.startswith(palabra.lower()):
                    yield Completion(cmd, -len(palabra), display_meta=desc.split("  ")[0])
            return
        candidatos = list(TODAS)
        b = self.idle.backend
        if isinstance(b, Simulador):
            candidatos += list(b.ubicaciones) + list(b.programas) + list(b.variables)
        p = palabra.upper()
        for c in sorted(set(candidatos)):
            if c.startswith(p) and c != p:
                yield Completion(c, -len(palabra))
