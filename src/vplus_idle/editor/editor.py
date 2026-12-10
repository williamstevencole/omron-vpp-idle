"""Editor de programas a pantalla completa, al estilo de nano: sin modos.

Uso:
    resultado = Editor("pick", lineas, guardar=funcion, destino="ACE · módulo pick").correr()

guardar(lineas) -> lista de números de línea con error (vacía si todo bien).
Si guardar lanza una excepción, su mensaje se muestra y el texto no se pierde.
El editor no sabe nada de ACE: quien lo abre decide qué significa guardar.
"""

from dataclasses import dataclass

from prompt_toolkit.application import Application
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.formatted_text import HTML, to_formatted_text
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Float, FloatContainer, HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import Processor, Transformation
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.styles import Style, merge_styles
from prompt_toolkit.widgets import Frame, TextArea

from ..consola.estilos import ESTILO_PROMPT
from ..lenguaje import TODAS, VPlusLexer

ATAJOS = [
    ("Ctrl+S", "guardar"),
    ("Ctrl+Q", "salir"),
    ("Ctrl+Z", "deshacer"),
    ("Ctrl+Y", "rehacer"),
    ("Ctrl+E", "ir al error"),
    ("Tab", "completar / sangría"),
]

ESTILO_EDITOR = Style.from_dict({
    "frame.border": "#5f87af",
    "frame.label": "bold #5fd7ff",
    "linea-error": "bg:#5f0000",
    "barra": "bg:#1f2430 #c8c8c8",
    "barra.ok": "bg:#1f2430 #87ff87 bold",
    "barra.error": "bg:#1f2430 #ff5f5f bold",
    "barra.aviso": "bg:#1f2430 #ffd75f bold",
    "atajos": "bg:#2a3040 #8a93a6",
    "atajos.tecla": "bg:#2a3040 #ffffff bold",
})

SANGRIA = "    "


@dataclass
class ResultadoEditor:
    guardado: bool        # se guardó al menos una vez
    lineas: list          # el texto al salir


class _MarcarErrores(Processor):
    """Pinta de rojo las líneas que el controlador marcó con error."""

    def __init__(self, editor):
        self.editor = editor

    def apply_transformation(self, ti):
        if ti.lineno + 1 in self.editor.errores:
            return Transformation([("class:linea-error " + estilo, texto) for estilo, texto, *_ in ti.fragments])
        return Transformation(ti.fragments)


