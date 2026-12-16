"""Estilos del prompt (resaltado de V+, menú de completado) y de la pantalla completa.

Los colores salen de vplus_idle/paleta.py.
"""

from prompt_toolkit.styles import Style

from ..paleta import (BORDE, FONDO, FONDO_ENTRADA, FONDO_LATERAL, FONDO_MENU, FONDO_MENU_ELEGIDA, LINEA,
                      SECUNDARIO, SINTAXIS, TENUE, TEXTO)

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
