"""Comandos / para trabajar con el robot: posiciones guardadas, jog y programas en
segundo plano. Se registran en comandos.COMANDOS al importarse (ver comandos.py).

Funcionan con el simulador y con ACE (backends.base.ConPosiciones).
"""

from rich.markup import escape
from rich.table import Table
from rich.text import Text

from omron_ace.posiciones import es_nombre_valido

from ..backends import BackendAce
from . import ejecucion
from .comandos import comando
from .jog import Jog

APROXIMACION_MM = 50   # /ir: altura de aproximación por defecto


def _con_posiciones(idle):
    b = idle.backend
    if hasattr(b, "posiciones"):
        return b
    idle.mostrar_error("Este backend no maneja posiciones.")
    return None


def _nombre(idle, args, uso):
    if not args or not es_nombre_valido(args[0]):
        idle.uso(uso)
        if args:
            idle.consola.print("[dim]El nombre empieza con letra y lleva letras, números, '.' o '_' "
                               "(hasta 15).[/]")
        return None
    return args[0].lower()


def _numeros(textos):
    try:
        return [float(t) for t in textos]
    except ValueError:
        return None


def _ejecutar(idle, linea):
    """Manda una instrucción como si se hubiera escrito, con la animación de Cubo."""
    r = ejecucion.ejecutar(idle, linea)
    idle.mostrar(r, linea)
    return r.ok


# ---------------------------------------------------------------------------
# Posiciones guardadas
# ---------------------------------------------------------------------------
@comando("/puntos", "Posiciones guardadas en el controlador, y si son alcanzables", "/posiciones")
def _puntos(idle, args):
    b = _con_posiciones(idle)
    if not b:
        return
    posiciones = idle.con_espera("Leyendo las posiciones...", b.posiciones)
    if not posiciones:
        idle.consola.print("[dim]No hay posiciones guardadas. Guarda la actual con /aqui <nombre>.[/]")
        return
    t = Table(title="Posiciones guardadas", border_style="cyan", min_width=30)
    t.add_column("Nombre", style="bold")
    for eje in ("X", "Y", "Z", "yaw", "pitch", "roll"):
        t.add_column(eje, justify="right")
    t.add_column("Alcanzable")
    for p in posiciones:
        if p.precision:   # punto de precisión: valores articulares
            t.add_row(p.nombre, *[f"{v:.2f}" for v in p.valores[:6]],
                      *[""] * (6 - min(len(p.valores), 6)), Text("articular", style="dim"))
            continue
        try:
            motivos = b.alcance_de(p.nombre)
        except Exception as e:  # noqa: BLE001
            motivos = [str(e)]
        if motivos is None:
            alcance = Text("?", style="dim")
        elif motivos:
            alcance = Text("✗ " + "; ".join(motivos), style="red")
        else:
            alcance = Text("✓", style="green")
        t.add_row(p.nombre, *[f"{v:.3f}" for v in p.valores[:6]], alcance)
    idle.consola.print(t)
    idle.consola.print("[dim]/ir <nombre> va a una posición · /aqui <nombre> guarda la actual · "
                       "/punto <nombre> x y z la define sin moverse[/]")


@comando("/aqui", "Guarda la posición actual con un nombre (HERE)   /aqui <nombre>")
def _aqui(idle, args):
    b = _con_posiciones(idle)
    nombre = b and _nombre(idle, args, "/aqui <nombre>")
    if not nombre:
        return
    b.guardar_posicion(nombre)
    pose = getattr(b, "pose", None)
    idle.consola.print(idle.con_cubo(f"{nombre} guardada" + (f": {b.fmt_pose(pose)}" if pose else ""),
                                     "listo", "green"))


@comando("/punto", "Define una posición sin mover el robot   /punto <nombre> x y z [yaw pitch roll]")
def _punto(idle, args):
    b = _con_posiciones(idle)
    nombre = b and _nombre(idle, args, "/punto <nombre> x y z [yaw pitch roll]")
    if not nombre:
        return
    valores = _numeros(args[1:])
    if valores is None or len(valores) not in (3, 6):
        idle.uso("/punto <nombre> x y z [yaw pitch roll]")
        return
    if len(valores) == 3:
        valores += [0.0, 180.0, 180.0]
    b.definir_posicion(nombre, valores)
    motivos = b.alcance_de(nombre)
    if motivos:
        idle.consola.print(idle.con_cubo(f"{nombre} definida, pero NO es alcanzable: {'; '.join(motivos)}",
                                         "pensando", "yellow"))
    else:
        idle.consola.print(idle.con_cubo(f"{nombre} definida", "listo", "green"))


