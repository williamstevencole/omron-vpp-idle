"""Estilos del prompt (resaltado de V+, menú de completado), de la pantalla completa y del jog.

Los colores salen de vplus_idle/paleta.py.
"""

from prompt_toolkit.styles import Style

from ..paleta import (AVISO, BORDE, ERROR, FONDO, FONDO_ELEGIDA, FONDO_ENTRADA, FONDO_LATERAL, FONDO_MENU,
                      FONDO_MENU_ELEGIDA, LINEA, OK, REGLA, SECUNDARIO, SINTAXIS, TENUE, TEXTO)

ESTILO_PROMPT = Style.from_dict({
    "prompt": f"bold {TEXTO}",
    "cont": SECUNDARIO,
    **SINTAXIS,

    # Menú de completado: comando en negrita, argumentos en gris oscuro, descripción en
    # gris; la fila elegida con un fondo un poco más claro.
    "completion-menu": f"bg:{FONDO_MENU} {TEXTO}",
    "completion-menu.completion": f"bg:{FONDO_MENU} {TEXTO}",
    "completion-menu.completion.current": f"bg:{FONDO_MENU_ELEGIDA} {TEXTO} bold",
    "completion-menu.meta.completion": f"bg:{FONDO_MENU} {SECUNDARIO}",
    "completion-menu.meta.completion.current": f"bg:{FONDO_MENU_ELEGIDA} {SECUNDARIO}",
    "completion-menu.multi-column-meta": f"bg:{FONDO_MENU} {SECUNDARIO}",
    "completion-cmd": f"bold {TEXTO}",
    "completion-args": f"{TENUE} nobold",
    "completion-desc": SECUNDARIO,
    "scrollbar.background": f"bg:{LINEA}",
    "scrollbar.button": f"bg:{TENUE}",
})

# Pantalla completa (pantalla.py). La franja de arriba pone su propio fondo (banda.py).
ESTILO_PANTALLA = Style.from_dict({
    "izquierda": f"bg:{FONDO} {TEXTO}",
    "lateral": f"bg:{FONDO_LATERAL} {TEXTO}",
    "separador": f"bg:{FONDO_LATERAL} {LINEA}",
    "entrada": f"bg:{FONDO_ENTRADA}",
    "marco": f"bg:{FONDO} {BORDE}",
    "marco.activo": f"bg:{FONDO} {TENUE}",
    "pista-prompt": TENUE,
    "atajos": TENUE,
})

# Jog (jog/). Las clases llevan el prefijo jog- para no pisar las de la pantalla, que suma este
# estilo al suyo mientras el jog está abierto.
ESTILO_JOG = Style.from_dict({
    "jog-area": f"bg:{FONDO} {TEXTO}",       # el fondo de toda el área
    "jog-texto": TEXTO,
    "jog-eje": SECUNDARIO,                       # descripción de la articulación
    "jog-valor": f"bold {TEXTO}",
    "jog-nombre": f"bold {TEXTO}",
    "jog-tecla": f"bold {TEXTO}",             # pie: la tecla
    "jog-ayuda": SECUNDARIO,                     # la explicación bajo el estado
    "jog-ayuda-pie": TENUE,                   # pie: qué hace la tecla
    "jog-selector": TENUE,                    # la tecla de cada selector (Tab, M, +/-)
    "jog-opcion": SECUNDARIO,
    "jog-chip": f"bg:{FONDO_ELEGIDA} {SECUNDARIO}",
    "jog-opcion-elegida": f"bg:{TEXTO} {FONDO} bold",
    "jog-nivel-elegido": f"bg:{AVISO} {FONDO} bold",
    "jog-caja": BORDE,                        # el borde de la cajita del número
    "jog-caja-elegida": AVISO,
    "jog-numero": f"{SECUNDARIO} bold",
    "jog-numero-elegido": f"{AVISO} bold",
    "jog-caja-llena": f"bg:{BORDE} {SECUNDARIO} bold",       # cajita en una línea (poco alto)
    "jog-caja-llena-elegida": f"bg:{AVISO} {FONDO} bold",
    "jog-fila": f"bg:{FONDO_ELEGIDA}",                     # fondo de la fila elegida
    "jog-acento": f"{AVISO} bold",                         # la barra a la izquierda de la elegida
    "jog-valor-elegido": f"{AVISO} bold",
    "jog-regla": REGLA,
    "jog-limite": TENUE,
    "jog-aguja": f"{TEXTO} bold",
    "jog-aguja-elegida": f"{AVISO} bold",
    "jog-fuera": f"{ERROR} bold",                          # valor y aguja fuera de los límites
    "jog-estado": f"{AVISO} bold",                         # ▲ ↑  ▼ ↓
    "jog-separador": LINEA,
    "jog-ok": OK,
    "jog-error": f"{ERROR} bold",
    "jog-moviendo": f"{AVISO} bold",
})
