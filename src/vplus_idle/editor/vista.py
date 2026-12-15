"""Cómo se ve el editor: colores, margen con números, pestaña, barra de estado y atajos.

Solo dibuja: lee el estado del Editor (titulo, destino, errores, mensaje...) y no lo cambia.
Los colores de la sintaxis se definen aquí, no en consola/estilos.py, para que el
editor tenga su propio aspecto sin tocar el del prompt.
"""

from prompt_toolkit.formatted_text import HTML, to_formatted_text
from prompt_toolkit.formatted_text.utils import fragment_list_width
from prompt_toolkit.layout.margins import Margin
from prompt_toolkit.layout.processors import Processor, Transformation
from prompt_toolkit.styles import Style

FONDO = "#1c1f23"          # la pantalla
FONDO_CODIGO = "#22262a"   # el área de código y la pestaña
TEXTO = "#e3e1d6"
ATENUADO = "#6c6f69"
AMBAR, ROJO, VERDE = "#f2b300", "#ef6a5e", "#6cc070"

ATAJOS = [
    ("Ctrl+S", "guardar"),
    ("Ctrl+Q", "salir"),
    ("Ctrl+Z", "deshacer"),
    ("Ctrl+Y", "rehacer"),
    ("Ctrl+E", "ir al error"),
    ("Tab", "completar o sangría"),
]

# El fondo de la barra de estado se tiñe según el mensaje (como la banda del cubo)
_BANDAS = {"barra": "#202327", "barra.aviso": "#2c2618", "barra.error": "#2a1f20", "barra.ok": "#1d2620"}

ESTILO_EDITOR = Style.from_dict({
    "editor": f"bg:{FONDO} {TEXTO}",
    "editor.codigo": f"bg:{FONDO_CODIGO} {TEXTO}",
    "editor.pestana": f"bg:{FONDO_CODIGO} {TEXTO} bold",
    "editor.pestana.cambios": f"bg:{FONDO_CODIGO} {AMBAR} bold",
    "editor.destino": ATENUADO,
    "editor.numero": f"bg:{FONDO_CODIGO} #4a4e55",
    "editor.margen": f"bg:{FONDO_CODIGO}",
    # La línea con error: fondo rojo oscuro, número en rojo y un ● en el margen
    "linea-error": "bg:#3a1f1f",
    "editor.numero-error": f"bg:#3a1f1f {ROJO}",
    "editor.marca": f"bg:#3a1f1f {ROJO}",
    "scrollbar.background": f"bg:{FONDO_CODIGO}",
    "scrollbar.button": "bg:#3a3f46",
    # Sintaxis de V+
    "pygments": TEXTO,
    "pygments.keyword": "#8fb8e8 bold",
    "pygments.keyword.reserved": "#8fb8e8 bold",
    "pygments.keyword.declaration": "#c3b4e8 bold",   # .PROGRAM / .END
    "pygments.name.builtin": "#8fb8e8",
    "pygments.name.constant": TEXTO,
    "pygments.name.variable": TEXTO,
    "pygments.name.decorator": TEXTO,
    "pygments.number": "#e8c27a",
    "pygments.string": "#a9c99a",
    "pygments.comment": f"{ATENUADO} italic",
    "pygments.operator": TEXTO,
    "pygments.punctuation": TEXTO,
    # Barra de estado
    **{f"banda-{clase}": f"bg:{banda} {TEXTO}" for clase, banda in _BANDAS.items()},
    "barra": "#9a9c94",
    "barra.posicion": TEXTO,
    "barra.sin-guardar": AMBAR,
    "barra.guardado": VERDE,
    "barra.sin-cambios": ATENUADO,
    "barra.aviso": f"{AMBAR} bold",
    "barra.error": f"{ROJO} bold",
    "barra.ok": f"{VERDE} bold",
    # Pie con atajos: sin fondo de barra
    "atajos": ATENUADO,
    "atajos.tecla": f"{TEXTO} bold",
})


class MarcarErrores(Processor):
    """Pinta de rojo oscuro, hasta el borde, las líneas que el controlador marcó con error."""

    def __init__(self, editor):
        self.editor = editor

    def apply_transformation(self, ti):
        if ti.lineno + 1 not in self.editor.errores:
            return Transformation(ti.fragments)
        fragmentos = [("class:linea-error " + estilo, texto, *resto) for estilo, texto, *resto in ti.fragments]
        ancho = fragment_list_width(fragmentos)
        # BufferControl agrega un espacio al final de cada línea (para el cursor): se deja
        # lugar para él, o la línea saltaría a una segunda fila
        relleno = (-(ancho + 1)) % ti.width if ti.width else 0
        if relleno:  # espacios al final: no cambian la posición de ningún carácter
            fragmentos.append(("class:linea-error", " " * relleno))
        return Transformation(fragmentos)


class MargenConErrores(Margin):
    """Números de línea atenuados; la línea con error lleva un ● rojo y su número en rojo."""

    def __init__(self, editor):
        self.editor = editor

    def get_width(self, get_ui_content):
        return 2 + max(3, len(str(get_ui_content().line_count))) + 2   # "● " + número + "  "

    def create_margin(self, info, width, height):
        ancho_numero = width - 4
        resultado, anterior = [], None
        for lineno in info.displayed_lines:
            if lineno == anterior:  # continuación de una línea larga
                error = lineno + 1 in self.editor.errores
                resultado.append(("class:editor.marca" if error else "class:editor.margen", " " * width))
            elif lineno + 1 in self.editor.errores:
                resultado += [("class:editor.marca", " ●"),
                              ("class:editor.numero-error", f"{lineno + 1:>{ancho_numero}}  ")]
            else:
                resultado += [("class:editor.margen", "  "),
                              ("class:editor.numero", f"{lineno + 1:>{ancho_numero}}  ")]
            resultado.append(("", "\n"))
            anterior = lineno
        return resultado


def pestana(editor):
    """La pestaña con el nombre del programa (● ámbar si hay cambios) y, atenuado, el destino."""
    partes = [("class:editor.pestana", f" {editor.titulo}")]
    partes.append(("class:editor.pestana.cambios", " ● ") if editor.modificado else ("class:editor.pestana", "   "))
    if editor.destino:
        partes.append(("class:editor.destino", f"  {editor.destino}"))
    return partes


def estilo_barra(editor):
    return f"class:banda-{editor.estilo_mensaje}"


def barra(editor):
    """línea 8, col 22   ● sin guardar   <mensaje>  (con el cubo mini delante si hay)."""
    doc = editor.texto.document
    partes = []
    if editor.cubo is not None:
        partes += to_formatted_text(HTML(" " + editor.cubo.mini()))
    partes.append(("class:barra.posicion", f"  línea {doc.cursor_position_row + 1}, col {doc.cursor_position_col + 1}"))
    if editor.modificado:
        partes.append(("class:barra.sin-guardar", "   ● sin guardar"))
    elif editor.guardado_alguna_vez:
        partes.append(("class:barra.guardado", "   ✓ guardado"))
    else:
        partes.append(("class:barra.sin-cambios", "   sin cambios"))
    if editor.mensaje:
        partes.append((f"class:{editor.estilo_mensaje}", f"   {editor.mensaje}"))
    return partes


def atajos():
    partes = []
    for i, (tecla, accion) in enumerate(ATAJOS):
        partes += [("class:atajos", "   " if i else " "), ("class:atajos.tecla", tecla), ("class:atajos", f" {accion}")]
    return partes
