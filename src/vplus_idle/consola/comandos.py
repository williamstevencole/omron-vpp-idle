"""Comandos de la consola: todo lo que empieza con / (lo atiende el IDLE, no el robot).

Para agregar un comando, escribir una función con el decorador @comando:

    @comando("/hola", "Saluda   /hola <nombre>")
    def _hola(idle, args):
        idle.consola.print(f"Hola {args[0]}")

La ayuda (/ayuda) y el autocompletado se arman solos con este registro.
"""

import ipaddress
from importlib import import_module
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from omron_ace.emulador import DLL_ACE, ace_instalado, buscar_ace
from omron_ace.errores import VPlusError
from omron_ace.programas import nombre_del_programa, plantilla, revisar
from omron_ace.vplus import ESTADOS_ROBOT

from ..backends import BackendAce, Simulador
from ..editor import Editor
from .ficha import panel_ficha
from .selector import Opcion


@dataclass
class Comando:
    funcion: Callable
    descripcion: str
    variantes: dict = field(default_factory=dict)  # líneas extra para la ayuda


COMANDOS: dict = {}       # "/nombre" -> Comando
ALIAS: dict = {}          # "/alias" -> "/nombre"
SALIR = ("/salir", "/exit", "/q")

# Modo real: la velocidad del monitor multiplica la de los programas (SPEED 20 queda en 2 %)
VELOCIDAD_REAL = 10
VELOCIDAD_REAL_SIN_CONFIRMAR = 30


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


@comando("/conectar", "Conecta a ACE: pregunta si es simulación (emulador) o robot real",
         variantes={"/conectar emulador": "Directo al emulador de ACE   /conectar emulador [offset]",
                    "/conectar real": "Directo a un robot real   /conectar real [IP] [offset]"})
def _conectar(idle, args):
    tipo = args[0].lower() if args else ""
    if tipo.isdigit():                       # /conectar 1020: atajo de antes
        tipo, args = "emulador", ["emulador"] + args
    if not tipo:
        tipo = _elegir_tipo(idle)
        if tipo is None:
            idle.consola.print("[dim]Conexión cancelada.[/]")
            return
    if tipo in ("emulador", "sim", "simulacion", "simulación", "e", "1"):
        _conectar_emulador(idle, args[1:])
    elif tipo in ("real", "robot", "r", "2"):
        _conectar_real(idle, args[1:])
    else:
        idle.uso("/conectar [emulador [offset] | real [IP] [offset]]")


def _elegir_tipo(idle):
    return idle.elegir("¿A qué te quieres conectar?", [
        Opcion("emulador", "Simulación", "emulador de ACE: ACE abierto con un proyecto en emulación online"),
        Opcion("real", "Robot real", "controlador en la red: pide la IP; ACE instalado, no hace falta abrirlo"),
    ])


def _sin_ace_instalado(idle):
    if ace_instalado():
        return False
    idle.mostrar_error("ACE no está instalado en esta PC (o está en otra ruta).\n"
                       "La conexión usa su DLL de comunicación, aunque ACE no esté abierto.\n"
                       f"No encontré: {DLL_ACE}\nSi está en otra carpeta, define la variable ACE_BIN.")
    return True


def _conectar_emulador(idle, args):
    if args:
        if not args[0].isdigit():
            idle.uso("/conectar emulador [offset]")
            return
        offset = int(args[0])
    else:
        # El emulador solo existe si ACE está abierto con un proyecto online
        estado = idle.con_espera("Buscando ACE y el emulador...", buscar_ace)
        offset = estado.offset_unico
        if offset is None:
            extra = ""
            if len(estado.emuladores) > 1:
                extra = "\nHay varios emuladores: elige uno con /conectar emulador <offset>."
            elif estado.emuladores:
                extra = "\nNo pude leer el port offset: indícalo con /conectar emulador <offset>."
            idle.mostrar_error(estado.resumen() + extra)
            return
    nuevo = idle.con_espera(f"Conectando al emulador (offset {offset})...",
                            lambda: BackendAce("127.0.0.1", offset, real=False))
    idle.cambiar_backend(nuevo, "emulador")
    idle.consola.print(idle.con_cubo(f"Conectado a emulador de ACE en {nuevo.nombre}\n{nuevo.estado_corto()}",
                                     "listo", "bold green"))
    idle.consola.print(panel_ficha(nuevo.ficha()))


