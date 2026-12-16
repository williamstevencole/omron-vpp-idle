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

Todo lo que la consola imprime con rich va a un búfer (ConsolaPantalla) y se dibuja
en la parte izquierda. El búfer guarda lo que se imprimió (no el texto ya cortado) y
lo dibuja con el ancho que tiene la salida en cada momento: si la terminal cambia de
tamaño, la salida se vuelve a acomodar. Cada línea que se escribe se procesa en un
hilo aparte, así la pantalla y el panel siguen vivos mientras el robot se mueve.

Como un chat: la línea escrita se repite como "❯ línea" y lo que imprime el comando
va debajo, con "  ⎿ " delante. Entre un intercambio y el siguiente, una fila vacía.

Lo que el hilo necesita del usuario se resuelve aquí sin salir de la pantalla:
- elegir(): el selector (Sí / No, a qué conectarse) aparece en lugar del prompt.
- preguntar(): el prompt cambia (la IP, las líneas de un .PROGRAM).
- en_area(vista): el jog y el editor se dibujan en la parte izquierda, debajo de la
  franja, en lugar de la salida y el prompt. La franja y el panel siguen a la vista.
- en_primer_plano(): algo con su propia aplicación: la pantalla se cierra, corre, y
  la pantalla vuelve con todo lo que había.

Contrato de una vista para en_area (jog.py, editor/):
    contenedor()  -> Container de prompt_toolkit que ocupa el área.
    teclas()      -> KeyBindings; mientras la vista está abierta tienen prioridad.
    foco()        -> (opcional) lo que se enfoca al abrir, o None.
    estilo()      -> (opcional) Style que se agrega al de la pantalla.
    banda()       -> (opcional) None o dict(animo, titular, linea2, linea3) para la franja.
    al_abrir() / al_cerrar()  -> (opcionales) al mostrarse y al quitarse.
    al_terminar   -> lo asigna la pantalla; la vista llama self.al_terminar(resultado)
                     para cerrarse, y en_area devuelve ese resultado.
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
from prompt_toolkit.key_binding import ConditionalKeyBindings, DynamicKeyBindings, KeyBindings, merge_key_bindings
from prompt_toolkit.layout import (ConditionalContainer, DynamicContainer, Float, FloatContainer, HSplit, Layout,
                                   VSplit, Window)
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl, UIContent, UIControl
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import AppendAutoSuggestion, BeforeInput, Processor, Transformation
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.styles import DynamicStyle, merge_styles
from rich.console import Console, ConsoleDimensions

from ..lenguaje import VPlusLexer
from . import banda
from .estilos import ESTILO_PANTALLA, ESTILO_PROMPT
from .lateral import panel_lateral
from .selector import ESTILO_SELECTOR, Selector

MAX_BLOQUES = 3000         # historial de la salida (cada print es un bloque)
ANCHO_MINIMO_LATERAL = 90  # con menos columnas se esconde el panel
LATERAL_MINIMO = 34        # columnas del panel, como mínimo
LATERAL_PARTE = 0.30       # parte del ancho para el panel
MARGEN_IZQ, MARGEN_DER = 2, 1   # aire a los lados de la salida y del prompt
MENU_ALTO = 8              # filas del menú de completado
SANGRIA = "  ⎿ "           # delante de lo que imprime un comando
GRIS_CHAT = "#6c6f69"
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
    """Archivo de salida de rich para lo que no pasa por print() (status, Live...): el
    texto ya cortado va al búfer de la pantalla tal cual."""

    def __init__(self, pantalla):
        self.pantalla = pantalla

    def write(self, texto):
        self.pantalla.agregar(texto)
        return len(texto)

    def isatty(self):
        return True


class ConsolaPantalla(Console):
    """Console de rich que escribe en la pantalla, con el ancho de la salida.

    print() no corta el texto: guarda lo impreso como un bloque y la pantalla lo
    dibuja con el ancho que tenga la salida al momento de mostrarlo."""

    def __init__(self, pantalla):
        self.pantalla = pantalla
        super().__init__(file=_Escritor(pantalla), force_terminal=True, color_system="truecolor",
                         highlight=False, legacy_windows=False)

    @property
    def size(self):
        ancho = self.pantalla.ancho_salida()
        if self.pantalla.en_intercambio:   # lo de un comando va con "  ⎿ " delante
            ancho -= len(SANGRIA)
        return ConsoleDimensions(max(10, ancho), 50)

    @size.setter
    def size(self, valor):
        pass

    def print(self, *objetos, **opciones):
        if opciones.get("end", "\n") != "\n" or opciones.get("file") is not None:
            return super().print(*objetos, **opciones)   # sin salto: va como texto
        self.pantalla.agregar_bloque(objetos, opciones)

    def clear(self, home=True):
        self.pantalla.limpiar()


