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

Todo lo que la consola imprime con rich va a un búfer (salida.py) y se dibuja en la
parte izquierda; el recuadro del prompt está en recuadro.py. Cada línea que se
escribe se procesa en un hilo aparte, así la pantalla y el panel siguen vivos
mientras el robot se mueve. Lo que ese hilo necesita del usuario (elegir, preguntar,
abrir el jog o el editor en el área) está en dialogos.py.
"""

import os
import shutil
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.buffer import CompletionState
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.filters import Condition, has_completions
from prompt_toolkit.key_binding import ConditionalKeyBindings, DynamicKeyBindings, KeyBindings, merge_key_bindings
from prompt_toolkit.layout import (ConditionalContainer, DynamicContainer, Float, FloatContainer, HSplit, Layout,
                                   VSplit, Window)
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import AppendAutoSuggestion, BeforeInput
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.styles import DynamicStyle, merge_styles

from ..lenguaje import VPlusLexer
from ..paleta import TENUE, TONOS
from . import banda
from .dialogos import Dialogos
from .estilos import ESTILO_PANTALLA, ESTILO_PROMPT
from .lateral import panel_lateral
from .recuadro import Pista, recuadro
from .salida import SANGRIA, ConsolaPantalla, ControlSalida, Salida
from .selector import ESTILO_SELECTOR, teclas_selector

ANCHO_MINIMO_LATERAL = 90  # con menos columnas se esconde el panel
LATERAL_MINIMO = 34        # columnas del panel, como mínimo
LATERAL_PARTE = 0.30       # parte del ancho para el panel
MARGEN_IZQ, MARGEN_DER = 2, 1   # aire a los lados de la salida y del prompt
MENU_ALTO = 8              # filas del menú de completado
ATAJOS = "Tab completa   ↑ historial   PgUp PgDn desplaza   Ctrl+C detiene   Ctrl+D sale"


def ancho_lateral(columnas):
    """Columnas del panel del robot: 30 % del ancho, al menos 34; 0 si no cabe."""
    if columnas < ANCHO_MINIMO_LATERAL:
        return 0
    return max(LATERAL_MINIMO, int(columnas * LATERAL_PARTE))


def completar_con_tab(buffer):
    """Tab completa con lo que hay escrito AHORA. El completado mientras se escribe va
    en segundo plano: si Tab llegaba antes de que terminara (escribiendo rápido), se
    abría el menú sin completar nada. Una opción: la escribe. Varias: escribe la parte
    que tienen en común y muestra el menú; si no tienen nada más en común, elige la
    primera. Con el menú ya recorriéndose, Tab pasa a la siguiente."""
    estado = buffer.complete_state
    if estado and estado.complete_index is not None:
        buffer.complete_next()
        return
    opciones = list(buffer.completer.get_completions(buffer.document, CompleteEvent(completion_requested=True)))
    if not opciones:
        return
    if len(opciones) == 1:
        buffer.apply_completion(opciones[0])
        return
    escrito = -opciones[0].start_position
    comun = os.path.commonprefix([o.text for o in opciones])
    if len(comun) > escrito and all(o.start_position == -escrito for o in opciones):
        buffer.delete_before_cursor(escrito)
        buffer.insert_text(comun)       # vuelve a abrir el menú con lo que queda
        return
    # El menú con estas opciones y la primera elegida (sin esperar al segundo plano)
    buffer.complete_state = CompletionState(original_document=buffer.document, completions=opciones)
    buffer.go_to_completion(0)


class Pantalla(Dialogos):
    def __init__(self, idle, historial, completador, input=None, output=None):
        self.idle = idle
        self.salida = Salida(invalidar=lambda: self.app.invalidate(),
                             ancho_previsto=lambda: max(20, self.ancho_izquierda() - MARGEN_IZQ - MARGEN_DER),
                             extra=self._linea_ocupado)
        self.consola = ConsolaPantalla(self.salida)

        # Lo que está corriendo en el hilo de trabajo
        self.ocupado = None        # texto de la línea que corre, o None
        self.comando = None        # la última línea que escribió el usuario
        self.desde = 0.0
        # Lo que el hilo espera del usuario (dialogos.py)
        self._selector = None      # (Selector, Event, caja)
        self._pregunta = None      # (texto, Event, caja)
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
            input_processors=[BeforeInput(self._prompt), Pista(lambda: self._pregunta is None),
                              AppendAutoSuggestion()],
        )

        # Anchos exactos en cada VSplit: si una columna es flexible, prompt_toolkit reparte
        # el ancho de a una columna por vez en cada dibujo (take_using_weights), y con la
        # pantalla grande eso eran ~45 ms por tecla.
        def ancho_contenido():
            return max(1, self.ancho_izquierda() - MARGEN_IZQ - MARGEN_DER)

        def con_margenes(contenido, estilo=""):
            return VSplit([Window(width=MARGEN_IZQ), HSplit([contenido], width=ancho_contenido),
                           Window(width=MARGEN_DER)], style=estilo)

        chat = HSplit([
            con_margenes(Window(ControlSalida(self.salida), wrap_lines=False)),
            ConditionalContainer(con_margenes(recuadro(prompt, lambda: self.entrada.complete_state,
                                                       ancho_contenido)),
                                 sin_dialogo),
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
        ], padding=0, style="class:izquierda", width=lambda: max(1, self.ancho_izquierda()))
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

    # -- medidas ------------------------------------------------------------------
    def _columnas(self):
        try:
            return self.app.output.get_size().columns
        except Exception:  # noqa: BLE001 - todavía sin terminal
            return shutil.get_terminal_size().columns

    def _alto(self):
        try:
            return self.app.output.get_size().rows
        except Exception:  # noqa: BLE001
            return 24

    def ancho_izquierda(self):
        """Columnas de la parte izquierda (franja, salida y prompt)."""
        columnas = self._columnas()
        lateral = ancho_lateral(columnas)
        return columnas - (lateral + 1 if lateral else 0)

    def ancho_salida(self):
        """Columnas de la salida: las del último dibujo; antes del primero, la cuenta."""
        return self.salida.ancho()

    # -- salida (salida.py) ---------------------------------------------------------
    def eco(self, renderable):
        """La línea que escribió el usuario; lo que imprima el comando va con "  ⎿ "."""
        self.salida.eco(renderable)

    def texto(self):
        """Toda la salida, sin colores (para las pruebas)."""
        return self.salida.texto()

    def _linea_ocupado(self):
        """'  ⎿ ⠹ moviendo  1.2 s' al final de la salida mientras corre un comando."""
        if not self.ocupado or not self.salida.en_intercambio or self._selector or self._pregunta:
            return None
        segundos = time.time() - self.desde
        giro = banda.GIRO[int(segundos * 8) % len(banda.GIRO)]
        if self.idle.cubo.animo == "pensando":
            que, color = self.ocupado.rstrip(". "), TONOS["pensando"].color
        else:
            que = "moviendo" if banda._es_movimiento(self.ocupado) else "ejecutando"
            color = TONOS["trabajando"].color
        return [(TENUE, SANGRIA), (color, f"{giro} {que}  {segundos:.1f} s")]

    # -- partes de la pantalla --------------------------------------------------
    def _prompt(self):
        if self._pregunta:
            return [("class:cont", self._pregunta[0])]
        return [("class:prompt", "V+ ❯ ")]

    def _estado_banda(self):
        if self._vista is not None:
            try:
                e = self._vista[0].banda()
            except Exception:  # noqa: BLE001 - la franja no puede tumbar la pantalla
                e = None
            if e is not None:
                return banda.de_vista(e)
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
            self.salida.desplazar(max(1, self._alto() - 2))

        @kb.add("pagedown", filter=~has_completions & ~en_vista)
        def _pag_abajo(event):
            self.salida.desplazar(-max(1, self._alto() - 2))

        @kb.add("c-l", filter=~en_vista)
        def _limpiar(event):
            self.salida.limpiar()

        @kb.add("tab", filter=~en_selector & ~en_vista)
        def _tab(event):
            completar_con_tab(self.entrada)

        # El selector (elegir()), con sus propias teclas
        return merge_key_bindings([
            kb, teclas_selector(lambda: self._selector[0], lambda event, valor: self._responder_selector(valor),
                                en_selector)])

    # -- la línea escrita -------------------------------------------------------
    def _aceptar(self, buffer):
        texto = buffer.text
        if self._pregunta:
            self._responder_pregunta(texto)
            buffer.reset()
            return True
        if self.ocupado is not None:
            return True     # se queda escrita hasta que termine lo que corre
        self.salida.scroll = 0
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
            self.salida.en_intercambio = False
            self.app.invalidate()
        if not seguir:
            self._en_el_bucle(lambda: self.app.exit())

    def ocupar(self, texto):
        """El hilo de trabajo cambia lo que dice la línea de 'ejecutando'."""
        self.ocupado = texto
        self.desde = time.time()
        self.app.invalidate()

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
        self.app.run()
        self._soltar_vista()