def _conectar_real(idle, args):
    if _sin_ace_instalado(idle):
        return
    ip = args[0] if args else idle.preguntar("IP del controlador: ").strip()
    if not ip:
        idle.consola.print("[dim]Conexión cancelada.[/]")
        return
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        idle.mostrar_error(f"'{ip}' no es una IP válida (ejemplo: 192.168.0.10).")
        return
    offset = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0

    idle.consola.print("[bold yellow]ATENCIÓN:[/] el robot se va a mover físicamente. Verifica el "
                       "área de trabajo y ten el paro de emergencia a la mano.")
    if not idle.confirmar(f"¿Conectar al robot real en {ip}?", "arranca al 10 % de velocidad"):
        idle.consola.print("[dim]Conexión cancelada.[/]")
        return

    # Se conecta sin tomar el robot para revisar antes la tarea 0: en un robot de
    # producción puede haber un programa pausado a propósito.
    nuevo = idle.con_espera(f"Conectando a {ip}...", lambda: BackendAce(ip, offset, real=True, tomar=False))
    try:
        ocupada = nuevo.programa_en_tarea0()
        descartar = False
        if ocupada:
            estado, programa = ocupada
            idle.consola.print(f"[yellow]La tarea 0 tiene el programa [bold]{programa}[/bold] ({estado}). "
                               "Para usar la consola hay que sacarlo (KILL 0); si estaba pausado a "
                               "propósito, se pierde dónde iba.[/]")
            descartar = idle.confirmar(f"¿Sacar {programa} de la tarea 0?", "KILL 0 y tomar el robot",
                                       "cancelar la conexión")
            if not descartar:
                raise VPlusError(f"Conexión cancelada: {programa} sigue en la tarea 0.")
        idle.con_espera("Tomando el robot...", lambda: nuevo.tomar_robot(descartar_detenido=descartar))
        nuevo.poner_velocidad(VELOCIDAD_REAL)
    except Exception:
        nuevo.cerrar()
        raise
    idle.cambiar_backend(nuevo, "real")
    idle.consola.print(idle.con_cubo(f"Conectado al ROBOT REAL en {nuevo.nombre} (velocidad {VELOCIDAD_REAL}%)\n"
                                     f"{nuevo.estado_corto()}", "listo", "bold green"))
    idle.consola.print(panel_ficha(nuevo.ficha()))


@comando("/desconectar", "Cierra la conexión y vuelve al simulador", "/sim")
def _desconectar(idle, args):
    idle.cambiar_backend(Simulador(), "sim")
    idle.consola.print("[green]Desconectado. Modo simulador activo.[/]")


# ---------------------------------------------------------------------------
# Robot
# ---------------------------------------------------------------------------
@comando("/robot", "Qué robot es y la posición de sus articulaciones", "/info")
def _robot(idle, args):
    b = idle.backend
    if not hasattr(b, "ficha"):
        idle.mostrar_error("Este backend no sabe describir su robot.")
        return
    if hasattr(b, "refrescar"):
        idle.con_espera("Leyendo el robot...", b.refrescar)
    idle.consola.print(panel_ficha(b.ficha()))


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
        pct = int(args[0])
        if idle.backend.real and pct > VELOCIDAD_REAL_SIN_CONFIRMAR and not idle.confirmar(
                f"¿Poner el ROBOT REAL al {pct}%?", f"más de {VELOCIDAD_REAL_SIN_CONFIRMAR} %"):
            idle.consola.print("[dim]Velocidad sin cambios.[/]")
            return
        idle.backend.poner_velocidad(pct)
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
@comando("/programa", "Lista los programas, o abre uno en el editor   /programa [nombre] [módulo]",
         "/programas", "/prog")
