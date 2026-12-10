"""Colores del prompt: resaltado de V+ y barra de estado."""

from prompt_toolkit.styles import Style

ESTILO_PROMPT = Style.from_dict({
    "prompt": "ansicyan bold",
    "cont": "ansibrightblack",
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
})
