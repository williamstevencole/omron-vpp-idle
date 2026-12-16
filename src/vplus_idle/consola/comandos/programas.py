"""Comandos de programas: /programa (listar o abrir en el editor), /cargar, /guardar y
/correr (en segundo plano)."""

import re
from pathlib import Path

from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from omron_ace.programas import nombre_del_programa, plantilla, revisar

from ...backends import Capacidad
from ...editor import Editor
from .base import comando, ejecutar_linea


@comando("/programa", "listar, o abrir en el editor", "/programas", "/prog",
         args="[nombre]", grupo="Programas")
def _programa(idle, args):
    b = idle.backend
    if Capacidad.PROGRAMAS not in b.capacidades:
        idle.mostrar_error("Este backend no maneja programas.")
        return
    if not args:
        _listar_programas(idle, b)
        return
    if not idle.interactivo:
        idle.mostrar_error("El editor necesita una terminal interactiva (Windows Terminal o PowerShell).")
        return

    nombre = args[0]
    if b.real and not idle.confirmar(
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
    destino = b.donde_programas(modulo or modulo_actual)

    def guardar(texto):
        problemas = revisar(texto)
        if problemas:
            raise ValueError("; ".join(problemas))
        return b.guardar_programa(texto, modulo)

    # Con la pantalla, el editor se abre en el área de la izquierda (la franja de Cubo
    # dice cómo va y el panel del robot sigue a la derecha); sin ella, a pantalla completa.
    # El controlador solo marca las líneas con error ('?' en ListP), sin decir por qué:
    # el editor muestra el código de cada una.
    idle.cubo.poner("normal")
    resultado = idle.en_area(Editor(nombre, lineas, guardar, destino=destino))

    if resultado is None:   # la pantalla cerró el editor sin que saliera (p. ej. al cerrarse)
        idle.consola.print(Text(f"{nombre}: el editor se cerró; lo no guardado se perdió.", style="yellow"))
        return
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
    origen = b.titulo_programas()
    t = Table(title=origen, border_style="cyan", min_width=len(origen) + 4)
    t.add_column("Módulo", style="yellow")
    t.add_column("Programas")
    for modulo, programas in modulos.items():
        t.add_row(Text(modulo), Text(", ".join(programas) or "(vacío)"))
    idle.consola.print(t)
    idle.consola.print(Text("Abre uno con /programa <nombre>, o crea uno nuevo con un nombre que no exista.",
                            style="dim"))


@comando("/cargar", "subir programas", args="archivo.v2", grupo="Programas")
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
    if idle.backend.real and not idle.confirmar(
            f"¿Cargar {len(bloques)} programa(s) en el ROBOT REAL?"):
        return
    # Con módulos (ACE), todos los programas del archivo van a uno con el nombre del archivo
    modulo = ruta.stem if Capacidad.MODULOS in idle.backend.capacidades else None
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


@comando("/guardar", "guardar los del simulador", args="archivo.v2", grupo="Programas")
def _guardar(idle, args):
    if Capacidad.EXPORTAR not in idle.backend.capacidades:
        idle.consola.print("[yellow]/guardar funciona con el simulador. En el controlador usa STORE.[/]")
        return
    if not args:
        idle.uso("/guardar archivo.v2")
        return
    partes = idle.backend.exportar_programas()
    Path(args[0]).write_text("\n".join(partes), encoding="latin-1")
    idle.consola.print(f"[green]Guardados {len(partes)} programa(s) en {args[0]}[/]")


@comando("/correr", "correr sin bloquear", "/fondo", args="nombre", grupo="Programas")
def _correr(idle, args):
    if len(args) != 1:
        idle.uso("/correr <programa>")
        return
    b = idle.backend
    if Capacidad.FONDO not in b.capacidades:
        # El simulador ejecuta los programas al instante: no hace falta el segundo plano
        ejecutar_linea(idle, f"EXECUTE {args[0]}")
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
