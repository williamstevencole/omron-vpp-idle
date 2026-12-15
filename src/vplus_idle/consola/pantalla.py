"""Pantalla completa de la consola: salida a la izquierda, panel del robot a la derecha.

    ┌──────────────────────────────────────┬──────────────────────┐
    │ franja: Cubo, qué pasa, luces        │ panel del robot      │
    │──────────────────────────────────────│ (lateral.py)         │
    │ salida (lo que imprime la consola)   │                      │
    │ ...                                  │                      │
    │ ╭──────────────────────────────────╮ │                      │
    │ │ V+ ❯ _                           │ │                      │
    │ ╰──────────────────────────────────╯ │                      │
    │ Tab completa   ↑ historial   ...     │                      │
    └──────────────────────────────────────┴──────────────────────┘

La izquierda ocupa ~70 % del ancho y el panel ~30 % (nunca menos de 34 columnas).
Con menos de 90 columnas se esconde el panel; en una terminal baja la franja se
achica (banda.py).

Todo lo que la consola imprime con rich va a un búfer de líneas (ConsolaPantalla)
y se dibuja en la parte izquierda. Cada línea que se escribe se procesa en un hilo
aparte, así la pantalla y el panel siguen vivos mientras el robot se mueve.

Lo que el hilo necesita del usuario se resuelve aquí sin salir de la pantalla:
- elegir(): el selector (Sí / No, a qué conectarse) aparece en lugar del prompt.
- preguntar(): el prompt cambia (la IP, las líneas de un .PROGRAM).
- en_primer_plano(): el editor y el jog tienen su propia aplicación: la pantalla se
  cierra, corren, y la pantalla vuelve con todo lo que había.
"""

import io
import shutil
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.filters import Condition, has_completions
from prompt_toolkit.formatted_text import ANSI, to_formatted_text
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import (ConditionalContainer, Float, FloatContainer, HSplit, Layout, VSplit,
                                   Window)
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl, UIContent, UIControl
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import AppendAutoSuggestion, BeforeInput, Processor, Transformation
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.styles import Style, merge_styles
from rich.console import Console, ConsoleDimensions

from ..lenguaje import VPlusLexer
from . import banda
from .estilos import ESTILO_PANTALLA, ESTILO_PROMPT
from .lateral import panel_lateral
from .selector import ESTILO_SELECTOR, Selector

MAX_LINEAS = 5000          # historial de la salida
ANCHO_MINIMO_LATERAL = 90  # con menos columnas se esconde el panel
LATERAL_MINIMO = 34        # columnas del panel, como mínimo
LATERAL_PARTE = 0.30       # parte del ancho para el panel
MARGEN_IZQ, MARGEN_DER = 2, 1   # aire a los lados de la salida y del prompt
MENU_ALTO = 8              # filas del menú de completado
ATAJOS = "Tab completa   ↑ historial   PgUp PgDn desplaza   Ctrl+C detiene   Ctrl+D sale"
PISTA_PROMPT = "Escribe V+, o / para ver los comandos"
_PRIMER_PLANO = object()   # resultado de app.run(): hay que correr algo afuera


def ancho_lateral(columnas):
    """Columnas del panel del robot: 30 % del ancho, al menos 34; 0 si no cabe."""
    if columnas < ANCHO_MINIMO_LATERAL:
        return 0
    return max(LATERAL_MINIMO, int(columnas * LATERAL_PARTE))


class _Pista(Processor):
    """Texto gris dentro del prompt vacío, como el placeholder de la maqueta."""

    def __init__(self, pantalla):
        self.pantalla = pantalla

    def apply_transformation(self, ti):
        if ti.lineno == 0 and not ti.document.text and self.pantalla._pregunta is None:
            return Transformation(ti.fragments + [("class:pista-prompt", PISTA_PROMPT)])
        return Transformation(ti.fragments)


class _Escritor(io.TextIOBase):
    """Archivo de salida de rich: lo que se escribe va al búfer de la pantalla."""

    def __init__(self, pantalla):
        self.pantalla = pantalla

    def write(self, texto):
        self.pantalla.agregar(texto)
        return len(texto)

    def isatty(self):
        return True


class ConsolaPantalla(Console):
    """Console de rich que escribe en la pantalla, con el ancho de la parte izquierda."""

    def __init__(self, pantalla):
        self.pantalla = pantalla
        super().__init__(file=_Escritor(pantalla), force_terminal=True, color_system="truecolor",
                         highlight=False, legacy_windows=False)

    @property
    def size(self):
        return ConsoleDimensions(self.pantalla.ancho_salida(), 50)

    @size.setter
    def size(self, valor):
        pass

    def clear(self, home=True):
        self.pantalla.limpiar()