class _Bloque:
    """Lo que se imprimió con un print(): se vuelve a dibujar si cambia el ancho.

    objetos/opciones: los argumentos de print(); fijo: líneas ya convertidas (texto
    que llegó sin print, o la fila vacía entre intercambios)."""

    __slots__ = ("objetos", "opciones", "sangria", "fijo", "ancho", "lineas")

    def __init__(self, objetos=(), opciones=None, sangria=False, fijo=None):
        self.objetos, self.opciones, self.sangria, self.fijo = objetos, opciones or {}, sangria, fijo
        self.ancho, self.lineas = None, None

    def dibujar(self, ancho):
        """Las líneas del bloque (fragmentos de prompt_toolkit) para 'ancho' columnas."""
        if self.fijo is not None:
            return self.fijo
        if self.ancho != ancho:
            interno = max(10, ancho - (len(SANGRIA) if self.sangria else 0))
            c = Console(file=io.StringIO(), width=interno, force_terminal=True, color_system="truecolor",
                        highlight=False, legacy_windows=False)
            try:
                c.print(*self.objetos, **self.opciones)
                texto = c.file.getvalue()
            except Exception as e:  # noqa: BLE001 - que una línea rota no tumbe la pantalla
                texto = f"(no se pudo mostrar: {e})\n"
            filas = texto.replace("\r\n", "\n").split("\n")
            if filas and filas[-1] == "":
                filas.pop()
            lineas = [to_formatted_text(ANSI(f)) for f in filas]
            if self.sangria:
                lineas = [[(GRIS_CHAT, SANGRIA if i == 0 else " " * len(SANGRIA))] + list(l)
                          for i, l in enumerate(lineas)]
            self.ancho, self.lineas = ancho, lineas
        return self.lineas


