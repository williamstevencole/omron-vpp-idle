"""Ficha del robot: qué robot es y dónde están sus articulaciones.

Se muestra al conectar y con /robot. El panel lateral de la pantalla completa
(lateral.py) muestra lo mismo, resumido y en vivo.
"""

from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..paleta import ERROR, color_conexion
from . import articulaciones

ETIQUETAS_POSE = ["X", "Y", "Z", "yaw", "pitch", "roll"]


def _datos(f):
    t = Table.grid(padding=(0, 2))
    t.add_column(style="dim")
    t.add_column()
    modelo = Text(f.modelo, style="bold")
    if f.tipo:
        modelo.append(f"   {f.tipo}, {len(f.juntas)} articulaciones", style="dim")
    t.add_row("Robot", modelo)
    if f.codigo:
        t.add_row("Código", Text(f.codigo))
    t.add_row("Controlador", Text(f.controlador))
    if f.version:
        t.add_row("Software", Text(f.version))
    conexion = Text(f.conexion, style=f"bold {color_conexion(f.conexion)}")   # el color del ● del panel
    if f.direccion:
        conexion.append(f"  {f.direccion}", style="dim")
    t.add_row("Conexión", conexion)
    estado = f.estado + (f"   potencia {f.potencia}" if f.potencia else "")
    t.add_row("Estado", Text(estado))
    t.add_row("Velocidad", Text(f"{f.velocidad:g} %" if f.velocidad is not None else "?"))
    return t


def _tabla_juntas(f):
    t = Table(border_style="cyan", title="Articulaciones", title_style="bold", title_justify="left",
              expand=False, pad_edge=True)
    t.add_column("", style="bold cyan")
    t.add_column("Posición", justify="right")
    t.add_column("Mínimo", justify="right", style="dim")
    t.add_column("Máximo", justify="right", style="dim")
    t.add_column("Qué mueve", style="dim")
    arts = f.articulaciones
    for i, v in enumerate(f.juntas):
        art = arts[i] if i < len(arts) else None
        unidad = articulaciones.unidad(art, "")
        estilo = f"bold {ERROR}" if articulaciones.fuera(art, v) else ""
        t.add_row(f"J{i + 1}", Text(f"{v:10.3f} {unidad:<2}", style=estilo),   # 3 decimales: la ficha es el detalle
                  articulaciones.limite(art.minimo if art else None, unidad),
                  articulaciones.limite(art.maximo if art else None, unidad),
                  art.descripcion if art else "")
    return t


def _tabla_pose(f):
    t = Table(border_style="cyan", title="Posición del efector", title_style="bold", title_justify="left",
              expand=False)
    for e in ETIQUETAS_POSE[:len(f.pose)]:
        t.add_column(e, justify="right")
    t.add_row(*(f"{v:.3f}" for v in f.pose))
    return t


def panel_ficha(f):
    """Un panel de rich con la ficha (backends.base.FichaRobot)."""
    partes = [_datos(f), Text("")]
    if f.juntas:
        partes.append(_tabla_juntas(f))
        arts = f.articulaciones
        if any(a.minimo is not None or a.maximo is not None for a in arts):
            origen = f.origen_limites
            partes.append(Text(f"Límites {origen}." if origen else "Límites de origen desconocido.",
                               style="dim italic"))
    else:
        partes.append(Text("No pude leer las articulaciones.", style="yellow"))
    if f.pose:
        partes += [Text(""), _tabla_pose(f)]
    if f.nota:
        partes.append(Text(f.nota, style="dim italic"))
    borde = "red" if f.conexion == "ROBOT REAL" else "cyan"
    return Panel(Group(*partes), title="[bold]Robot[/]", title_align="left", border_style=borde,
                 expand=False, padding=(0, 1))

