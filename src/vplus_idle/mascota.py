"""Cubo: la mascota del IDLE. Un robot cubo hecho con bloques Unicode.

El dibujo se arma por piezas (antena, cabeza, pantalla, ojos, brazos,
piernas y pinza), cada una con su color. Así se puede animar cambiando
una sola pieza por cuadro.

- Los ojos y la marca (?, !, z) dependen del ánimo.
- La luz de la antena depende de la conexión: SIM, emulador de ACE, REAL o sin conexión.
- Los brazos pueden estar abajo, arriba o saludando.
- La pinza (opcional) se dibuja abierta o cerrada.
"""

from dataclasses import dataclass

from rich.text import Text

# --- Paleta -----------------------------------------------------------------
CUERPO = "#c9d1e0"     # metal claro
SOMBRA = "#7d8799"     # antena, piernas y pinza
PANTALLA = "#141821"   # fondo de la cara
LED_APAGADO = "#3a4150"

LED_CONEXION = {
    "sim": "#5fafff",       # azul: simulador local
    "emulador": "#d787ff",  # violeta: emulador de ACE
    "real": "#5fff87",   # verde: controlador real
    "nada": "#ff5f5f",   # rojo: sin conexión
}

# --- Ojos: 2 filas x 3 columnas (grande) y 2 columnas (barra de estado) -----
OJOS = {
    "abierto": (("▟█▙", "▜█▛"), "██"),
    "feliz":   (("▗▄▖", "▀ ▀"), "▀▀"),   # arcos ^ ^
    "arriba":  (("▟█▙", "▀▀▀"), "▀▀"),   # mirando hacia arriba
    "cerrado": (("   ", "▀▀▀"), "▁▁"),
    "x":       (("▚▄▞", "▞▀▚"), "▚▞"),
}


@dataclass(frozen=True)
class Animo:
    ojos: str
    color: str        # color de ojos y marca
    marca: str = " "  # al lado de la antena
    brazos: str = "abajo"


ANIMOS = {
    "normal":     Animo("abierto", "#5fd7ff"),
    "feliz":      Animo("feliz", "#5fd7ff"),
    "pensando":   Animo("arriba", "#5fd7ff", "?"),
    "trabajando": Animo("abierto", "#ffd75f"),
    "listo":      Animo("feliz", "#87ff87", brazos="arriba"),
    "error":      Animo("x", "#ff5f5f", "!"),
    "durmiendo":  Animo("cerrado", "#5f87d7", "z"),
}

# --- Brazos: {fila: (izquierda, derecha)}, 2 columnas por lado ---------------
_BRAZO_ABAJO = {4: (" █", "█ "), 5: (" █", "█ "), 6: (" ▀", "▀ ")}
_BRAZO_ARRIBA = {2: ("█ ", " █"), 3: ("▝▙", "▟▘"), 4: (" ▝", "▘ ")}   # en diagonal hacia afuera
BRAZOS = {
    "abajo": (_BRAZO_ABAJO, _BRAZO_ABAJO),
    "arriba": (_BRAZO_ARRIBA, _BRAZO_ARRIBA),
    "saludo": (_BRAZO_ABAJO, _BRAZO_ARRIBA),   # izquierdo abajo, derecho arriba
}

# Pinza a la derecha, en las filas de la pantalla (reemplaza el brazo derecho)
PINZA = {
    "abierta": {4: "  ┏━━", 5: "━━┫  ", 6: "  ┗━━"},
    "cerrada": {4: "  ┏━╮", 5: "━━┫ │", 6: "  ┗━╯"},
}
ANCHO_PINZA = 5

FILAS_GRANDE = range(0, 9)   # todo el cuerpo
FILAS_CARA = range(3, 7)     # solo la pantalla: para mensajes en línea


class Cubo:
    def __init__(self):
        self.animo = "normal"
        self.conexion = "sim"

    def poner(self, animo: str):
        if animo in ANIMOS:
            self.animo = animo

    @property
    def _a(self) -> Animo:
        return ANIMOS[self.animo]

    @property
    def led(self) -> str:
        return LED_CONEXION.get(self.conexion, LED_CONEXION["nada"])

    # -- dibujo ---------------------------------------------------------------
    def dibujo(self, *, cara=False, brazos=None, ojos=None, led_encendido=True, pinza=None) -> Text:
        """Arma el dibujo.

        cara:  solo la pantalla (4 filas) en vez del cuerpo entero (9 filas).
        brazos / ojos:  reemplazan los del ánimo (para animar).
        pinza:  None, "abierta" o "cerrada".
        """
        a = self._a
        ojo = OJOS[ojos or a.ojos][0]
        brazo_izq, brazo_der = BRAZOS[brazos or a.brazos]
        color_led = self.led if led_encendido else LED_APAGADO
        en_pantalla = f"on {PANTALLA}"
        estilo_ojo = f"bold {a.color} {en_pantalla}"

        cuerpo = {
            0: [("       ", ""), ("●", f"bold {color_led}"), (" ", ""), (a.marca, f"bold {a.color}"), ("     ", "")],
            1: [("       ", ""), ("┃", SOMBRA), ("       ", "")],
            2: [("▗▄▄▄▄▄▄█▄▄▄▄▄▄▖", CUERPO)],
            3: [("▐█", CUERPO), ("▀" * 11, f"{CUERPO} {en_pantalla}"), ("█▌", CUERPO)],
            4: [("▐█", CUERPO), (" ", en_pantalla), (ojo[0], estilo_ojo), ("   ", en_pantalla),
                (ojo[0], estilo_ojo), (" ", en_pantalla), ("█▌", CUERPO)],
            5: [("▐█", CUERPO), (" ", en_pantalla), (ojo[1], estilo_ojo), ("   ", en_pantalla),
                (ojo[1], estilo_ojo), (" ", en_pantalla), ("█▌", CUERPO)],
            6: [("▐█", CUERPO), ("▄" * 11, f"{CUERPO} {en_pantalla}"), ("█▌", CUERPO)],
            7: [("▝▜███████████▛▘", CUERPO)],
            8: [("   ▜█▛   ▜█▛   ", SOMBRA)],
        }

        salida = Text()
        filas = FILAS_CARA if cara else FILAS_GRANDE
        for n, fila in enumerate(filas):
            izq = brazo_izq.get(fila, ("  ", ""))[0]
            if pinza:
                der = PINZA[pinza].get(fila, " " * (ANCHO_PINZA + 2))
                der = der.ljust(ANCHO_PINZA + 2)
            else:
                der = brazo_der.get(fila, ("", "  "))[1]
            salida.append(izq, style=CUERPO)
            for texto, estilo in cuerpo[fila]:
                salida.append(texto, style=estilo)
            salida.append(der, style=SOMBRA if pinza else CUERPO)
            if n < len(filas) - 1:
                salida.append("\n")
        return salida

    def mini(self, parpadeo=False) -> str:
        """Carita de una línea para la barra de estado (HTML de prompt_toolkit)."""
        a = self._a
        o = OJOS["cerrado" if parpadeo else a.ojos][1]
        return (
            f'<style fg="{self.led}">●</style>'
            f'<style fg="{CUERPO}">▐</style>'
            f'<style fg="{a.color}" bg="{PANTALLA}"> {o} {o} </style>'
            f'<style fg="{CUERPO}">▌</style>'
        )
