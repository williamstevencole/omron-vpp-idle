"""Cómo se ve el editor: colores, margen con números, pestaña, recuadro, barra de estado y atajos.

Solo dibuja: lee el estado del Editor (titulo, destino, errores, mensaje...) y no lo cambia.
Los colores salen de vplus_idle/paleta.py (la sintaxis es la misma del prompt). Las
clases del editor empiezan con "ed-" para no pisar las de la pantalla cuando el editor
se abre dentro de ella.

    ╭────────╮
    │ pick ● │  ACE · módulo pick
    ├────────┴──────────────────────╮
    │   1  .PROGRAM pick()          │
    │ ● 8      APPRO alimentador 50 │   la línea con error, en rojo
    │ línea 8, col 22   ● sin guardar   Error de sintaxis...   (teñida según el mensaje)
    ╰───────────────────────────────╯
     Ctrl+S guardar   Ctrl+Q salir ...
"""

from prompt_toolkit.formatted_text.utils import fragment_list_width, split_lines
from prompt_toolkit.layout import Float, FloatContainer, HSplit, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl, UIContent, UIControl
from prompt_toolkit.layout.margins import Margin
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.layout.processors import Processor, Transformation
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth

from ..paleta import (AVISO, BORDE, ERROR, FONDO, FONDO_ENTRADA, FONDO_LINEA_ERROR, OK, REGLA, SECUNDARIO,
                      SINTAXIS, TENUE, TEXTO, TONOS)

MARGEN_IZQ, MARGEN_DER, MARGEN_ARRIBA = 2, 2, 1   # aire alrededor, como el chat

ATAJOS = [
    ("Ctrl+S", "guardar"),
    ("Ctrl+Q", "salir"),
    ("Ctrl+Z", "deshacer"),
    ("Ctrl+Y", "rehacer"),
    ("Ctrl+E", "ir al error"),
    ("Tab", "completar o sangría"),
]

# El fondo de la barra de estado se tiñe según el mensaje (como la franja de Cubo)
_BANDAS = {"barra": TONOS["normal"].banda, "barra.aviso": TONOS["trabajando"].banda,
           "barra.error": TONOS["error"].banda, "barra.ok": TONOS["listo"].banda}

ESTILO_EDITOR = Style.from_dict({
    "ed": f"bg:{FONDO} {TEXTO}",
    "ed-codigo": f"bg:{FONDO_ENTRADA} {TEXTO}",
    "ed-borde": f"bg:{FONDO} {BORDE}",
    "ed-pestana": f"bg:{FONDO_ENTRADA} {TEXTO} bold",
    "ed-pestana.cambios": AVISO,
    "ed-destino": f"bg:{FONDO} {TENUE}",
    "ed-numero": f"bg:{FONDO_ENTRADA} {REGLA}",
    "ed-margen": f"bg:{FONDO_ENTRADA}",
    # La línea con error: fondo rojo oscuro, número en rojo y un ● en el margen
    "ed-linea-error": f"bg:{FONDO_LINEA_ERROR}",
    "ed-numero-error": f"bg:{FONDO_LINEA_ERROR} {ERROR}",
    "ed-marca": f"bg:{FONDO_LINEA_ERROR} {ERROR}",
    "scrollbar.background": f"bg:{FONDO_ENTRADA}",
    "scrollbar.button": f"bg:{BORDE}",
    # Sintaxis de V+ (la misma del prompt)
    **SINTAXIS,
    # Barra de estado
    **{f"ed-banda-{clase}": f"bg:{banda} {TEXTO}" for clase, banda in _BANDAS.items()},
    "ed-barra": SECUNDARIO,
    "ed-barra.posicion": TEXTO,
    "ed-barra.sin-guardar": AVISO,
    "ed-barra.guardado": OK,
    "ed-barra.sin-cambios": TENUE,
    "ed-barra.aviso": f"{AVISO} bold",
    "ed-barra.error": f"{ERROR} bold",
    "ed-barra.ok": f"{OK} bold",
    # Pie con atajos: sin fondo de barra
    "ed-atajos": f"bg:{FONDO} {TENUE}",
    "ed-atajos.tecla": f"{TEXTO} bold",
})


class MarcarErrores(Processor):
    """Pinta de rojo oscuro, hasta el borde, las líneas que el controlador marcó con error."""

    def __init__(self, editor):
        self.editor = editor

    def apply_transformation(self, ti):
        if ti.lineno + 1 not in self.editor.errores:
            return Transformation(ti.fragments)
        fragmentos = [("class:ed-linea-error " + estilo, texto, *resto) for estilo, texto, *resto in ti.fragments]
        ancho = fragment_list_width(fragmentos)
        # BufferControl agrega un espacio al final de cada línea (para el cursor): se deja
        # lugar para él, o la línea saltaría a una segunda fila
        relleno = (-(ancho + 1)) % ti.width if ti.width else 0
        if relleno:  # espacios al final: no cambian la posición de ningún carácter
            fragmentos.append(("class:ed-linea-error", " " * relleno))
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
                resultado.append(("class:ed-marca" if error else "class:ed-margen", " " * width))
            elif lineno + 1 in self.editor.errores:
                resultado += [("class:ed-marca", " ●"),
                              ("class:ed-numero-error", f"{lineno + 1:>{ancho_numero}}  ")]
            else:
                resultado += [("class:ed-margen", "  "),
                              ("class:ed-numero", f"{lineno + 1:>{ancho_numero}}  ")]
            resultado.append(("", "\n"))
            anterior = lineno
        return resultado


