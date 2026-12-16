"""La salida de la pantalla: lo que la consola imprime con rich, en un búfer.

El búfer (Salida) guarda lo que se imprimió (no el texto ya cortado) y lo dibuja con
el ancho que tiene la salida en cada momento: si la terminal cambia de tamaño, la
salida se vuelve a acomodar. Cada print() es un bloque (_Bloque) que recuerda sus
líneas para el último ancho, así no se vuelve a pasar por rich en cada dibujo.

Como un chat: la línea escrita se repite como "❯ línea" (eco) y lo que imprime el
comando va debajo, con "  ⎿ " delante. Entre un intercambio y el siguiente, una fila
vacía.

ConsolaPantalla es la Console de rich que escribe aquí, y ControlSalida el UIControl
de prompt_toolkit que muestra las últimas líneas (o más arriba si se hizo scroll).
"""

import io
import threading

from prompt_toolkit.formatted_text import ANSI, to_formatted_text
from prompt_toolkit.layout.controls import UIContent, UIControl
from prompt_toolkit.mouse_events import MouseEventType
from rich.console import Console, ConsoleDimensions

from ..paleta import TENUE

MAX_BLOQUES = 3000         # historial de la salida (cada print es un bloque)
SANGRIA = "  ⎿ "           # delante de lo que imprime un comando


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
                lineas = [[(TENUE, SANGRIA if i == 0 else " " * len(SANGRIA))] + list(l)
                          for i, l in enumerate(lineas)]
            self.ancho, self.lineas = ancho, lineas
        return self.lineas


class Salida:
    """El búfer de lo impreso.

    invalidar():       pide redibujar (se llama desde cualquier hilo).
    ancho_previsto():  columnas de la salida antes del primer dibujo.
    extra():           una línea más al final (el giro de "ejecutando"), o None.
    """

    def __init__(self, invalidar, ancho_previsto, extra=lambda: None):
        self._invalidar, self._ancho_previsto, self._extra = invalidar, ancho_previsto, extra
        self._candado = threading.RLock()
        self._bloques = []           # lo impreso (_Bloque), del más viejo al más nuevo
        self._parcial = ""           # texto sin print() después del último salto de línea
        self.scroll = 0              # líneas desde el final (0 = siguiendo la salida)
        self.ancho_dibujado = None   # columnas de la salida en el último dibujo
        self.en_intercambio = False  # lo que se imprime va con "  ⎿ " (lo de un comando)

    def ancho(self):
        """Columnas de la salida: las del último dibujo; antes del primero, la cuenta."""
        return self.ancho_dibujado or self._ancho_previsto()

    def _nuevo(self, bloque):
        with self._candado:
            if self._parcial:   # lo que quedó sin salto de línea va antes
                self._bloques.append(_Bloque(fijo=[to_formatted_text(ANSI(self._parcial))]))
                self._parcial = ""
            self._bloques.append(bloque)
            if self.scroll:   # quien está leyendo arriba no pierde su lugar
                self.scroll += len(bloque.dibujar(self.ancho()))
            sobra = len(self._bloques) - MAX_BLOQUES
            if sobra > 0:
                del self._bloques[:sobra]
        self._invalidar()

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
        self._invalidar()

    def eco(self, renderable):
        """La línea que escribió el usuario, con una fila vacía antes si ya hay salida.
        Lo que se imprima después, hasta que termine el comando, va con "  ⎿ "."""
        with self._candado:
            ultimas = self._bloques[-1].dibujar(self.ancho()) if self._bloques else [[]]
            if ultimas and "".join(t for _, t in ultimas[-1]).strip():
                self._bloques.append(_Bloque(fijo=[[]]))
            self.en_intercambio = False
            self._nuevo(_Bloque((renderable,), {}))
            self.en_intercambio = True

    def limpiar(self):
        with self._candado:
            self._bloques, self._parcial, self.scroll = [], "", 0
        self._invalidar()

    def texto(self):
        """Toda la salida, sin colores (para las pruebas)."""
        with self._candado:
            ancho = self.ancho()
            lineas = [l for b in self._bloques for l in b.dibujar(ancho)]
            if self._parcial:
                lineas.append(to_formatted_text(ANSI(self._parcial)))
            return "\n".join("".join(t for _, t in l).rstrip() for l in lineas)

    def lineas_visibles(self, alto, ancho=None):
        """Las líneas que caben en 'alto' filas, desde abajo menos lo desplazado.
        Solo se dibujan los bloques necesarios, del último hacia atrás."""
        ancho = ancho or self.ancho()
        with self._candado:
            extra = []
            if self._parcial:
                extra.append(to_formatted_text(ANSI(self._parcial)))
            girando = self._extra()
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

    def desplazar(self, n):
        with self._candado:
            self.scroll = max(0, self.scroll + n)
        self._invalidar()


class _Escritor(io.TextIOBase):
    """Archivo de salida de rich para lo que no pasa por print() (status, Live...): el
    texto ya cortado va al búfer tal cual."""

    def __init__(self, salida):
        self.salida = salida

    def write(self, texto):
        self.salida.agregar(texto)
        return len(texto)

    def isatty(self):
        return True


class ConsolaPantalla(Console):
    """Console de rich que escribe en la salida, con su ancho.

    print() no corta el texto: guarda lo impreso como un bloque y la pantalla lo
    dibuja con el ancho que tenga la salida al momento de mostrarlo."""

    def __init__(self, salida):
        self.salida = salida
        super().__init__(file=_Escritor(salida), force_terminal=True, color_system="truecolor",
                         highlight=False, legacy_windows=False)

    @property
    def size(self):
        ancho = self.salida.ancho()
        if self.salida.en_intercambio:   # lo de un comando va con "  ⎿ " delante
            ancho -= len(SANGRIA)
        return ConsoleDimensions(max(10, ancho), 50)

    @size.setter
    def size(self, valor):
        pass

    def print(self, *objetos, **opciones):
        if opciones.get("end", "\n") != "\n" or opciones.get("file") is not None:
            return super().print(*objetos, **opciones)   # sin salto: va como texto
        self.salida.agregar_bloque(objetos, opciones)

    def clear(self, home=True):
        self.salida.limpiar()


class ControlSalida(UIControl):
    """Las últimas líneas de la salida que caben, o más arriba si se hizo scroll."""

    def __init__(self, salida):
        self.salida = salida

    def create_content(self, width, height):
        self.salida.ancho_dibujado = width
        lineas = self.salida.lineas_visibles(height, width)
        return UIContent(get_line=lambda i: lineas[i], line_count=len(lineas))

    def mouse_handler(self, evento):
        if evento.event_type == MouseEventType.SCROLL_UP:
            self.salida.desplazar(3)
        elif evento.event_type == MouseEventType.SCROLL_DOWN:
            self.salida.desplazar(-3)
        else:
            return NotImplemented
        return None

    def is_focusable(self):
        return False
