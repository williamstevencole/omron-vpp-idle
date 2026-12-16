"""Comandos del robot: /robot, /estado, /alcance, /velocidad, /potencia, /parar y /panico."""

from rich.table import Table
from rich.text import Text

from ...backends import Capacidad
from ..ficha import panel_ficha
from .base import comando

# Más que esto, en el robot real, pide confirmar (la velocidad del monitor multiplica la de los programas)
VELOCIDAD_REAL_SIN_CONFIRMAR = 30


def _requiere_ace(idle, capacidad):
    """El backend si sabe hacer 'capacidad' (solo con ACE), o None con aviso."""
    if capacidad in idle.backend.capacidades:
        return idle.backend
    idle.consola.print("[yellow]No hay conexión con ACE. Usa /conectar (emulador) o /conectar real <IP>.[/]")
    return None


@comando("/robot", "ficha y articulaciones", "/info", grupo="Robot")
def _robot(idle, args):
    b = idle.backend
    if Capacidad.CONTROLADOR in b.capacidades:
        idle.con_espera("Leyendo el robot...", b.refrescar)
    idle.consola.print(panel_ficha(b.ficha()))


@comando("/estado", "potencia, velocidad, posición", grupo="Robot")
def _estado(idle, args):
    b = idle.backend
    if Capacidad.CONTROLADOR not in b.capacidades:
        idle.mostrar(b.ejecutar("STATUS"))
        return
    idle.con_espera("Leyendo estado...", b.refrescar)
    f = b.ficha()
    t = Table.grid(padding=(0, 2))
    t.add_column(style="dim")
    t.add_column()
    t.add_row("Conexión", f"{'REAL' if b.real else 'emulador'} {b.nombre}")
    t.add_row("Robot", f.estado)
    t.add_row("Velocidad", f"{f.velocidad:g}%" if f.velocidad is not None else "?")
    t.add_row("Posición", b.fmt_pose(f.pose) if f.pose else "?")
    idle.consola.print(idle.con_cubo(t, "feliz"))


@comando("/alcance", "¿llega? sin moverse", args="x y z", grupo="Robot")
def _alcance(idle, args):
    b = _requiere_ace(idle, Capacidad.ALCANCE)
    if not b:
        return
    if len(args) not in (3, 6):
        idle.uso("/alcance x y z [yaw pitch roll]")
        return
    motivos = b.alcance(*map(float, args))
    if motivos:
        idle.mostrar_error("NO alcanzable: " + "; ".join(motivos))
    else:
        idle.consola.print(idle.con_cubo("Alcanzable", "feliz", "green"))


@comando("/velocidad", "velocidad del monitor", args="1-100", grupo="Robot")
def _velocidad(idle, args):
    if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= 100:
        idle.uso("/velocidad <1-100>")
        return
    pct = int(args[0])
    if idle.backend.real and pct > VELOCIDAD_REAL_SIN_CONFIRMAR and not idle.confirmar(
            f"¿Poner el ROBOT REAL al {pct}%?", f"más de {VELOCIDAD_REAL_SIN_CONFIRMAR} %"):
        idle.consola.print("[dim]Velocidad sin cambios.[/]")
        return
    idle.backend.poner_velocidad(pct)
    idle.consola.print(f"[green]Velocidad del monitor: {args[0]}%[/]")


@comando("/potencia", "alta potencia", args="on|off", grupo="Robot")
def _potencia(idle, args):
    if not args or args[0].lower() not in ("on", "off"):
        idle.uso("/potencia on|off")
        return
    encender = args[0].lower() == "on"
    texto = idle.backend.poner_potencia(encender)
    idle.consola.print(Text(texto) if texto else f"[green]Potencia {'encendida' if encender else 'apagada'}.[/]")


@comando("/parar", "detener lo que corre", grupo="Movimiento")
def _parar(idle, args):
    b = _requiere_ace(idle, Capacidad.DETENER)
    if b:
        b.detener()
        idle.consola.print("[yellow]ABORT 0: se detiene al terminar el movimiento actual.[/]")


@comando("/panico", "PANIC: parar todo ya", grupo="Programas")
def _panico(idle, args):
    b = _requiere_ace(idle, Capacidad.PANICO)
    if b:
        b.panico()
        idle.mostrar_error("PANIC: robots detenidos (la potencia sigue encendida).")
