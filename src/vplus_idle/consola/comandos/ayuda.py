"""Comandos de la consola misma: /ayuda (armada con el registro) y /limpiar."""

from rich.console import Group
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from ...paleta import ACENTO, SECUNDARIO, TENUE, TEXTO
from .base import GRUPOS, comando, entradas


@comando("/ayuda", "todos los comandos", "/help", "/?")
def _ayuda(idle, args):
    idle.consola.print(panel_ayuda(idle.consola.width))


# Colores de /ayuda (los del panel lateral): comando claro, argumentos grises, descripción atenuada
_CMD, _ARGS, _DESC, _VPLUS = TEXTO, TENUE, SECUNDARIO, f"bold {ACENTO}"
_SANGRIA, _ENTRE_COLUMNAS = 2, 4


def panel_ayuda(ancho: int):
    """Los comandos agrupados por tema, en dos columnas si caben (si no, en una)."""
    por_grupo: dict = {}
    for e in entradas():
        if " " not in e.nombre:          # las variantes (/conectar real) van en el menú, no aquí
            por_grupo.setdefault(e.grupo, []).append(e)
    orden = [g for g in GRUPOS if g in por_grupo] + [g for g in por_grupo if g not in GRUPOS]

    def medidas(grupos):
        """(ancho de "comando args" + 2, ancho total de la línea más larga)."""
        lista = [e for g in grupos for e in por_grupo[g]]
        uso = max(len(e.nombre) + (len(e.args) + 1 if e.args else 0) for e in lista) + 2
        return uso, max(uso + len(e.descripcion) for e in lista)

    def bloque(grupo, uso):
        lineas = [Text(grupo, style="bold")]
        for e in por_grupo[grupo]:
            linea = Text.assemble((e.nombre, _CMD), (" " + e.args if e.args else "", _ARGS))
            linea.pad_right(uso - len(linea))
            linea.append(e.descripcion, style=_DESC)
            lineas.append(linea)
        return Group(*lineas, Text(""))     # una línea en blanco entre grupos

    columnas = [orden[0::2], orden[1::2]]
    dos = len(orden) > 1
    (uso_i, total_i), (uso_d, total_d) = medidas(columnas[0]), medidas(columnas[1] or columnas[0])
    dos = dos and ancho >= _SANGRIA + total_i + _ENTRE_COLUMNAS + total_d
    t = Table.grid(padding=(0, _ENTRE_COLUMNAS, 0, 0), pad_edge=False)
    if dos:
        t.add_column(min_width=total_i)
        t.add_column()
        for k, g in enumerate(columnas[0]):
            der = columnas[1][k] if k < len(columnas[1]) else None
            t.add_row(bloque(g, uso_i), bloque(der, uso_d) if der else "")
    else:
        uso, _ = medidas(orden)
        t.add_column()
        for g in orden:
            t.add_row(bloque(g, uso))

    vplus = Text("Todo lo que no empieza con / es V+ y va al robot:  ", style=_DESC)
    for palabra, resto in (("WHERE", ""), ("MOVE", " pick"), ("EXECUTE", " programa")):
        vplus.append(palabra, style=_VPLUS)
        vplus.append(resto + "   ", style=_DESC)
    vplus.rstrip()
    return Padding(Group(t, vplus), (0, 0, 0, _SANGRIA))


@comando("/limpiar", "limpia la pantalla", "/clear")
def _limpiar(idle, args):
    idle.consola.clear()
