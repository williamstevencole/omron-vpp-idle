"""Datos del dibujo de Cubo: ojos, ánimos, brazos y pinza.

Para cambiar la forma de Cubo (o agregar un ánimo) basta con tocar este archivo; sus
colores están en vplus_idle/paleta.py (un ánimo nuevo necesita su Tono ahí).
"""

from dataclasses import dataclass

from ..paleta import CONEXION, CUBO_CUERPO, CUBO_LED_APAGADO, CUBO_PANTALLA, CUBO_SOMBRA, tono

# --- Colores (de vplus_idle/paleta.py: los ánimos y la conexión son los mismos de
# la franja y del panel del robot) --------------------------------------------
CUERPO = CUBO_CUERPO
SOMBRA = CUBO_SOMBRA
PANTALLA = CUBO_PANTALLA
LED_APAGADO = CUBO_LED_APAGADO

LED_CONEXION = CONEXION    # la luz de la antena: el mismo color que el ● del panel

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
    color: str        # color de ojos y marca: el del tono del ánimo (paleta.TONOS)
    marca: str = " "  # al lado de la antena
    brazos: str = "abajo"


ANIMOS = {
    "normal":     Animo("abierto", tono("normal").color),
    "feliz":      Animo("feliz", tono("feliz").color),
    "pensando":   Animo("arriba", tono("pensando").color, "?"),
    "trabajando": Animo("abierto", tono("trabajando").color),
    "listo":      Animo("feliz", tono("listo").color, brazos="arriba"),
    "error":      Animo("x", tono("error").color, "!"),
    "durmiendo":  Animo("cerrado", tono("durmiendo").color, "z"),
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