# -- partes ------------------------------------------------------------------
def pestana(editor):
    """La pestaña con el nombre del programa y un ● ámbar si hay cambios (mismo ancho sin él)."""
    return [("class:ed-pestana", f" {editor.titulo} "),
            ("class:ed-pestana.cambios", "●") if editor.modificado else ("class:ed-pestana", " "),
            ("class:ed-pestana", " ")]


def ancho_pestana(editor):
    return get_cwidth(editor.titulo) + 4


def destino(editor):
    """Al lado de la pestaña, atenuado: adónde va lo que se guarda."""
    return [("class:ed-destino", f"  {editor.destino}")] if editor.destino else []


def estilo_barra(editor):
    return f"class:ed-banda-{editor.estilo_mensaje}"


def barra(editor):
    """línea 8, col 22   ● sin guardar   <mensaje>"""
    doc = editor.texto.document
    partes = [("class:ed-barra.posicion", f" línea {doc.cursor_position_row + 1}, col {doc.cursor_position_col + 1}")]
    if editor.modificado:
        partes.append(("class:ed-barra.sin-guardar", "   ● sin guardar"))
    elif editor.guardado_alguna_vez:
        partes.append(("class:ed-barra.guardado", "   ✓ guardado"))
    else:
        partes.append(("class:ed-barra.sin-cambios", "   sin cambios"))
    if editor.mensaje:
        partes.append((f"class:ed-{editor.estilo_mensaje}", f"   {editor.mensaje}"))
    return partes


def atajos(ancho=None):
    """Los atajos en una línea; si no caben en ancho, siguen en la de abajo (sin cortar ninguno)."""
    partes, usado = [], 0
    for i, (tecla, accion) in enumerate(ATAJOS):
        separador = "   " if i else " "
        largo = get_cwidth(f"{tecla} {accion}")
        if i and ancho and usado + len(separador) + largo > ancho:
            separador, usado = "\n ", 0
        usado += get_cwidth(separador.lstrip("\n")) + largo
        partes += [("class:ed-atajos", separador), ("class:ed-atajos.tecla", tecla),
                   ("class:ed-atajos", f" {accion}")]
    return partes


class _ControlAtajos(UIControl):
    """Los atajos acomodados al ancho que les toca."""

    @staticmethod
    def _lineas(width):
        return list(split_lines(atajos(width)))

    def preferred_height(self, width, max_available_height, wrap_lines, get_line_prefix):
        return len(self._lineas(width))

    def create_content(self, width, height):
        lineas = self._lineas(width)
        return UIContent(get_line=lambda i: lineas[i], line_count=len(lineas))


# -- el conjunto -------------------------------------------------------------------
def disposicion(editor):
    """Pestaña, recuadro con el código y la barra de estado pegada abajo, y los atajos.
    El código crece para llenar el alto; el menú de completado flota junto al cursor."""
    borde = "class:ed-borde"
    ancho = ancho_pestana(editor)

    def trazo(c, width=1):
        return Window(width=width, height=1, char=c, style=borde)

    def tira():   # una línea horizontal que llena el ancho que sobre
        return Window(height=1, char="─", style=borde)

    def lado():
        return Window(width=1, char="│", style=borde)

    columna = HSplit([
        Window(height=MARGEN_ARRIBA),
        VSplit([trazo("╭"), trazo("─", ancho), trazo("╮"), Window(height=1)]),
        VSplit([trazo("│"), Window(FormattedTextControl(lambda: pestana(editor)), width=ancho, height=1),
                trazo("│"), Window(FormattedTextControl(lambda: destino(editor)), height=1)]),
        VSplit([trazo("├"), trazo("─", ancho), trazo("┴"), tira(), trazo("╮")]),
        VSplit([lado(), editor.texto, lado()]),
        VSplit([trazo("│"), Window(FormattedTextControl(lambda: barra(editor)), height=1,
                                   style=lambda: estilo_barra(editor)), trazo("│")]),
        VSplit([trazo("╰"), tira(), trazo("╯")]),
        Window(_ControlAtajos(), dont_extend_height=True),
    ])
    return FloatContainer(
        content=VSplit([Window(width=MARGEN_IZQ), columna, Window(width=MARGEN_DER)]),
        floats=[Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=8))],
        style="class:ed",
    )
