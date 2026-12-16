"""Editor de programas al estilo de nano: sin modos.

Uso con la pantalla de la consola (se abre en el área de la izquierda, bajo la franja):
    resultado = idle.en_area(Editor("pick", lineas, guardar=funcion, destino="ACE · módulo pick"))

Uso solo (su propia aplicación a pantalla completa; así lo abre en_area sin pantalla):
    resultado = Editor("pick", lineas, guardar=funcion).correr()

Como vista del área, el Editor da contenedor(), teclas(), foco(), estilo() y banda()
(lo que dice la franja de arriba), y al salir llama a al_terminar(resultado).

guardar(lineas) -> las líneas con error (vacío si todo bien). Cada una puede ser un
número de línea (desde 1) o un par (número, motivo) si se sabe por qué falló.
Si guardar lanza una excepción, su mensaje se muestra y el texto no se pierde.
Con Ctrl+S, guardar corre en otro hilo (puede ir por la red) y la barra dice "Guardando…".
El editor no sabe nada de ACE: quien lo abre decide qué significa guardar.
El aspecto (colores, margen, recuadros, barras) está en vista.py.
"""

import threading
from dataclasses import dataclass

from prompt_toolkit.application import Application
from prompt_toolkit.completion import Completer, WordCompleter
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.widgets import TextArea

from ..lenguaje import TODAS, VPlusLexer
from . import vista
from .vista import ESTILO_EDITOR

SANGRIA = "    "


@dataclass
class ResultadoEditor:
    guardado: bool        # se guardó al menos una vez
    lineas: list          # el texto al salir


class CompletarPalabra(Completer):
    """Sugiere instrucciones de V+ solo cuando ya se empezó a escribir una palabra.

    WordCompleter, con la palabra vacía, ofrece todas: al apretar Enter la línea
    nueva copia la sangría, el texto cambia y el menú se abría solo con la lista
    entera aunque no se hubiera escrito nada."""

    def __init__(self, palabras):
        self._palabras = WordCompleter(palabras, ignore_case=True, match_middle=False)

    def get_completions(self, documento, evento):
        if not documento.get_word_before_cursor().strip():
            return
        yield from self._palabras.get_completions(documento, evento)


def _separar_errores(errores):
    """[8, (12, "falta la coma")] -> ([8, 12], {12: "falta la coma"})."""
    numeros, motivos = [], {}
    for e in errores or []:
        if isinstance(e, (tuple, list)):
            n, motivo = int(e[0]), (str(e[1]).strip() if len(e) > 1 and e[1] else "")
            if motivo:
                motivos[n] = motivo
        else:
            n = int(e)
        if n not in numeros:
            numeros.append(n)
    return sorted(numeros), motivos