class _ControlSalida(UIControl):
    """Las últimas líneas de la salida que caben, o más arriba si se hizo scroll."""

    def __init__(self, pantalla):
        self.pantalla = pantalla

    def create_content(self, width, height):
        self.pantalla.ancho_dibujado = width
        lineas = self.pantalla.lineas_visibles(height, width)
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
        self._bloques = []         # lo impreso (_Bloque), del más viejo al más nuevo
        self._parcial = ""         # texto sin print() después del último salto de línea
        self.scroll = 0            # líneas desde el final (0 = siguiendo la salida)
        self.ancho_dibujado = None  # columnas de la salida en el último dibujo
        self.en_intercambio = False  # lo que se imprime va con "  ⎿ " (lo de un comando)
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
        # La vista que ocupa el área izquierda (en_area): jog, editor
        self._vista = None         # (vista, contenedor, teclas, estilo, Event, caja)

        self.entrada = Buffer(
            history=historial,
            completer=completador,
            complete_while_typing=True,
            auto_suggest=AutoSuggestFromHistory(),
            multiline=False,
            accept_handler=self._aceptar,
        )
        sin_dialogo = Condition(lambda: self._selector is None)
        en_vista = Condition(lambda: self._vista is not None)
        con_lateral = Condition(lambda: ancho_lateral(self._columnas()) > 0)
        prompt = BufferControl(
            self.entrada,
            lexer=PygmentsLexer(VPlusLexer),
            input_processors=[BeforeInput(self._prompt), _Pista(self), AppendAutoSuggestion()],
        )

        def con_margenes(contenido, estilo=""):
            return VSplit([Window(width=MARGEN_IZQ), contenido, Window(width=MARGEN_DER)], style=estilo)

        chat = HSplit([
            con_margenes(Window(_ControlSalida(self), wrap_lines=False)),
            ConditionalContainer(con_margenes(self._marco(prompt)), sin_dialogo),
            ConditionalContainer(
                con_margenes(Window(FormattedTextControl(
                    lambda: self._selector[0].dibujar() if self._selector else []), dont_extend_height=True)),
                ~sin_dialogo),
            con_margenes(Window(FormattedTextControl([("class:atajos", ATAJOS)]), height=1)),
        ])
        # Si la vista no dice qué enfocar, el foco va aquí (no al prompt escondido)
        self._ancla = Window(FormattedTextControl("", focusable=True), height=0)
        area = HSplit([DynamicContainer(lambda: self._vista[1] if self._vista else Window()), self._ancla])
        izquierda = HSplit([
            # La franja de arriba: no se desplaza con la salida
            Window(FormattedTextControl(self._banda), height=lambda: self._alto_banda(),
                   style=lambda: banda.fondo(self._estado_banda())),
            Window(height=1, char="▔", style=lambda: banda.estilo_linea(self._estado_banda())),
            ConditionalContainer(chat, ~en_vista),
            ConditionalContainer(area, en_vista),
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
        self._prompt_control = prompt
        self._estilo_base = merge_styles([ESTILO_PROMPT, ESTILO_SELECTOR, ESTILO_PANTALLA])
        self.app = Application(
            layout=Layout(FloatContainer(cuerpo, floats=[
                # Con una vista abierta no: el editor trae su propio menú
                Float(left=MARGEN_IZQ, bottom=4, content=ConditionalContainer(menu, ~en_vista)),
            ]), focused_element=prompt),
            # Las teclas de la vista van después: ganan si las dos atienden la misma
            key_bindings=merge_key_bindings([
                self._teclas(),
                ConditionalKeyBindings(DynamicKeyBindings(lambda: self._vista[2] if self._vista else None),
                                       en_vista),
            ]),
            style=DynamicStyle(lambda: self._vista[3] if self._vista else self._estilo_base),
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
        """Columnas de la salida: las del último dibujo; antes del primero, la cuenta."""
        if self.ancho_dibujado:
            return self.ancho_dibujado
        return max(20, self.ancho_izquierda() - MARGEN_IZQ - MARGEN_DER)

    def _nuevo(self, bloque):
        with self._candado:
            if self._parcial:   # lo que quedó sin salto de línea va antes
                self._bloques.append(_Bloque(fijo=[to_formatted_text(ANSI(self._parcial))]))
                self._parcial = ""
            self._bloques.append(bloque)
            if self.scroll:   # quien está leyendo arriba no pierde su lugar
                self.scroll += len(bloque.dibujar(self.ancho_salida()))
            sobra = len(self._bloques) - MAX_BLOQUES
            if sobra > 0:
                del self._bloques[:sobra]
        self.app.invalidate()

    def agregar_bloque(self, objetos, opciones):
        """Un print() de rich: se guarda tal cual y se dibuja con el ancho del momento."""
        self._nuevo(_Bloque(objetos, opciones, sangria=self.en_intercambio))

    def agregar(self, texto):
        """Texto ya hecho (lo que rich escribe sin print): se guarda línea por línea."""
        texto = texto.replace("\r\n", "\n").replace("\r", "")
        with self._candado:
            partes = (self._parcial + texto).split("\n")
            self._parcial = ""
            ultima = partes.pop()
            for linea in partes:
                self._nuevo(_Bloque(fijo=[to_formatted_text(ANSI(linea))]))
            self._parcial = ultima
        self.app.invalidate()

    def eco(self, renderable):
        """La línea que escribió el usuario, con una fila vacía antes si ya hay salida.
        Lo que se imprima después, hasta que termine el comando, va con "  ⎿ "."""
        with self._candado:
            ultimas = self._bloques[-1].dibujar(self.ancho_salida()) if self._bloques else [[]]
            if ultimas and "".join(t for _, t in ultimas[-1]).strip():
                self._bloques.append(_Bloque(fijo=[[]]))
            self.en_intercambio = False
            self._nuevo(_Bloque((renderable,), {}))
            self.en_intercambio = True

    def limpiar(self):
        with self._candado:
            self._bloques, self._parcial, self.scroll = [], "", 0
        self.app.invalidate()

    def texto(self):
        """Toda la salida, sin colores (para las pruebas)."""
        with self._candado:
            ancho = self.ancho_salida()
            lineas = [l for b in self._bloques for l in b.dibujar(ancho)]
            if self._parcial:
                lineas.append(to_formatted_text(ANSI(self._parcial)))
            return "\n".join("".join(t for _, t in l).rstrip() for l in lineas)

    def lineas_visibles(self, alto, ancho=None):
        """Las líneas que caben en 'alto' filas, desde abajo menos lo desplazado.
        Solo se dibujan los bloques necesarios, del último hacia atrás."""
        ancho = ancho or self.ancho_salida()
        with self._candado:
            extra = []
            if self._parcial:
                extra.append(to_formatted_text(ANSI(self._parcial)))
            girando = self._linea_ocupado()
            if girando:
                extra.append(girando)
            necesarias = self.scroll + alto
            juntas, i = list(extra), len(self._bloques) - 1
            while i >= 0 and len(juntas) < necesarias:
                juntas[:0] = self._bloques[i].dibujar(ancho)
                i -= 1
            if i < 0:   # se llegó al principio: el scroll no pasa de ahí
                self.scroll = max(0, min(self.scroll, len(juntas) - alto))
            fin = len(juntas) - self.scroll
            return juntas[max(0, fin - alto):fin]

    def _linea_ocupado(self):
        """'  ⎿ ⠹ moviendo  1.2 s' al final de la salida mientras corre un comando."""
        if not self.ocupado or not self.en_intercambio or self._selector or self._pregunta:
            return None
        segundos = time.time() - self.desde
        giro = banda.GIRO[int(segundos * 8) % len(banda.GIRO)]
        if self.idle.cubo.animo == "pensando":
            que, color = self.ocupado.rstrip(". "), banda.TONOS["pensando"].color
        else:
            que = "moviendo" if banda._es_movimiento(self.ocupado) else "ejecutando"
            color = banda.TONOS["trabajando"].color
        return [(GRIS_CHAT, SANGRIA), (color, f"{giro} {que}  {segundos:.1f} s")]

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
        if self._vista is not None and hasattr(self._vista[0], "banda"):
            try:
                datos = self._vista[0].banda()
            except Exception:  # noqa: BLE001 - la franja no puede tumbar la pantalla
                datos = None
            if datos:
                return banda.de_vista(datos)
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
        en_vista = Condition(lambda: self._vista is not None)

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
            if self._vista:     # la vista no atendió Ctrl+C: se cierra
                self._vista[0].al_terminar(None)
            elif self._selector:
                self._responder_selector(None)
            elif self._pregunta:
                self._responder_pregunta(None)
            elif self.ocupado is not None:
                threading.Thread(target=self.idle.interrumpir, daemon=True).start()
            elif self.entrada.text:
                self.entrada.reset()
            else:
                self.idle.consola.print("[dim](Ctrl+C) Escribe /salir o Ctrl+D para terminar.[/]")

        @kb.add("c-d", filter=~en_selector & ~en_vista)
        def _ctrl_d(event):
            if self._pregunta:
                self._responder_pregunta(None)
            elif self.ocupado is None and not self.entrada.text:
                event.app.exit()

        @kb.add("pageup", filter=~has_completions & ~en_vista)
        def _pag_arriba(event):
            self.desplazar(max(1, self._alto() - 2))

        @kb.add("pagedown", filter=~has_completions & ~en_vista)
        def _pag_abajo(event):
            self.desplazar(-max(1, self._alto() - 2))

        @kb.add("c-l", filter=~en_vista)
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
            self.en_intercambio = False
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

    def en_area(self, vista):
        """Muestra 'vista' en el área izquierda, debajo de la franja, y espera a que se
        cierre (vista.al_terminar(resultado)). Se llama desde el hilo de trabajo.
        Devuelve el resultado con que se cerró (None con Ctrl+C si la vista no lo atiende)."""
        if not self.app.is_running:
            return vista.correr()
        listo, caja = threading.Event(), {}

        def terminar(resultado=None):
            if caja.get("cerrando"):
                return
            caja["cerrando"], caja["r"] = True, resultado
            self._en_el_bucle(cerrar)

        def cerrar():
            # Solo quitar la vista: al_cerrar (que puede tardar, p. ej. el jog para sus
            # hilos y al robot) corre después en el hilo de trabajo, no en el bucle
            try:
                self._vista = None
                self.app.layout.focus(self._prompt_control)
                self.app.invalidate()
            finally:
                listo.set()

        def abrir():
            try:
                vista.al_terminar = terminar
                contenedor = vista.contenedor()
                teclas = vista.teclas() if hasattr(vista, "teclas") else None
                estilo = vista.estilo() if hasattr(vista, "estilo") else None
                estilo = merge_styles([self._estilo_base, estilo]) if estilo else self._estilo_base
                self._vista = (vista, contenedor, teclas, estilo, listo, caja)
                foco = vista.foco() if hasattr(vista, "foco") else None
                try:
                    self.app.layout.focus(foco if foco is not None else contenedor)
                except ValueError:   # nada enfocable: que el prompt escondido no reciba teclas
                    self.app.layout.focus(self._ancla)
                if hasattr(vista, "al_abrir"):
                    vista.al_abrir()
                caja["abierta"] = True
                self.app.invalidate()
            except BaseException as e:  # noqa: BLE001 - se relanza en el hilo de trabajo
                caja["e"], caja["cerrando"] = e, True
                self._vista = None
                self.app.layout.focus(self._prompt_control)
                listo.set()

        self._en_el_bucle(abrir)
        listo.wait()
        # La vista ya salió del área: lo que tarde al_cerrar no congela la pantalla
        if caja.get("abierta") and hasattr(vista, "al_cerrar"):
            try:
                vista.al_cerrar()
            except Exception as e:  # noqa: BLE001 - se relanza abajo
                caja.setdefault("e", e)
        if "e" in caja:
            raise caja["e"]
        return caja.get("r")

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
            if self._vista is not None:   # se salió con una vista abierta: que el hilo siga
                _, _, _, _, listo, caja = self._vista
                self._vista = None
                listo.set()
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