def _programa(idle, args):
    b = idle.backend
    if not hasattr(b, "guardar_programa"):
        idle.mostrar_error("Este backend no maneja programas.")
        return
    if not args:
        _listar_programas(idle, b)
        return
    if idle.sesion is None:
        idle.mostrar_error("El editor necesita una terminal interactiva (Windows Terminal o PowerShell).")
        return

    nombre = args[0]
    if getattr(b, "real", False) and not idle.confirmar(
            "¿Abrir el editor? Lo que guardes irá a la memoria del ROBOT REAL",
            "se pierde al reiniciarlo si no se guarda en su disco"):
        return
    modulos = idle.con_espera("Leyendo los programas...", b.modulos)
    modulo_actual = next((m for m, progs in modulos.items() if nombre.lower() in (p.lower() for p in progs)), None)
    lineas = b.leer_programa(nombre) if modulo_actual else None
    nuevo = lineas is None
    if nuevo:
        lineas = plantilla(nombre)
    # Un programa nuevo va a un módulo con su nombre (como hace ACE); uno existente se queda en el suyo
    modulo = args[1] if len(args) > 1 else (nombre if nuevo else None)
    if isinstance(b, BackendAce):
        destino = f"ACE · módulo {modulo or modulo_actual}"
    else:
        destino = "simulador"

    def guardar(texto):
        problemas = revisar(texto)
        if problemas:
            raise ValueError("; ".join(problemas))
        return b.guardar_programa(texto, modulo)

    idle.cubo.poner("normal")
    resultado = Editor(nombre, lineas, guardar, destino=destino, cubo=idle.cubo).correr()

    if not resultado.guardado:
        idle.consola.print(Text(f"{nombre}: sin cambios guardados.", style="dim"))
        return
    guardado_como = nombre_del_programa(resultado.lineas)
    idle.consola.print(idle.con_cubo(
        f"Programa {guardado_como} guardado en {destino}.\nEjecútalo con EXECUTE {guardado_como}",
        "listo", "bold green"))


def _listar_programas(idle, b):
    modulos = idle.con_espera("Leyendo los programas...", b.modulos)
    if not modulos:
        idle.consola.print(Text("No hay programas. Crea uno con /programa <nombre>.", style="yellow"))
        return
    origen = "V+ Modules del controlador" if isinstance(b, BackendAce) else "Programas del simulador"
    t = Table(title=origen, border_style="cyan", min_width=len(origen) + 4)
    t.add_column("Módulo", style="yellow")
    t.add_column("Programas")
    for modulo, programas in modulos.items():
        t.add_row(Text(modulo), Text(", ".join(programas) or "(vacío)"))
    idle.consola.print(t)
    idle.consola.print(Text("Abre uno con /programa <nombre>, o crea uno nuevo con un nombre que no exista.",
                            style="dim"))


@comando("/cargar", "Carga los programas de un archivo .v2 al simulador o al controlador   /cargar archivo.v2")
def _cargar(idle, args):
    if not args:
        idle.uso("/cargar archivo.v2")
        return
    ruta = Path(args[0])
    try:
        contenido = ruta.read_text(encoding="latin-1")
    except OSError as e:
        idle.mostrar_error(f"No pude leer el archivo: {e}")
        return
    idle.consola.print(Syntax(contenido, "text", line_numbers=True, theme="ansi_dark"))
    bloques = re.findall(r"^\.PROGRAM.*?^\.END[^\S\n]*$", contenido, flags=re.M | re.S | re.I)
    if not bloques:
        idle.mostrar_error("No encontré bloques .PROGRAM ... .END en el archivo.")
        return
    if getattr(idle.backend, "real", False) and not idle.confirmar(
            f"¿Cargar {len(bloques)} programa(s) en el ROBOT REAL?"):
        return
    # Con ACE, todos los programas del archivo van a un módulo con el nombre del archivo
    modulo = ruta.stem if isinstance(idle.backend, BackendAce) else None
    for bloque in bloques:
        lineas = bloque.splitlines()
        try:
            nombre = nombre_del_programa(lineas)
            errores = idle.backend.guardar_programa(lineas, modulo)
        except Exception as e:  # noqa: BLE001
            idle.mostrar_error(f"No se cargó un programa: {e}")
            continue
        if errores:
            idle.mostrar_error(f"{nombre}: cargado con errores de sintaxis en la línea {', '.join(map(str, errores))}")
        else:
            donde = f" en el módulo {modulo}" if modulo else ""
            idle.consola.print(Text(f"Programa {nombre} cargado{donde}.", style="green"))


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


# Los comandos del robot (/puntos, /ir, /jog, /correr...) viven en otro archivo;
# se importan aquí para que entren en el registro antes de armar la ayuda.
import_module(".comandos_robot", __package__)

AYUDA_COMANDOS = _ayuda_comandos()
