"""Comandos de conexión: /ace, /conectar (emulador o robot real) y /desconectar."""

from rich.text import Text

from ...backends import Capacidad, fabrica
from ..ficha import panel_ficha
from ..selector import Opcion
from .base import comando

# Modo real: la velocidad del monitor multiplica la de los programas (SPEED 20 queda en 2 %)
VELOCIDAD_REAL = 10


@comando("/ace", "¿ACE abierto y en emulación?", grupo="Conexión")
def _ace(idle, args):
    estado = idle.con_espera("Revisando procesos de ACE...", fabrica.buscar_ace)
    listo = bool(estado.emuladores)
    idle.consola.print(idle.con_cubo(estado.resumen(), "feliz" if listo else "pensando",
                                     "green" if listo else "yellow"))
    if Capacidad.CONTROLADOR in idle.backend.capacidades:
        idle.consola.print(Text(f"Conectado ahora a {idle.backend.estado_corto()}", style="dim"))


@comando("/conectar", "emulador de ACE o robot real", grupo="Conexión",
         variantes={"/conectar emulador": ("[offset]", "directo al emulador de ACE"),
                    "/conectar real": ("[IP] [offset]", "directo a un robot real")})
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
    falta = fabrica.falta_ace()
    if falta:
        idle.mostrar_error(falta)
    return bool(falta)


def _conectar_emulador(idle, args):
    if args:
        if not args[0].isdigit():
            idle.uso("/conectar emulador [offset]")
            return
        offset = int(args[0])
    else:
        offset, motivo = idle.con_espera("Buscando ACE y el emulador...", fabrica.buscar_emulador)
        if offset is None:
            idle.mostrar_error(motivo)
            return
    nuevo = idle.con_espera(f"Conectando al emulador (offset {offset})...",
                            lambda: fabrica.conectar_emulador(offset))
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
    if not fabrica.es_ip(ip):
        idle.mostrar_error(f"'{ip}' no es una IP válida (ejemplo: 192.168.0.10).")
        return
    offset = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0

    idle.consola.print("[bold yellow]ATENCIÓN:[/] el robot se va a mover físicamente. Verifica el "
                       "área de trabajo y ten el paro de emergencia a la mano.")
    if not idle.confirmar(f"¿Conectar al robot real en {ip}?", "arranca al 10 % de velocidad"):
        idle.consola.print("[dim]Conexión cancelada.[/]")
        return

    def sacar_de_tarea0(estado, programa):
        idle.consola.print(f"[yellow]La tarea 0 tiene el programa [bold]{programa}[/bold] ({estado}). "
                           "Para usar la consola hay que sacarlo (KILL 0); si estaba pausado a "
                           "propósito, se pierde dónde iba.[/]")
        return idle.confirmar(f"¿Sacar {programa} de la tarea 0?", "KILL 0 y tomar el robot",
                              "cancelar la conexión")

    def encender_potencia(modo):
        idle.consola.print(f"[yellow]El robot no tiene alta potencia (STATUS: [bold]{modo}[/bold]; la luz "
                           "del robot en azul). Sin ella no se puede tomar el robot.[/]")
        return idle.confirmar("¿Encender la alta potencia?", "ENABLE POWER: los motores quedan energizados",
                              "cancelar la conexión")

    def calibrar(modo):
        idle.consola.print(f"[yellow]El robot tiene alta potencia pero no está calibrado (STATUS: "
                           f"[bold]{modo}[/bold]). Sin calibrar no se puede tomar ni mover. ACE lo "
                           "calibra solo al encender la potencia; aquí hay que pedirlo.[/]")
        return idle.confirmar("¿Calibrar el robot?", "CALIBRATE: el robot puede moverse un poco; "
                              "verifica que el área esté libre", "cancelar la conexión")

    nuevo = fabrica.conectar_real(ip, offset, velocidad=VELOCIDAD_REAL, sacar_de_tarea0=sacar_de_tarea0,
                                  encender_potencia=encender_potencia, calibrar=calibrar,
                                  esperar=idle.con_espera)
    idle.cambiar_backend(nuevo, "real")
    idle.consola.print(idle.con_cubo(f"Conectado al ROBOT REAL en {nuevo.nombre} (velocidad {VELOCIDAD_REAL}%)\n"
                                     f"{nuevo.estado_corto()}", "listo", "bold green"))
    idle.consola.print(panel_ficha(nuevo.ficha()))


@comando("/desconectar", "vuelve al simulador", "/sim", grupo="Conexión")
def _desconectar(idle, args):
    idle.cambiar_backend(fabrica.simulador(), "sim")
    idle.consola.print("[green]Desconectado. Modo simulador activo.[/]")
