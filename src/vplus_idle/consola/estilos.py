"""Colores del prompt (resaltado de V+, menú de completado) y de la pantalla completa."""

from prompt_toolkit.styles import Style

ESTILO_PROMPT = Style.from_dict({
    "prompt": "bold #e3e1d6",
    "cont": "#9a9c94",
    "bottom-toolbar": "bg:#1f2430 #c8c8c8",
    "pygments.keyword": "ansimagenta bold",
    "pygments.keyword.reserved": "ansiblue bold",
    "pygments.keyword.declaration": "ansiyellow bold",
    "pygments.name.builtin": "ansicyan",
    "pygments.name.constant": "ansigreen",
    "pygments.name.decorator": "ansiyellow",
    "pygments.number": "ansibrightyellow",
    "pygments.string": "ansigreen",
    "pygments.comment": "ansibrightblack italic",

    # Menú de completado: comando en negrita, argumentos en gris oscuro, descripción en
    # gris; la fila elegida con un fondo un poco más claro.
    "completion-menu": "bg:#24282d #e3e1d6",
    "completion-menu.completion": "bg:#24282d #e3e1d6",
    "completion-menu.completion.current": "bg:#30353b #e3e1d6 bold",
    "completion-menu.meta.completion": "bg:#24282d #9a9c94",
    "completion-menu.meta.completion.current": "bg:#30353b #9a9c94",
    "completion-menu.multi-column-meta": "bg:#24282d #9a9c94",
    "completion-cmd": "bold #e3e1d6",
    "completion-args": "#6c6f69 nobold",
    "completion-desc": "#9a9c94",
    "scrollbar.background": "bg:#2c3036",
    "scrollbar.button": "bg:#6c6f69",
})

# Pantalla completa (pantalla.py). La franja de arriba pone su propio fondo (banda.py).
ESTILO_PANTALLA = Style.from_dict({
    "izquierda": "bg:#1c1f23 #e3e1d6",
    "lateral": "bg:#17191c #e3e1d6",
    "separador": "bg:#17191c #2c3036",
    "entrada": "bg:#22262a",
    "marco": "bg:#1c1f23 #3a3f46",
    "marco.activo": "bg:#1c1f23 #6c6f69",
    "pista-prompt": "#6c6f69",
    "atajos": "#6c6f69",
})
