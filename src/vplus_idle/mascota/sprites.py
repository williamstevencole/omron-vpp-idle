"""Datos del dibujo de Cubo: paleta, ojos, ánimos, brazos y pinza.

Para cambiar cómo se ve Cubo (o agregar un ánimo) basta con tocar este archivo.
"""

from dataclasses import dataclass

# --- Paleta -----------------------------------------------------------------
CUERPO = "#c9d1e0"     # metal claro
SOMBRA = "#7d8799"     # antena, piernas y pinza
PANTALLA = "#141821"   # fondo de la cara
LED_APAGADO = "#3a4150"

LED_CONEXION = {            # los mismos que el ● del panel del robot (lateral.py)
    "sim": "#5f9ee0",       # azul: simulador local
    "emulador": "#b48ae6",  # violeta: emulador de ACE
    "real": "#ef6a5e",      # rojo: controlador real, cuidado
    "nada": "#6c6f69",      # gris: sin conexión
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
