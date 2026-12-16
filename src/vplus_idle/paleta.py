"""La paleta de la consola: todos los colores de la pantalla en un solo lugar.

Son los de la maqueta: panel lateral oscuro, franja de Cubo teñida por el ánimo y
chat sobre gris carbón. La usan la pantalla (consola/), el editor (editor/) y Cubo
(mascota/), así que no importa nada de ellos.

Para cambiar un color basta con tocarlo aquí; si algo nuevo necesita un color, que
use uno de estos (o se agrega aquí con nombre), nunca un "#rrggbb" suelto.
"""

from dataclasses import dataclass

# --- Fondos, del más oscuro al más claro --------------------------------------
FONDO_LATERAL = "#17191c"      # panel del robot
FONDO = "#1c1f23"              # salida (chat), jog, editor, placa del panel
FONDO_ENTRADA = "#22262a"      # recuadro del prompt, código y pestaña del editor
FONDO_MENU = "#24282d"         # menú de completado
FONDO_ELEGIDA = "#262a2f"      # fila elegida del jog, chips
FONDO_MENU_ELEGIDA = "#30353b"  # fila elegida del menú de completado
FONDO_LINEA_ERROR = "#3a1f1f"  # línea con error en el editor

# --- Trazos -------------------------------------------------------------------
LINEA = "#2c3036"     # separadores, borde de la placa, barras de desplazamiento
BORDE = "#3a3f46"     # recuadros: prompt, editor, cajita del número del jog
POSTE = "#3a3d42"     # poste de la torre de luces, parte vacía de una barra
REGLA = "#4a4e55"     # reglas de las articulaciones, números de línea del editor

# --- Texto --------------------------------------------------------------------
TEXTO = "#e3e1d6"
SECUNDARIO = "#9a9c94"   # etiquetas, descripciones
TENUE = "#6c6f69"        # pistas, atajos, lo que no está al día

# --- Con significado ----------------------------------------------------------
ACENTO = "#8fb8e8"   # instrucciones de V+, "pensando", la opción elegida del selector
AVISO = "#f2b300"    # ámbar: lo que se mueve o se eligió, datos viejos, sin guardar
ERROR = "#ef6a5e"
OK = "#6cc070"
NUMERO = "#e8c27a"   # números en el chat y en el código (más suave que AVISO)
CADENA = "#a9c99a"   # textos entre comillas en el código
DECLARACION = "#c3b4e8"   # .PROGRAM / .END

# --- Robot real ---------------------------------------------------------------
FONDO_REAL = "#8f1f19"   # la franja "Robot real" del panel
TEXTO_REAL = "#ffffff"

# --- Cubo ---------------------------------------------------------------------
CUBO_CUERPO = "#c9d1e0"        # metal claro
CUBO_SOMBRA = "#7d8799"        # antena, piernas y pinza
CUBO_PANTALLA = "#141821"      # fondo de la cara
CUBO_LED_APAGADO = "#3a4150"

# --- Conexión: el ● del panel y la luz de la antena de Cubo -------------------
CONEXION = {
    "sim": "#5f9ee0",       # azul: simulador local
    "emulador": "#b48ae6",  # violeta: emulador de ACE
    "real": ERROR,          # rojo: controlador real, cuidado
    "nada": TENUE,          # gris: sin conexión
}
# FichaRobot.conexion -> clave de CONEXION
_CLAVE_CONEXION = {"Simulador": "sim", "Emulador de ACE": "emulador", "ROBOT REAL": "real"}


def color_conexion(conexion, otro=SECUNDARIO):
    """El color de una conexión, por su clave ("sim") o por FichaRobot.conexion
    ("Emulador de ACE"); 'otro' si no se conoce."""
    return CONEXION.get(_CLAVE_CONEXION.get(conexion, conexion), otro)


# --- Ánimo: la franja de Cubo, la torre de luces y los ojos de Cubo -----------
@dataclass(frozen=True)
class Tono:
    color: str      # titular, luz encendida y ojos de Cubo
    banda: str      # fondo de la franja
    apagado: str    # luz apagada y línea inferior de la franja


TONOS = {
    "error":      Tono(ERROR, "#2a1f20", "#43282a"),
    "trabajando": Tono(AVISO, "#26241c", "#433a1c"),
    "listo":      Tono(OK, "#1d2620", "#243828"),
    "pensando":   Tono(ACENTO, "#1d222a", "#263142"),
    "normal":     Tono(TEXTO, "#202327", LINEA),
    "durmiendo":  Tono("#7f93b8", "#1b1e23", LINEA),
}
# Ánimos de Cubo que la franja muestra con el tono de otro
TONO_DE_ANIMO = {"feliz": "listo"}


def tono(animo):
    """El Tono de un ánimo de Cubo (uno desconocido: el de "normal")."""
    return TONOS.get(TONO_DE_ANIMO.get(animo, animo), TONOS["normal"])


# --- Sintaxis de V+: el prompt y el editor -------------------------------------
SINTAXIS = {
    "pygments": TEXTO,
    "pygments.keyword": f"{ACENTO} bold",
    "pygments.keyword.reserved": f"{ACENTO} bold",
    "pygments.keyword.declaration": f"{DECLARACION} bold",
    "pygments.name.builtin": ACENTO,
    "pygments.name.constant": TEXTO,
    "pygments.name.variable": TEXTO,
    "pygments.name.decorator": TEXTO,
    "pygments.number": NUMERO,
    "pygments.string": CADENA,
    "pygments.comment": f"{TENUE} italic",
    "pygments.operator": TEXTO,
    "pygments.punctuation": TEXTO,
}
