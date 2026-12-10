"""El bucle interactivo (REPL): prompt, autocompletado, historial y salida bonita."""

import os
import re
import sys
import threading
import time
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.styles import Style
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from . import __version__
from .ace import ESTADOS_ROBOT, BackendAce, buscar_ace
from .backends import Resultado, Simulador
from .lenguaje import TODAS, VPlusLexer
from .mascota import Cubo

# Comandos del IDLE (empiezan con /). Lo que no empieza con / es V+ y va al robot.
META = {
    "/ayuda": "Muestra esta ayuda",
    "/ace": "Revisa si ACE está abierto y con un proyecto en emulación online",
    "/conectar": "Conecta al emulador de ACE (detecta el offset)   /conectar [offset]",
    "/conectar real": "Conecta a un robot real   /conectar real <IP> [offset]",
    "/desconectar": "Cierra la conexión y vuelve al simulador",
    "/estado": "Estado del robot: potencia, velocidad y posición",
    "/donde": "Posición cartesiana y articular",
    "/alcance": "¿Es alcanzable? (sin mover)   /alcance x y z [yaw pitch roll]",
    "/velocidad": "Velocidad del monitor   /velocidad <1-100>",
    "/potencia": "Enciende o apaga la alta potencia   /potencia on|off",
    "/parar": "ABORT 0: detiene el DO o programa en curso (también Ctrl+C)",
    "/panico": "PANIC: detiene todos los robots de inmediato",
    "/cargar": "Carga programas al simulador   /cargar archivo.v2",
    "/guardar": "Guarda los programas del simulador   /guardar archivo.v2",
    "/limpiar": "Limpia la pantalla",
    "/salir": "Sale del IDLE (o Ctrl+D)",
}

ESTILO_PROMPT = Style.from_dict({
    "prompt": "ansicyan bold",
    "cont": "ansibrightblack",
    "bottom-toolbar": "bg:#1f2430 #c8c8c8",
    "pygments.keyword": "ansimagenta bold",
    "pygments.keyword.reserved": "ansiblue bold",
    "pygments.keyword.declaration": "ansiyellow bold",
    "pygments.name.builtin": "ansicyan",
    "pygments.name.constant": "ansigreen",
    "pygments.name.decorator": "ansiyellow",
    "pygments.number": "ansibrightyellow",
    "pygments.string": "ansigreen",
    "pygments.comment": "ansibrightblack italic",
})


class CompletadorVPlus(Completer):
    """Completa palabras clave, meta-comandos y nombres que el usuario ya creó."""

    def __init__(self, idle):
        self.idle = idle

    def get_completions(self, documento, evento):
        palabra = documento.get_word_before_cursor(WORD=True)
        if not palabra:
            return
        if palabra.startswith("/") and documento.text_before_cursor.lstrip() == palabra:
            for m, desc in META.items():
                if " " not in m and m.startswith(palabra.lower()):
                    yield Completion(m, -len(palabra), display_meta=desc.split("  ")[0])
            return
        candidatos = list(TODAS)
        b = self.idle.backend
        if isinstance(b, Simulador):
            candidatos += list(b.ubicaciones) + list(b.programas) + list(b.variables)
        p = palabra.upper()
        for c in sorted(set(candidatos)):
            if c.startswith(p) and c != p:
                yield Completion(c, -len(palabra))