@comando("/ir", "Va a una posición guardada: se acerca por arriba y baja recto   /ir <nombre> [mm]")
def _ir(idle, args):
    b = _con_posiciones(idle)
    nombre = b and _nombre(idle, args, "/ir <nombre> [mm de aproximación]")
    if not nombre:
        return
    mm = _numeros(args[1:2]) if len(args) > 1 else [APROXIMACION_MM]
    if not mm or mm[0] < 0:
        idle.uso("/ir <nombre> [mm de aproximación]")
        return
    motivos = b.alcance_de(nombre)
    if motivos:
        idle.mostrar_error(f"{nombre} no es alcanzable: {'; '.join(motivos)}. No me muevo.")
        return
    # APPRO: articular hasta quedar mm por encima; MOVES: baja en línea recta
    pasos = ([f"DO APPRO {nombre}, {mm[0]:g}"] if mm[0] else []) + [f"DO MOVES {nombre}"]
    for linea in pasos:
        if not _ejecutar(idle, linea):
            return
    idle.consola.print(f"[dim]En {nombre}. Para alejarte: /subir {mm[0]:g}[/]")


@comando("/subir", "Se aleja recto de la posición actual (DEPARTS)   /subir [mm]")
def _subir(idle, args):
    mm = _numeros(args[:1]) if args else [APROXIMACION_MM]
    if not mm:
        idle.uso("/subir [mm]")
        return
    _ejecutar(idle, f"DO DEPARTS {mm[0]:g}")


# ---------------------------------------------------------------------------
# Jog
# ---------------------------------------------------------------------------
@comando("/jog", "Mueve el robot con el teclado, articulación por articulación (o en X Y Z)")
def _jog(idle, args):
    b = _con_posiciones(idle)
    if not b:
        return
    if idle.sesion is None:
        idle.mostrar_error("/jog necesita una terminal interactiva (Windows Terminal o PowerShell).")
        return
    real = getattr(b, "real", False)
    if getattr(b, "en_fondo", None):
        idle.mostrar_error(f"{b.en_fondo} está corriendo. Detenlo con /parar antes de usar /jog.")
        return
    if real and not idle.confirmar("¿Mover el ROBOT REAL con el teclado?",
                                   "velocidad: % de la del monitor (/velocidad); Espacio para, Esc sale"):
        return
    if isinstance(b, BackendAce):
        try:
            b.pose = b.robot.where()
            b.leer_juntas()
        except Exception:  # noqa: BLE001
            pass
    titulo = b.estado_corto().split("  X")[0]
    idle.cubo.poner("trabajando")
    panel = Jog(b, titulo=titulo, real=real)
    n = panel.correr()
    if panel.aviso:
        idle.consola.print(f"[red]{escape(panel.aviso)}[/]")
    idle.cubo.poner("listo" if n else "normal")
    pose = getattr(b, "pose", None)
    juntas = getattr(b, "juntas", None)
    idle.consola.print(f"[dim]Jog terminado: {n} movimiento(s).[/]" +
                       (f" [green]{b.fmt_pose(pose)}[/]" if pose and hasattr(b, "fmt_pose") else ""))
    if juntas:
        idle.consola.print("[green]" + "  ".join(f"J{i}={v:.3f}" for i, v in enumerate(juntas, 1)) + "[/]")


# ---------------------------------------------------------------------------
# Programas en segundo plano
# ---------------------------------------------------------------------------
@comando("/correr", "Corre un programa sin bloquear la consola   /correr <programa>", "/fondo")
def _correr(idle, args):
    if len(args) != 1:
        idle.uso("/correr <programa>")
        return
    b = idle.backend
    if not isinstance(b, BackendAce):
        # El simulador ejecuta los programas al instante: no hace falta el segundo plano
        _ejecutar(idle, f"EXECUTE {args[0]}")
        return
    if b.real and not idle.confirmar(f"¿Ejecutar {args[0]} en el ROBOT REAL?",
                                     "corre en segundo plano; /parar lo detiene"):
        return
    r = b.correr_en_fondo(args[0])
    if r.ok:
        idle.cubo.poner("trabajando")
        idle.consola.print(idle.con_cubo(r.texto, "trabajando", "yellow"))
    else:
        idle.mostrar(r)