class Editor:
    def __init__(self, titulo, lineas, guardar, destino="", cubo=None, input=None, output=None):
        self.titulo, self.destino, self.cubo = titulo, destino, cubo
        self.guardar_fn = guardar
        self.errores = []
        self.guardado_alguna_vez = False
        self.mensaje, self.estilo_mensaje = "Ctrl+S guarda · Ctrl+Q sale", "barra"
        self._confirmar_salida = False

        self.texto = TextArea(
            text="\n".join(lineas),
            lexer=PygmentsLexer(VPlusLexer),
            completer=WordCompleter(TODAS, ignore_case=True, match_middle=False),
            complete_while_typing=True,
            line_numbers=True,
            scrollbar=True,
            focus_on_click=True,
            input_processors=[_MarcarErrores(self)],
        )
        self._guardado = self.texto.text
        self.texto.buffer.on_text_changed += lambda _: self._al_cambiar()

        cuerpo = FloatContainer(
            content=Frame(self.texto, title=lambda: f" {self.titulo} "),
            floats=[Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=8))],
        )
        self.app = Application(
            layout=Layout(HSplit([
                cuerpo,
                Window(FormattedTextControl(self._barra), height=1, style="class:barra"),
                Window(FormattedTextControl(self._atajos), height=1, style="class:atajos"),
            ]), focused_element=self.texto),
            key_bindings=self._teclas(),
            style=merge_styles([ESTILO_PROMPT, ESTILO_EDITOR]),
            full_screen=True,
            mouse_support=True,
            input=input,
            output=output,
        )

    # -- estado --------------------------------------------------------------
    @property
    def modificado(self):
        return self.texto.text != self._guardado

    def _al_cambiar(self):
        self._confirmar_salida = False
        if self.errores:  # el texto cambió: las marcas pueden no corresponder
            self.errores = []

    def _avisar(self, mensaje, estilo="barra"):
        self.mensaje, self.estilo_mensaje = mensaje, estilo

    # -- barras --------------------------------------------------------------
    def _barra(self):
        doc = self.texto.document
        partes = []
        if self.cubo is not None:
            partes += to_formatted_text(HTML(" " + self.cubo.mini()))
        estado = "● sin guardar" if self.modificado else "✓ guardado" if self.guardado_alguna_vez else "sin cambios"
        partes.append(("class:barra", f"  {self.destino}  ·  línea {doc.cursor_position_row + 1}, "
                                      f"col {doc.cursor_position_col + 1}  ·  {estado}  ·  "))
        partes.append((f"class:{self.estilo_mensaje}", self.mensaje))
        return partes

    def _atajos(self):
        partes = []
        for tecla, accion in ATAJOS:
            partes += [("class:atajos.tecla", f" {tecla}"), ("class:atajos", f" {accion} ")]
        return partes

    # -- acciones ------------------------------------------------------------
    def guardar(self):
        lineas = self.texto.text.split("\n")
        try:
            errores = list(self.guardar_fn(lineas) or [])
        except Exception as e:  # noqa: BLE001 - se muestra en la barra
            self._poner_cubo("error")
            self._avisar(f"No se guardó: {e}", "barra.error")
            return False
        self._guardado = self.texto.text
        self.guardado_alguna_vez = True
        self.errores = errores
        if errores:
            self._poner_cubo("error")
            self._avisar(f"Guardado con errores de sintaxis en la línea {', '.join(map(str, errores))} "
                         "(Ctrl+E para ir)", "barra.aviso")
        else:
            self._poner_cubo("listo")
            self._avisar(f"Guardado en {self.destino}" if self.destino else "Guardado", "barra.ok")
        return True

    def ir_al_error(self):
        if not self.errores:
            self._avisar("No hay líneas con error", "barra")
            return
        actual = self.texto.document.cursor_position_row + 1
        siguiente = next((n for n in self.errores if n > actual), self.errores[0])
        self.texto.buffer.cursor_position = self.texto.document.translate_row_col_to_index(siguiente - 1, 0)

    def salir(self):
        if self.modificado and not self._confirmar_salida:
            self._confirmar_salida = True
            self._avisar("Hay cambios sin guardar: Ctrl+Q otra vez para salir sin guardar, Ctrl+S para guardar",
                         "barra.aviso")
            return
        self.app.exit(result=ResultadoEditor(self.guardado_alguna_vez, self.texto.text.split("\n")))

    def _poner_cubo(self, animo):
        if self.cubo is not None:
            self.cubo.poner(animo)

    # -- teclas --------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()
        buf = lambda: self.texto.buffer  # noqa: E731

        kb.add("c-s")(lambda e: self.guardar())
        kb.add("c-q")(lambda e: self.salir())
        kb.add("c-z")(lambda e: buf().undo())
        kb.add("c-y")(lambda e: buf().redo())
        kb.add("c-e")(lambda e: self.ir_al_error())

        @kb.add("tab")
        def _(e):
            if buf().complete_state:
                buf().complete_next()
            else:
                buf().insert_text(SANGRIA)

        @kb.add("s-tab")
        def _(e):
            doc = buf().document
            inicio = doc.translate_row_col_to_index(doc.cursor_position_row, 0)
            linea = doc.current_line
            quitar = len(linea) - len(linea.lstrip(" "))
            quitar = min(quitar, len(SANGRIA))
            if quitar:
                buf().text = buf().text[:inicio] + buf().text[inicio + quitar:]
                buf().cursor_position = max(inicio, doc.cursor_position - quitar)

        @kb.add("enter")
        def _(e):
            estado = buf().complete_state
            if estado and estado.current_completion:
                buf().apply_completion(estado.current_completion)
            else:
                buf().newline(copy_margin=True)  # mantiene la sangría de la línea anterior

        return kb

    def correr(self) -> ResultadoEditor:
        return self.app.run()