class Editor:
    def __init__(self, titulo, lineas, guardar, destino="", input=None, output=None):
        self.titulo, self.destino = titulo, destino
        self.guardar_fn = guardar
        self.errores, self.motivos = [], {}
        self.guardado_alguna_vez = False
        self.mensaje, self.estilo_mensaje = "", "barra"
        self._confirmar_salida = False
        self.guardando = False      # hay un guardado en curso (en otro hilo)
        self._pendientes = []       # Ctrl+Q / Ctrl+E que llegaron mientras se guardaba
        self._banda = None          # None: "Editando"; si no, lo último que pasó
        self.al_terminar = None     # lo asigna quien abre el editor (en_area o correr)
        self._input, self._output = input, output

        self.texto = TextArea(
            text="\n".join(lineas),
            lexer=PygmentsLexer(VPlusLexer),
            completer=CompletarPalabra(TODAS),
            complete_while_typing=True,
            focus_on_click=True,
            style="class:ed-codigo",
            input_processors=[vista.MarcarErrores(self)],
        )
        self.texto.window.left_margins = [vista.MargenConErrores(self)]
        self.texto.window.right_margins = [ScrollbarMargin(display_arrows=False)]
        self._guardado = self.texto.text
        self.texto.buffer.on_text_changed += lambda _: self._al_cambiar()
        self._contenedor = vista.disposicion(self)

    # -- como vista del área de la pantalla ------------------------------------
    def contenedor(self):
        return self._contenedor

    def teclas(self):
        return self._teclas()

    def foco(self):
        return self.texto

    def estilo(self):
        return ESTILO_EDITOR

    def banda(self):
        """Lo que dice la franja de arriba mientras el editor está abierto."""
        if self._banda is not None:
            return dict(self._banda)
        return self._decir("normal", f"Editando {self.titulo}", self.destino, "Ctrl+S guarda, Ctrl+Q sale.")

    # -- estado --------------------------------------------------------------
    @property
    def modificado(self):
        return self.texto.text != self._guardado

    def _al_cambiar(self):
        self._confirmar_salida = False
        self._banda = None
        if self.errores:  # el texto cambió: las marcas pueden no corresponder
            self.errores, self.motivos = [], {}

    def _avisar(self, mensaje, estilo="barra"):
        self.mensaje, self.estilo_mensaje = mensaje, estilo

    @staticmethod
    def _decir(animo, titular, linea2="", linea3=""):
        return {"animo": animo, "titular": titular, "linea2": linea2, "linea3": linea3}

    def _codigo(self, n):
        lineas = self.texto.text.split("\n")
        return lineas[n - 1].strip() if 0 < n <= len(lineas) else ""

    def _detalle(self, n):
        """Por qué falló la línea n: el motivo si el controlador lo dio, si no el código de la línea."""
        if n in self.motivos:
            return self.motivos[n]
        codigo = self._codigo(n)
        return f"«{codigo}»" if codigo else ""

    def _linea_en_banda(self, n):
        codigo = self._codigo(n)
        return f"Línea {n}: {codigo}" if codigo else f"Línea {n}"

    # -- acciones ------------------------------------------------------------
    def _intentar_guardar(self, texto):
        """Llama a guardar_fn (puede tardar: va por la red). Devuelve ("ok", errores) o
        ("excepcion", e). No toca el estado del editor: se puede correr en otro hilo."""
        try:
            return "ok", self.guardar_fn(texto.split("\n"))
        except Exception as e:  # noqa: BLE001 - se muestra en la barra
            return "excepcion", e

    def _aplicar_guardado(self, texto, desenlace):
        """Muestra cómo fue el guardado de 'texto' (lo que había al apretar Ctrl+S)."""
        tipo, valor = desenlace
        if tipo == "excepcion":
            n = getattr(valor, "lineno", None)  # SyntaxError dice en qué línea
            donde = f" (línea {n})" if isinstance(n, int) else ""
            motivo = getattr(valor, "msg", None) or str(valor)
            self._avisar(f"No se guardó{donde}: {motivo}", "barra.error")
            self._banda = self._decir("error", "No se guardó", f"{motivo}{donde}",
                                      "El texto sigue aquí: corrígelo y vuelve a guardar.")
            return False
        self._guardado = texto
        self.guardado_alguna_vez = True
        errores, motivos = _separar_errores(valor)
        # Si se escribió mientras se guardaba, las marcas podrían no corresponder
        self.errores, self.motivos = (errores, motivos) if self.texto.text == texto else ([], {})
        if len(errores) == 1:
            n = errores[0]
            detalle = self._detalle(n)
            self._avisar(f"Error de sintaxis en la línea {n}{': ' + detalle if detalle else ''}", "barra.aviso")
            self._banda = self._decir("error", "Guardado con un error", self._linea_en_banda(n),
                                      "Ctrl+E lleva a la línea.")
        elif errores:
            self._avisar(f"Errores de sintaxis en las líneas {', '.join(map(str, errores))}"
                         " (Ctrl+E va a cada una)", "barra.aviso")
            self._banda = self._decir("error", f"Guardado con {len(errores)} errores",
                                      f"Líneas {', '.join(map(str, errores))}", "Ctrl+E va a cada una.")
        else:
            self._avisar(f"Guardado en {self.destino}" if self.destino else "Guardado", "barra.ok")
            self._banda = self._decir("listo", f"{self.titulo} guardado", self.destino,
                                      "Ctrl+Q vuelve a la consola.")
        return True

    def guardar(self):
        """Guarda ya, en este hilo (sin aplicación que mantener viva)."""
        texto = self.texto.text
        return self._aplicar_guardado(texto, self._intentar_guardar(texto))

    def guardar_en_segundo_plano(self, app=None):
        """Ctrl+S: guarda en otro hilo para que la pantalla no se congele mientras el
        programa viaja al controlador. La barra dice "Guardando…" y, al terminar, cómo fue.
        Sin aplicación corriendo, guarda en el momento."""
        if self.guardando:
            self._avisar("Ya se está guardando…", "barra.aviso")
            return
        loop = getattr(app, "loop", None) if app is not None else None
        if loop is None or not getattr(app, "is_running", False):
            self.guardar()
            return
        texto = self.texto.text
        self.guardando = True
        self._avisar("Guardando…", "barra")
        self._banda = self._decir("pensando", f"Guardando {self.titulo}…", self.destino,
                                  "Espera a que termine.")
        app.invalidate()

        def terminar(desenlace):
            self.guardando = False
            self._aplicar_guardado(texto, desenlace)
            app.invalidate()
            # Lo que se pidió mientras se guardaba (Ctrl+Q, Ctrl+E), en orden
            pendientes, self._pendientes = self._pendientes, []
            for accion in pendientes:
                if accion() is True:   # el editor se cerró
                    break

        def trabajar():
            desenlace = self._intentar_guardar(texto)
            try:
                loop.call_soon_threadsafe(terminar, desenlace)
            except RuntimeError:   # el bucle ya se cerró: nadie a quien avisar
                self.guardando = False

        threading.Thread(target=trabajar, daemon=True).start()

    def ir_al_error(self):
        if self.guardando:   # los errores llegan con el guardado
            self._pendientes.append(self.ir_al_error)
            return
        if not self.errores:
            self._avisar("No hay líneas con error", "barra")
            return
        actual = self.texto.document.cursor_position_row + 1
        siguiente = next((n for n in self.errores if n > actual), self.errores[0])
        self.texto.buffer.cursor_position = self.texto.document.translate_row_col_to_index(siguiente - 1, 0)
        detalle = self._detalle(siguiente)
        cual = f" ({self.errores.index(siguiente) + 1} de {len(self.errores)})" if len(self.errores) > 1 else ""
        self._avisar(f"Línea {siguiente}{cual}{': ' + detalle if detalle else ''}", "barra.aviso")
        if self._banda is not None:
            self._banda = dict(self._banda, linea2=self._linea_en_banda(siguiente))

    def salir(self):
        """Ctrl+Q (y Ctrl+C). Devuelve True si el editor se cerró."""
        if self.guardando:   # se sale (o se pregunta) cuando termine de guardar
            self._pendientes.append(self.salir)
            self._avisar("Guardando…: se sale al terminar", "barra")
            return False
        if self.modificado and not self._confirmar_salida:
            self._confirmar_salida = True
            self._avisar("Hay cambios sin guardar: Ctrl+Q otra vez para salir sin guardar, Ctrl+S para guardar",
                         "barra.aviso")
            self._banda = self._decir("pensando", "¿Salir sin guardar?", f"{self.titulo} tiene cambios sin guardar.",
                                      "Ctrl+Q otra vez sale; Ctrl+S guarda.")
            return False
        resultado = ResultadoEditor(self.guardado_alguna_vez, self.texto.text.split("\n"))
        if self.al_terminar is not None:
            self.al_terminar(resultado)
        return True

    # -- teclas --------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()
        buf = lambda: self.texto.buffer  # noqa: E731

        kb.add("c-s")(lambda e: self.guardar_en_segundo_plano(e.app if e is not None else None))
        kb.add("c-q")(lambda e: self.salir())
        kb.add("c-c")(lambda e: self.salir())   # como Ctrl+Q: pide confirmar si hay cambios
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

    # -- solo, con su propia aplicación ------------------------------------------
    def correr(self) -> ResultadoEditor:
        """Abre el editor a pantalla completa (sin la pantalla de la consola)."""
        app = Application(
            layout=Layout(self.contenedor(), focused_element=self.foco()),
            key_bindings=self.teclas(),
            style=self.estilo(),
            full_screen=True,
            mouse_support=True,
            input=self._input,
            output=self._output,
        )
        anterior = self.al_terminar
        self.al_terminar = lambda resultado: app.exit(result=resultado)
        try:
            return app.run()
        finally:
            self.al_terminar = anterior