class _ControlSalida(UIControl):
    """Las últimas líneas de la salida que caben, o más arriba si se hizo scroll."""

    def __init__(self, pantalla):
        self.pantalla = pantalla

    def create_content(self, width, height):
        lineas = self.pantalla.lineas_visibles(height)
        return UIContent(get_line=lambda i: lineas[i], line_count=len(lineas))

    def mouse_handler(self, evento):
        if evento.event_type == MouseEventType.SCROLL_UP:
            self.pantalla.desplazar(3)
        elif evento.event_type == MouseEventType.SCROLL_DOWN:
            self.pantalla.desplazar(-3)
        else:
            return NotImplemented
        return None

    def is_focusable(self):
        return False


class Pantalla:
    def __init__(self, idle, historial, completador, input=None, output=None):
        self.idle = idle
        self._candado = threading.RLock()
        self._lineas = []          # líneas completas (texto con ANSI)
        self._cache = {}           # índice -> fragmentos ya convertidos
        self._parcial = ""         # lo escrito después del último salto de línea
        self.scroll = 0            # líneas desde el final (0 = siguiendo la salida)
        self.consola = ConsolaPantalla(self)

        # Lo que está corriendo en el hilo de trabajo
        self.ocupado = None        # texto de la línea que corre, o None
        self.comando = None        # la última línea que escribió el usuario
        self.desde = 0.0
        self.salir = False
        # Lo que el hilo espera del usuario
        self._selector = None      # (Selector, Event, caja)
        self._pregunta = None      # (texto, Event, caja)
        self._pendiente = None     # (función, Event, caja) para en_primer_plano

        self.entrada = Buffer(
            history=historial,
            completer=completador,
            complete_while_typing=True,
            auto_suggest=AutoSuggestFromHistory(),
            multiline=False,
            accept_handler=self._aceptar,
        )
        sin_dialogo = Condition(lambda: self._selector is None)
        con_lateral = Condition(lambda: ancho_lateral(self._columnas()) > 0)
        prompt = BufferControl(
            self.entrada,
            lexer=PygmentsLexer(VPlusLexer),
            input_processors=[BeforeInput(self._prompt), _Pista(self), AppendAutoSuggestion()],
        )

        def con_margenes(contenido, estilo=""):
            return VSplit([Window(width=MARGEN_IZQ), contenido, Window(width=MARGEN_DER)], style=estilo)

        izquierda = HSplit([
            # La franja de arriba: no se desplaza con la salida
            Window(FormattedTextControl(self._banda), height=lambda: self._alto_banda(),
                   style=lambda: banda.fondo(self._estado_banda())),
            Window(height=1, char="─", style=lambda: banda.estilo_linea(self._estado_banda())),
            con_margenes(Window(_ControlSalida(self), wrap_lines=False)),
            ConditionalContainer(con_margenes(self._marco(prompt)), sin_dialogo),
            ConditionalContainer(
                con_margenes(Window(FormattedTextControl(
                    lambda: self._selector[0].dibujar() if self._selector else []), dont_extend_height=True)),
                ~sin_dialogo),
            con_margenes(Window(FormattedTextControl([("class:atajos", ATAJOS)]), height=1)),
        ], padding=0, style="class:izquierda")
        cuerpo = VSplit([
            izquierda,
            ConditionalContainer(VSplit([
                Window(width=1, char="│", style="class:separador"),
                Window(FormattedTextControl(self._lateral), width=lambda: ancho_lateral(self._columnas()),
                       style="class:lateral"),
            ]), con_lateral),
        ])
        # El menú de completado va encima del recuadro del prompt (recuadro: 3 filas,
        # atajos: 1), alineado con su borde izquierdo.
        menu = CompletionsMenu(max_height=MENU_ALTO, scroll_offset=1)
        self.app = Application(
            layout=Layout(FloatContainer(cuerpo, floats=[
                Float(left=MARGEN_IZQ, bottom=4, content=menu),
            ]), focused_element=prompt),
            key_bindings=self._teclas(),
            style=merge_styles([ESTILO_PROMPT, ESTILO_SELECTOR, ESTILO_PANTALLA]),
            full_screen=True,
            mouse_support=True,
            refresh_interval=0.25,   # panel del robot, giro de "ejecutando" y la carita
            input=input,
            output=output,
        )

    # -- salida ---------------------------------------------------------------
    def _columnas(self):
        try:
            return self.app.output.get_size().columns
        except Exception:  # noqa: BLE001 - todavía sin terminal
            return shutil.get_terminal_size().columns

    def ancho_izquierda(self):
        """Columnas de la parte izquierda (franja, salida y prompt)."""
        columnas = self._columnas()
        lateral = ancho_lateral(columnas)
        return columnas - (lateral + 1 if lateral else 0)

    def ancho_salida(self):
        return max(20, self.ancho_izquierda() - MARGEN_IZQ - MARGEN_DER - 1)

    def agregar(self, texto):
        texto = texto.replace("\r\n", "\n").replace("\r", "")
        with self._candado:
            partes = (self._parcial + texto).split("\n")
            self._parcial = partes.pop()
            if partes:
                self._lineas.extend(partes)
                if self.scroll:   # quien está leyendo arriba no pierde su lugar
                    self.scroll += len(partes)
                sobra = len(self._lineas) - MAX_LINEAS
                if sobra > 0:
                    del self._lineas[:sobra]
                    self._cache.clear()
        self.app.invalidate()

    def limpiar(self):
        with self._candado:
            self._lineas, self._cache, self._parcial, self.scroll = [], {}, "", 0
        self.app.invalidate()

    def texto(self):
        """Toda la salida, sin colores (para las pruebas)."""
        with self._candado:
            lineas = self._lineas + ([self._parcial] if self._parcial else [])
            return "\n".join("".join(t for _, t in to_formatted_text(ANSI(l))) for l in lineas)

    def lineas_visibles(self, alto):
        with self._candado:
            total = len(self._lineas) + (1 if self._parcial else 0)
            self.scroll = max(0, min(self.scroll, total - alto))
            fin = total - self.scroll
            visibles = []
            for i in range(max(0, fin - alto), fin):
                if i == len(self._lineas):
                    visibles.append(to_formatted_text(ANSI(self._parcial)))
                    continue
                if i not in self._cache:
                    self._cache[i] = to_formatted_text(ANSI(self._lineas[i]))
                visibles.append(self._cache[i])
            return visibles

    def desplazar(self, n):
        with self._candado:
            self.scroll = max(0, self.scroll + n)
        self.app.invalidate()

    # -- partes de la pantalla --------------------------------------------------
    def _prompt(self):
        if self._pregunta:
            return [("class:cont", self._pregunta[0])]
        return [("class:prompt", "V+ ❯ ")]

    def _marco(self, prompt):
        """El prompt dentro de un recuadro con esquinas redondeadas. El borde se aclara
        mientras el menú de completado está abierto."""
        def borde():
            return "class:marco.activo" if self.entrada.complete_state else "class:marco"

        def esquina(c):
            return Window(width=1, height=1, char=c, style=borde)

        return HSplit([
            VSplit([esquina("╭"), Window(height=1, char="─", style=borde), esquina("╮")]),
            VSplit([esquina("│"), Window(width=1), Window(prompt, height=1, dont_extend_height=True),
                    Window(width=1), esquina("│")], style="class:entrada"),
            VSplit([esquina("╰"), Window(height=1, char="─", style=borde), esquina("╯")]),
        ])

    def _estado_banda(self):
        esperando = None
        if self._pregunta is not None:
            esperando = self._pregunta[0]
        elif self._selector is not None:
            esperando = self._selector[0].pregunta
        segundos = time.time() - self.desde if self.ocupado is not None else 0.0
        return banda.estado(self.idle, self.ocupado, self.comando, segundos, esperando)

    def _tamano_banda(self):
        return banda.tamano(self._alto(), self.ancho_izquierda())

    def _alto_banda(self):
        return banda.ALTO[self._tamano_banda()] - 1   # la línea inferior es otra ventana

    def _banda(self):
        return banda.dibujar(self.idle, self._estado_banda(), self.ancho_izquierda(), self._tamano_banda())

    def _lateral(self):
        return panel_lateral(self.idle, ancho_lateral(self._columnas()))

    # -- teclado ---------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()
        en_selector = Condition(lambda: self._selector is not None)

        @kb.add("up", filter=en_selector)
        @kb.add("s-tab", filter=en_selector)
        def _arriba(event):
            self._selector[0].subir()

        @kb.add("down", filter=en_selector)
        @kb.add("tab", filter=en_selector)
        def _abajo(event):
            self._selector[0].bajar()

        @kb.add("enter", filter=en_selector)
        def _elegir(event):
            self._responder_selector(self._selector[0].elegida())

        @kb.add("escape", filter=en_selector, eager=True)
        def _cancelar(event):
            self._responder_selector(None)

        for n in range(1, 10):
            @kb.add(str(n), filter=en_selector)
            def _numero(event, i=n - 1):
                s = self._selector[0]
                if i < len(s.opciones):
                    s.indice = i
                    self._responder_selector(s.elegida())

        @kb.add("c-c")
        def _ctrl_c(event):
            if self._selector:
                self._responder_selector(None)
            elif self._pregunta:
                self._responder_pregunta(None)
            elif self.ocupado is not None:
                threading.Thread(target=self.idle.interrumpir, daemon=True).start()
            elif self.entrada.text:
                self.entrada.reset()
            else:
                self.idle.consola.print("[dim](Ctrl+C) Escribe /salir o Ctrl+D para terminar.[/]")

        @kb.add("c-d", filter=~en_selector)
        def _ctrl_d(event):
            if self._pregunta:
                self._responder_pregunta(None)
            elif self.ocupado is None and not self.entrada.text:
                event.app.exit()

        @kb.add("pageup", filter=~has_completions)
        def _pag_arriba(event):
            self.desplazar(max(1, self._alto() - 2))

        @kb.add("pagedown", filter=~has_completions)
        def _pag_abajo(event):
            self.desplazar(-max(1, self._alto() - 2))

        @kb.add("c-l")
        def _limpiar(event):
            self.limpiar()

        return kb

    def _alto(self):
        try:
            return self.app.output.get_size().rows
        except Exception:  # noqa: BLE001
            return 24

    # -- la línea escrita -------------------------------------------------------
    def _aceptar(self, buffer):
        texto = buffer.text
        if self._pregunta:
            self._responder_pregunta(texto)
            buffer.reset()
            return True
        if self.ocupado is not None:
            return True     # se queda escrita hasta que termine lo que corre
        self.scroll = 0
        if not texto.strip():
            return False
        self.ocupado = self.comando = texto.strip()
        self.desde = time.time()
        threading.Thread(target=self._trabajar, args=(texto,), daemon=True).start()
        return False        # al historial y se borra

    def _trabajar(self, linea):
        try:
            seguir = self.idle.procesar(linea)
        except Exception as e:  # noqa: BLE001 - que el hilo nunca muera en silencio
            self.idle.mostrar_error(f"Error inesperado: {e}")
            seguir = True
        finally:
            self.ocupado = None
            self.app.invalidate()
        if not seguir:
            self.salir = True
            self._en_el_bucle(lambda: self.app.exit())

    def ocupar(self, texto):
        """El hilo de trabajo cambia lo que dice la línea de 'ejecutando'."""
        self.ocupado = texto
        self.desde = time.time()
        self.app.invalidate()

    # -- lo que el hilo de trabajo pide -----------------------------------------
    def _en_el_bucle(self, funcion):
        loop = self.app.loop
        if loop is not None and self.app.is_running:
            loop.call_soon_threadsafe(funcion)

    def elegir(self, pregunta, opciones, inicial=0):
        listo, caja = threading.Event(), {}
        self._selector = (Selector(pregunta, opciones, inicial), listo, caja)
        self.app.invalidate()
        listo.wait()
        return caja.get("r")

    def _responder_selector(self, valor):
        _, listo, caja = self._selector
        caja["r"] = valor
        self._selector = None
        listo.set()

    def preguntar(self, texto):
        """El prompt cambia a 'texto' y devuelve lo que se escriba (None si Ctrl+C)."""
        listo, caja = threading.Event(), {}
        self._pregunta = (texto, listo, caja)
        self.app.invalidate()
        listo.wait()
        return caja.get("r")

    def _responder_pregunta(self, texto):
        _, listo, caja = self._pregunta
        caja["r"] = texto
        self._pregunta = None
        listo.set()

    def en_primer_plano(self, funcion):
        """Corre funcion() en el hilo principal con la pantalla cerrada (para el editor
        y el jog, que tienen su propia aplicación). Al terminar, la pantalla vuelve."""
        listo, caja = threading.Event(), {}
        self._pendiente = (funcion, listo, caja)
        self._en_el_bucle(lambda: self.app.exit(result=_PRIMER_PLANO))
        listo.wait()
        if "e" in caja:
            raise caja["e"]
        return caja.get("r")

    # -- bucle ------------------------------------------------------------------
    def correr(self, al_empezar=None):
        """al_empezar(): se corre en el hilo de trabajo apenas se abre la pantalla."""
        if al_empezar:
            self.ocupado, self.desde = "", time.time()

            def empezar():
                try:
                    al_empezar()
                finally:
                    self.ocupado = None
                    self.app.invalidate()
            self.app.pre_run_callables.append(
                lambda: threading.Thread(target=empezar, daemon=True).start())
        while True:
            resultado = self.app.run()
            if resultado is not _PRIMER_PLANO:
                return
            funcion, listo, caja = self._pendiente
            self._pendiente = None
            try:
                caja["r"] = funcion()
            except BaseException as e:  # noqa: BLE001 - se relanza en el hilo de trabajo
                caja["e"] = e
            finally:
                listo.set()
            if self.salir:
                return
