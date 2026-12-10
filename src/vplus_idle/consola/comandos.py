"""Comandos de la consola: todo lo que empieza con / (lo atiende el IDLE, no el robot).

Para agregar un comando, escribir una función con el decorador @comando:

    @comando("/hola", "Saluda   /hola <nombre>")
    def _hola(idle, args):
        idle.consola.print(f"Hola {args[0]}")

La ayuda (/ayuda) y el autocompletado se arman solos con este registro.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from omron_ace.emulador import buscar_ace
from omron_ace.vplus import ESTADOS_ROBOT

from ..backends import BackendAce, Simulador


@dataclass
class Comando:
    funcion: Callable
    descripcion: str
    variantes: dict = field(default_factory=dict)  # líneas extra para la ayuda


COMANDOS: dict = {}       # "/nombre" -> Comando
ALIAS: dict = {}          # "/alias" -> "/nombre"
SALIR = ("/salir", "/exit", "/q")


def comando(nombre, descripcion, *alias, variantes=None):
    def registrar(funcion):
        COMANDOS[nombre] = Comando(funcion, descripcion, variantes or {})
        for a in alias:
            ALIAS[a] = nombre
        return funcion
    return registrar


def _ayuda_comandos() -> dict:
    lineas = {}
    for nombre, c in COMANDOS.items():
        lineas[nombre] = c.descripcion
        lineas.update(c.variantes)
    lineas["/salir"] = "Sale del IDLE (o Ctrl+D)"
    return lineas


def ejecutar_comando(idle, linea) -> bool:
    """Procesa una línea que empieza con /. Devuelve False si hay que salir."""
    partes = linea.split()
    nombre, args = "/" + partes[0][1:].lower(), partes[1:]
    if nombre in SALIR:
        return False
    nombre = ALIAS.get(nombre, nombre)
    if nombre not in COMANDOS:
        idle.consola.print(Text(f"Comando desconocido: {nombre}. Escribe /ayuda", style="yellow"))
        return True
    try:
        COMANDOS[nombre].funcion(idle, args)
    except Exception as e:  # noqa: BLE001 - errores de V+ / .NET / red
        idle.mostrar_error(f"{nombre}: {e}")
    return True


def _requiere_ace(idle):
    """El backend de ACE, o None (con aviso) si no hay conexión."""
    if isinstance(idle.backend, BackendAce):
        return idle.backend
    idle.consola.print("[yellow]No hay conexión con ACE. Usa /conectar (emulador) o /conectar real <IP>.[/]")
    return None


# ---------------------------------------------------------------------------
# Generales
# ---------------------------------------------------------------------------
@comando("/ayuda", "Muestra esta ayuda", "/help", "/?")
def _ayuda(idle, args):
    t = Table(title="Comandos del IDLE", border_style="cyan", show_lines=False)
    t.add_column("Comando", style="yellow")
    t.add_column("Qué hace")
    for nombre, desc in _ayuda_comandos().items():
        t.add_row(Text(nombre), Text(desc))  # Text: que "[offset]" no se lea como markup
    idle.consola.print(t)
    idle.consola.print(
        "\n[bold]Todo lo que no empieza con /[/] es V+ y va al simulador o al controlador.\n"
        "Las instrucciones de programa (MOVE, APPRO, OPENI...) se mandan como DO y se espera a que terminen.\n"
        "Con ACE, los programas se crean en el proyecto (V+ Module) y aquí se corren con EXECUTE nombre.\n"
        "\n[bold]Escribir un programa (simulador):[/] empieza con [yellow].PROGRAM nombre()[/], "
        "escribe las líneas y termina con [yellow].END[/]. Luego [yellow]EXECUTE nombre[/].\n"
        "[bold]En el simulador:[/] WHERE, HERE, SET, SPEED, ENABLE/DISABLE POWER, STATUS, LISTL, LISTR,\n"
        "DIRECTORY, LISTP, EXECUTE, TYPE y dentro de programas MOVE(S), APPRO(S), DEPART(S), READY,\n"
        "OPEN(I), CLOSE(I), DELAY, SIGNAL, PRINT, IF/ELSE/END, WHILE/DO/END, FOR/TO/STEP/END, CALL.\n"
    )


@comando("/limpiar", "Limpia la pantalla", "/clear")
def _limpiar(idle, args):
    idle.consola.clear()


# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------
@comando("/ace", "Revisa si ACE está abierto y con un proyecto en emulación online")
def _ace(idle, args):
    estado = idle.con_espera("Revisando procesos de ACE...", buscar_ace)
    listo = bool(estado.emuladores)
    idle.consola.print(idle.con_cubo(estado.resumen(), "feliz" if listo else "pensando",
                                     "green" if listo else "yellow"))
    if isinstance(idle.backend, BackendAce):
        idle.consola.print(Text(f"Conectado ahora a {idle.backend.estado_corto()}", style="dim"))


@comando("/conectar", "Conecta al emulador de ACE (detecta el offset)   /conectar [offset]",
         variantes={"/conectar real": "Conecta a un robot real   /conectar real <IP> [offset]"})
def _conectar(idle, args):
    if args and args[0].lower() == "real":
        if len(args) < 2:
            idle.uso("/conectar real <IP> [offset]")
            return
        ip, offset, real = args[1], int(args[2]) if len(args) > 2 else 0, True
        idle.consola.print("[bold yellow]ATENCIÓN:[/] el robot se va a mover físicamente. Verifica el "
                           "área de trabajo y ten el paro de emergencia a la mano.")
        if idle.preguntar("Escribe 'si' para continuar: ").strip().lower() != "si":
            idle.consola.print("[dim]Conexión cancelada.[/]")
            return
    else:
        ip, real = "127.0.0.1", False
        if args:
            offset = int(args[0])
        else:
            # El emulador solo existe si ACE está abierto con un proyecto online
            estado = idle.con_espera("Buscando ACE y el emulador...", buscar_ace)
            offset = estado.offset_unico
            if offset is None:
                extra = ""
                if len(estado.emuladores) > 1:
                    extra = "\nHay varios emuladores: elige uno con /conectar <offset>."
                elif estado.emuladores:
                    extra = "\nNo pude leer el port offset: indícalo con /conectar <offset>."
                idle.mostrar_error(estado.resumen() + extra)
                return

    nuevo = idle.con_espera(f"Conectando a {ip} (offset {offset})...",
                            lambda: BackendAce(ip, offset, real=real))
    if real:
        nuevo.poner_velocidad(10)  # por seguridad, igual que robot_cli
    idle.cambiar_backend(nuevo, "real" if real else "emulador")
    idle.consola.print(idle.con_cubo(
        f"Conectado a {'ROBOT REAL' if real else 'emulador de ACE'} en {nuevo.nombre}\n"
        f"{nuevo.estado_corto()}", "listo", "bold green"))


@comando("/desconectar", "Cierra la conexión y vuelve al simulador", "/sim")
def _desconectar(idle, args):
    idle.cambiar_backend(Simulador(), "sim")
    idle.consola.print("[green]Desconectado. Modo simulador activo.[/]")


# ---------------------------------------------------------------------------
# Robot
# ---------------------------------------------------------------------------
@comando("/estado", "Estado del robot: potencia, velocidad y posición")
def _estado(idle, args):
    b = idle.backend
    if not isinstance(b, BackendAce):
        idle.mostrar(b.ejecutar("STATUS"))
        return
    idle.con_espera("Leyendo estado...", b.refrescar)
    t = Table.grid(padding=(0, 2))
    t.add_column(style="dim")
    t.add_column()
    t.add_row("Conexión", f"{'REAL' if b.real else 'emulador'} {b.nombre}")
    t.add_row("Robot", ESTADOS_ROBOT.get(b.estado, f"estado {b.estado}") if b.estado is not None else "?")
    t.add_row("Velocidad", f"{b.velocidad:g}%" if b.velocidad is not None else "?")
    t.add_row("Posición", b.fmt_pose(b.pose) if b.pose else "?")
    idle.consola.print(idle.con_cubo(t, "feliz"))


@comando("/donde", "Posición cartesiana y articular")
def _donde(idle, args):
    b = idle.backend
    if not isinstance(b, BackendAce):
        idle.mostrar(b.ejecutar("WHERE"))
        return
    world, joints = b.donde()
    idle.consola.print(f"cartesiana: {b.fmt_pose(world)}")
    idle.consola.print("articular:  " + "  ".join(f"J{i + 1}={v:9.3f}" for i, v in enumerate(joints)))


@comando("/alcance", "¿Es alcanzable? (sin mover)   /alcance x y z [yaw pitch roll]")
def _alcance(idle, args):
    b = _requiere_ace(idle)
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


@comando("/velocidad", "Velocidad del monitor   /velocidad <1-100>")
def _velocidad(idle, args):
    if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= 100:
        idle.uso("/velocidad <1-100>")
        return
    if isinstance(idle.backend, BackendAce):
        idle.backend.poner_velocidad(int(args[0]))
        idle.consola.print(f"[green]Velocidad del monitor: {args[0]}%[/]")
    else:
        idle.mostrar(idle.backend.ejecutar(f"SPEED {args[0]}"))


@comando("/potencia", "Enciende o apaga la alta potencia   /potencia on|off")
def _potencia(idle, args):
    if not args or args[0].lower() not in ("on", "off"):
        idle.uso("/potencia on|off")
        return
    encender = args[0].lower() == "on"
    if isinstance(idle.backend, BackendAce):
        texto = idle.backend.potencia(encender)
        idle.consola.print(Text(texto) if texto else f"[green]Potencia {'encendida' if encender else 'apagada'}.[/]")
    else:
        idle.mostrar(idle.backend.ejecutar("ENABLE POWER" if encender else "DISABLE POWER"))


@comando("/parar", "ABORT 0: detiene el DO o programa en curso (también Ctrl+C)")
def _parar(idle, args):
    b = _requiere_ace(idle)
    if b:
        b.detener()
        idle.consola.print("[yellow]ABORT 0: se detiene al terminar el movimiento actual.[/]")


@comando("/panico", "PANIC: detiene todos los robots de inmediato")
def _panico(idle, args):
    b = _requiere_ace(idle)
    if b:
        b.panico()
        idle.mostrar_error("PANIC: robots detenidos (la potencia sigue encendida).")


# ---------------------------------------------------------------------------
# Programas
# ---------------------------------------------------------------------------
@comando("/cargar", "Carga programas al simulador   /cargar archivo.v2")
def _cargar(idle, args):
    if not args:
        idle.uso("/cargar archivo.v2")
        return
    try:
        contenido = Path(args[0]).read_text(encoding="latin-1")
    except OSError as e:
        idle.mostrar_error(f"No pude leer el archivo: {e}")
        return
    idle.consola.print(Syntax(contenido, "text", line_numbers=True, theme="ansi_dark"))
    bloques = re.findall(r"^\.PROGRAM.*?^\.END[^\S\n]*$", contenido, flags=re.M | re.S | re.I)
    if not bloques:
        idle.mostrar_error("No encontré bloques .PROGRAM ... .END en el archivo.")
    for b in bloques:
        idle.mostrar(idle.backend.ejecutar(b))


@comando("/guardar", "Guarda los programas del simulador   /guardar archivo.v2")
def _guardar(idle, args):
    if not isinstance(idle.backend, Simulador):
        idle.consola.print("[yellow]/guardar funciona con el simulador. En el controlador usa STORE.[/]")
        return
    if not args:
        idle.uso("/guardar archivo.v2")
        return
    partes = []
    for nombre, lineas in sorted(idle.backend.programas.items()):
        partes.append(f".PROGRAM {nombre.lower()}()\n" + "\n".join("    " + l for l in lineas) + "\n.END\n")
    Path(args[0]).write_text("\n".join(partes), encoding="latin-1")
    idle.consola.print(f"[green]Guardados {len(partes)} programa(s) en {args[0]}[/]")


AYUDA_COMANDOS = _ayuda_comandos()