class IDLE:
    def __init__(self):
        self.consola = Console(highlight=False)
        self.cubo = Cubo()
        self.backend = Simulador()
        self.interactivo = sys.stdin.isatty()
        self.sesion = None
        self.inicio = None  # comando / a correr después del banner (--ace / --real)
        if self.interactivo:
            ruta_hist = Path.home() / ".vplus_idle_history"
            try:
                historial = FileHistory(str(ruta_hist))
            except OSError:
                historial = InMemoryHistory()
            self.sesion = PromptSession(
                history=historial,
                auto_suggest=AutoSuggestFromHistory(),
                completer=CompletadorVPlus(self),
                complete_while_typing=True,
                lexer=PygmentsLexer(VPlusLexer),
                style=ESTILO_PROMPT,
                bottom_toolbar=self._barra,
                refresh_interval=0.5,  # anima la carita de la barra (parpadeo)
            )

    # -- presentación --------------------------------------------------------
    def _barra(self):
        return HTML(
            f" {self.cubo.mini(parpadeo=int(time.time() * 2) % 8 == 0)}"
            f"  <b>{self.backend.estado_corto()}</b>"
            f"   <i>Tab</i> autocompleta · <i>↑</i> historial · <i>/ayuda</i> · <i>Ctrl+D</i> salir"
        )

    def _con_cubo(self, mensaje, animo, estilo="", cara=True, **dibujo):
        """El cubo a la izquierda y un mensaje a la derecha.
        cara=True dibuja solo la pantalla (4 filas), para mensajes en línea."""
        self.cubo.poner(animo)
        tabla = Table.grid(padding=(0, 2))
        tabla.add_column()
        tabla.add_column(vertical="middle")
        if isinstance(mensaje, str):
            mensaje = Text(mensaje, style=estilo)  # Text: sin interpretar markup
        tabla.add_row(self.cubo.dibujo(cara=cara, **dibujo), mensaje)
        return tabla

    def _animar(self, cuadros, intervalo, final=None, transitoria=False):
        """Muestra una secuencia de renderables. Sin terminal, solo el último."""
        if not self.consola.is_terminal:
            if final is not None:
                self.consola.print(final)
            return
        with Live(cuadros[0], console=self.consola, auto_refresh=False, transient=transitoria) as live:
            for c in cuadros:
                live.update(c, refresh=True)
                time.sleep(intervalo)
            if final is not None:
                live.update(final, refresh=True)

    def banner(self):
        self.cubo.poner("feliz")
        info = Text()
        info.append(f"V+ IDLE {__version__}\n", style="bold")
        info.append("Consola interactiva para Omron V+ / eV+\n\n", style="dim")
        info.append("Modo actual: ", style="dim")
        info.append("SIMULADOR", style="bold green")

        def panel(**dibujo):
            cuerpo = Table.grid(padding=(0, 3))
            cuerpo.add_column()
            cuerpo.add_column(vertical="middle")
            cuerpo.add_row(self.cubo.dibujo(**dibujo), info)
            return Panel(cuerpo, border_style="cyan", padding=(1, 2), expand=False)

        # Saluda con el brazo derecho y parpadea una vez
        pasos = ["saludo", "abajo", "saludo", "abajo", "saludo", "saludo"]
        cuadros = [panel(brazos=b, ojos="cerrado" if i == 4 else None) for i, b in enumerate(pasos)]
        self._animar(cuadros, 0.18, final=panel())
        self.cubo.poner("normal")
        self.consola.print("[dim]Prueba:[/] ENABLE POWER · HERE p1 · SET p2 = TRANS(100,450,200,0,180,0) · DO MOVE p2\n")

    def ayuda(self):
        t = Table(title="Comandos del IDLE", border_style="cyan", show_lines=False)
        t.add_column("Comando", style="yellow")
        t.add_column("Qué hace")
        for m, d in META.items():
            t.add_row(Text(m), Text(d))  # Text: que "[offset]" no se lea como markup
        self.consola.print(t)
        self.consola.print(
            "\n[bold]Todo lo que no empieza con /[/] es V+ y va al simulador o al controlador.\n"
            "Las instrucciones de programa (MOVE, APPRO, OPENI...) se mandan como DO y se espera a que terminen.\n"
            "Con ACE, los programas se crean en el proyecto (V+ Module) y aquí se corren con EXECUTE nombre.\n"
            "\n[bold]Escribir un programa (simulador):[/] empieza con [yellow].PROGRAM nombre()[/], "
            "escribe las líneas y termina con [yellow].END[/]. Luego [yellow]EXECUTE nombre[/].\n"
            "[bold]En el simulador:[/] WHERE, HERE, SET, SPEED, ENABLE/DISABLE POWER, STATUS, LISTL, LISTR,\n"
            "DIRECTORY, LISTP, EXECUTE, TYPE y dentro de programas MOVE(S), APPRO(S), DEPART(S), READY,\n"
            "OPEN(I), CLOSE(I), DELAY, SIGNAL, PRINT, IF/ELSE/END, WHILE/DO/END, FOR/TO/STEP/END, CALL.\n"
        )

    def mostrar(self, resultado, linea=""):
        if resultado.texto.startswith("Error de comunicación"):
            self.cubo.conexion = "nada"
        if not resultado.texto:
            return
        if not resultado.ok:
            self.mostrar_error(resultado.texto)
            return
        pinza = self._pinza(linea)
        if pinza:
            self.consola.print(self._con_cubo(resultado.texto, "feliz", "green", pinza=pinza))
            return
        estilo = "green" if resultado.tipo == "movimiento" else "white"
        self.cubo.poner("listo" if resultado.tipo == "movimiento" else "normal")
        self.consola.print(Text(resultado.texto, style=estilo))

    @staticmethod
    def _pinza(linea):
        """'abierta' / 'cerrada' si la línea es OPEN(I) / CLOSE(I), con o sin DO."""
        palabras = linea.upper().split()
        if palabras[:1] == ["DO"]:
            palabras = palabras[1:]
        cmd = palabras[0] if palabras else ""
        return {"OPEN": "abierta", "OPENI": "abierta", "CLOSE": "cerrada", "CLOSEI": "cerrada"}.get(cmd)

    # -- ejecución -----------------------------------------------------------
    def _cuadro_trabajando(self, linea, n, segundos):
        """Un cuadro de la animación mientras el backend responde."""
        info = Text()
        info.append("Ejecutando ", style="dim")
        info.append(linea.splitlines()[0][:60], style="bold")
        info.append(f"\n{'·' * (n % 4)}{' ' * (3 - n % 4)} {segundos:4.1f} s", style="yellow")
        return self._con_cubo(
            info, "trabajando", cara=False,
            led_encendido=n % 2 == 0,                       # la luz de la antena parpadea
            ojos="cerrado" if n % 12 == 11 else None,       # pestañea de vez en cuando
        )

    def ejecutar(self, linea):
        """Manda la línea al backend en un hilo y anima al cubo mientras espera.
        Si responde rápido (como el simulador) no se muestra la animación."""
        caja = {}

        def trabajo():
            try:
                caja["r"] = self.backend.ejecutar(linea)
            except Exception as e:  # noqa: BLE001 - se muestra al usuario
                caja["r"] = Resultado(f"Error inesperado: {e}", ok=False, tipo="error")

        self.cubo.poner("trabajando")
        hilo = threading.Thread(target=trabajo, daemon=True)
        hilo.start()
        hilo.join(0.15)
        if hilo.is_alive() and self.consola.is_terminal:
            t0, n = time.time(), 0
            with Live(self._cuadro_trabajando(linea, 0, 0.0), console=self.consola,
                      transient=True, auto_refresh=False) as live:
                while hilo.is_alive():
                    hilo.join(0.15)
                    n += 1
                    live.update(self._cuadro_trabajando(linea, n, time.time() - t0), refresh=True)
        hilo.join()
        return caja["r"]

    # -- entrada -------------------------------------------------------------
    def leer(self, continuacion=False) -> str:
        if self.sesion:
            prompt = [("class:cont", "...   ")] if continuacion else [("class:prompt", "V+ ❯ ")]
            return self.sesion.prompt(prompt)
        return input("...   " if continuacion else "V+ > ")

    def leer_programa(self, primera: str) -> str:
        """Lee líneas hasta .END para definir un programa completo."""
        lineas = [primera]
        self.cubo.poner("pensando")
        while True:
            l = self.leer(continuacion=True)
            lineas.append(l)
            if l.strip().upper() == ".END":
                self.cubo.poner("normal")
                return "\n".join(lineas)

    # -- comandos / ----------------------------------------------------------
    def meta(self, linea: str) -> bool:
        """Procesa los comandos que empiezan con / (los atiende el IDLE, no el robot).
        Devuelve False si hay que salir."""
        partes = linea.split()
        cmd, args = "/" + partes[0][1:].lower(), partes[1:]
        if cmd in ("/salir", "/exit", "/q"):
            return False
        acciones = {
            "/ayuda": self.ayuda,
            "/limpiar": self.consola.clear,
            "/ace": self._cmd_ace,
            "/conectar": lambda: self._cmd_conectar(args),
            "/desconectar": self._cmd_desconectar,
            "/sim": self._cmd_desconectar,
            "/estado": self._cmd_estado,
            "/donde": self._cmd_donde,
            "/alcance": lambda: self._cmd_alcance(args),
            "/velocidad": lambda: self._cmd_velocidad(args),
            "/potencia": lambda: self._cmd_potencia(args),
            "/parar": lambda: self._cmd_parar(panico=False),
            "/panico": lambda: self._cmd_parar(panico=True),
            "/cargar": lambda: self._cargar(args),
            "/guardar": lambda: self._guardar(args),
        }
        if cmd not in acciones:
            self.consola.print(Text(f"Comando desconocido: {cmd}. Escribe /ayuda", style="yellow"))
            return True
        try:
            acciones[cmd]()
        except Exception as e:  # noqa: BLE001 - errores de V+ / .NET / red
            self.mostrar_error(f"{cmd}: {e}")
        return True

    def _ace(self):
        """El backend de ACE, o None (con aviso) si no hay conexión."""
        if isinstance(self.backend, BackendAce):
            return self.backend
        self.consola.print("[yellow]No hay conexión con ACE. Usa /conectar (emulador) o /conectar real <IP>.[/]")
        return None

    def _con_espera(self, mensaje, funcion, *args):
        """Ejecuta algo lento con el cubo pensando y un spinner."""
        self.cubo.poner("pensando")
        with self.consola.status(mensaje):
            return funcion(*args)

    def _cmd_ace(self):
        estado = self._con_espera("Revisando procesos de ACE...", buscar_ace)
        listo = bool(estado.emuladores)
        self.consola.print(self._con_cubo(estado.resumen(), "feliz" if listo else "pensando",
                                          "green" if listo else "yellow"))
        if isinstance(self.backend, BackendAce):
            self.consola.print(f"[dim]Conectado ahora a {self.backend.estado_corto()}[/]")

    def _cmd_conectar(self, args):
        if args and args[0].lower() == "real":
            if len(args) < 2:
                self._uso("/conectar real <IP> [offset]")
                return
            ip, offset, real = args[1], int(args[2]) if len(args) > 2 else 0, True
            self.consola.print("[bold yellow]ATENCIÓN:[/] el robot se va a mover físicamente. Verifica el "
                               "área de trabajo y ten el paro de emergencia a la mano.")
            if self._preguntar("Escribe 'si' para continuar: ").strip().lower() != "si":
                self.consola.print("[dim]Conexión cancelada.[/]")
                return
        else:
            ip, real = "127.0.0.1", False
            if args:
                offset = int(args[0])
            else:
                # El emulador solo existe si ACE está abierto con un proyecto online
                estado = self._con_espera("Buscando ACE y el emulador...", buscar_ace)
                if not estado.emuladores or len(estado.emuladores) > 1 or estado.emuladores[0][1] is None:
                    extra = ""
                    if len(estado.emuladores) > 1:
                        extra = "\nHay varios emuladores: elige uno con /conectar <offset>."
                    elif estado.emuladores:
                        extra = "\nNo pude leer el port offset: indícalo con /conectar <offset>."
                    self.mostrar_error(estado.resumen() + extra)
                    return
                offset = estado.emuladores[0][1]

        nuevo = self._con_espera(f"Conectando a {ip} (offset {offset})...",
                                 lambda: BackendAce(ip, offset, real=real))
        self._cerrar_backend()
        self.backend = nuevo
        if real:
            nuevo.poner_velocidad(10)  # por seguridad, igual que robot_cli.py
        self.cubo.conexion = "real" if real else "emulador"
        self.consola.print(self._con_cubo(
            f"Conectado a {'ROBOT REAL' if real else 'emulador de ACE'} en {nuevo.nombre}\n"
            f"{nuevo.estado_corto()}", "listo", "bold green"))

    def _cmd_desconectar(self):
        self._cerrar_backend()
        self.backend = Simulador()
        self.cubo.conexion = "sim"
        self.consola.print("[green]Desconectado. Modo simulador activo.[/]")

    def _cmd_estado(self):
        b = self.backend
        if not isinstance(b, BackendAce):
            self.mostrar(b.ejecutar("STATUS"))
            return
        self._con_espera("Leyendo estado...", b.refrescar)
        t = Table.grid(padding=(0, 2))
        t.add_column(style="dim")
        t.add_column()
        t.add_row("Conexión", f"{'REAL' if b.real else 'emulador'} {b.nombre}")
        t.add_row("Robot", ESTADOS_ROBOT.get(b.estado, f"estado {b.estado}") if b.estado is not None else "?")
        t.add_row("Velocidad", f"{b.velocidad:g}%" if b.velocidad is not None else "?")
        t.add_row("Posición", b.fmt_pose(b.pose) if b.pose else "?")
        self.consola.print(self._con_cubo(t, "feliz"))

    def _cmd_donde(self):
        b = self.backend
        if not isinstance(b, BackendAce):
            self.mostrar(b.ejecutar("WHERE"))
            return
        world, joints = b.donde()
        self.consola.print(f"cartesiana: {b.fmt_pose(world)}")
        self.consola.print("articular:  " + "  ".join(f"J{i + 1}={v:9.3f}" for i, v in enumerate(joints)))

    def _cmd_alcance(self, args):
        b = self._ace()
        if not b:
            return
        if len(args) not in (3, 6):
            self._uso("/alcance x y z [yaw pitch roll]")
            return
        motivos = b.alcance(*map(float, args))
        if motivos:
            self.mostrar_error("NO alcanzable: " + "; ".join(motivos))
        else:
            self.consola.print(self._con_cubo("Alcanzable", "feliz", "green"))

    def _cmd_velocidad(self, args):
        if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= 100:
            self._uso("/velocidad <1-100>")
            return
        if isinstance(self.backend, BackendAce):
            self.backend.poner_velocidad(int(args[0]))
            self.consola.print(f"[green]Velocidad del monitor: {args[0]}%[/]")
        else:
            self.mostrar(self.backend.ejecutar(f"SPEED {args[0]}"))

    def _cmd_potencia(self, args):
        if not args or args[0].lower() not in ("on", "off"):
            self._uso("/potencia on|off")
            return
        encender = args[0].lower() == "on"
        if isinstance(self.backend, BackendAce):
            texto = self.backend.potencia(encender)
            self.consola.print(texto or f"[green]Potencia {'encendida' if encender else 'apagada'}.[/]")
        else:
            self.mostrar(self.backend.ejecutar("ENABLE POWER" if encender else "DISABLE POWER"))

    def _cmd_parar(self, panico):
        b = self._ace()
        if not b:
            return
        if panico:
            b.panico()
            self.mostrar_error("PANIC: robots detenidos (la potencia sigue encendida).")
        else:
            b.detener()
            self.consola.print("[yellow]ABORT 0: se detiene al terminar el movimiento actual.[/]")

    def _uso(self, texto):
        self.consola.print(Text(f"Uso: {texto}", style="yellow"))

    def _preguntar(self, texto):
        if self.sesion:
            return self.sesion.prompt(texto)
        return input(texto)

    def _cargar(self, args):
        if not args:
            self._uso(":cargar archivo.v2")
            return
        try:
            contenido = Path(args[0]).read_text(encoding="latin-1")
        except OSError as e:
            self.mostrar_error(f"No pude leer el archivo: {e}")
            return
        self.consola.print(Syntax(contenido, "text", line_numbers=True, theme="ansi_dark"))
        bloques = re.findall(r"^\.PROGRAM.*?^\.END[^\S\n]*$", contenido, flags=re.M | re.S | re.I)
        if not bloques:
            self.mostrar_error("No encontré bloques .PROGRAM ... .END en el archivo.")
        for b in bloques:
            self.mostrar(self.backend.ejecutar(b))

    def _guardar(self, args):
        if not isinstance(self.backend, Simulador):
            self.consola.print("[yellow]/guardar funciona con el simulador. En el controlador usa STORE.[/]")
            return
        if not args:
            self._uso(":guardar archivo.v2")
            return
        partes = []
        for nombre, lineas in sorted(self.backend.programas.items()):
            partes.append(f".PROGRAM {nombre.lower()}()\n" + "\n".join("    " + l for l in lineas) + "\n.END\n")
        Path(args[0]).write_text("\n".join(partes), encoding="latin-1")
        self.consola.print(f"[green]Guardados {len(partes)} programa(s) en {args[0]}[/]")

    def _interrumpir(self):
        """Ctrl+C mientras corre un comando: con ACE manda ABORT 0."""
        self.cubo.poner("normal")
        if isinstance(self.backend, BackendAce):
            try:
                self.backend.detener()
                self.consola.print("[yellow](Ctrl+C) ABORT 0 enviado: el robot se detiene al terminar "
                                   "el movimiento actual. Para parar ya: /panico o el paro físico.[/]")
            except Exception as e:  # noqa: BLE001
                self.mostrar_error(f"No pude mandar ABORT 0: {e}. ¡Usa el paro de emergencia!")
        else:
            self.consola.print("[yellow](Ctrl+C) Comando interrumpido.[/]")

    def mostrar_error(self, msg):
        self.consola.print(self._con_cubo(msg, "error", "bold red"))

    def _cerrar_backend(self):
        if hasattr(self.backend, "cerrar"):
            self.backend.cerrar()

    # -- bucle principal -----------------------------------------------------
    def correr(self):
        self.banner()
        if self.inicio:
            self.meta(self.inicio)
        while True:
            try:
                linea = self.leer()
            except KeyboardInterrupt:
                self.consola.print("[dim](Ctrl+C) Escribe /salir o Ctrl+D para terminar.[/]")
                continue
            except EOFError:
                break
            linea = linea.strip()
            if not linea:
                continue
            if linea.startswith("/"):
                if not self.meta(linea):
                    break
                continue
            try:
                if linea.upper().startswith(".PROGRAM"):
                    linea = self.leer_programa(linea)
            except (KeyboardInterrupt, EOFError):
                self.cubo.poner("normal")
                self.consola.print("[dim]Programa cancelado.[/]")
                continue
            self.cubo.poner("trabajando")
            try:
                resultado = self.ejecutar(linea)
            except KeyboardInterrupt:
                self._interrumpir()
                continue
            self.mostrar(resultado, linea)

        self._cerrar_backend()
        self.consola.print(self._con_cubo("Sesión terminada. ¡Hasta luego!", "durmiendo", "dim", cara=False))
