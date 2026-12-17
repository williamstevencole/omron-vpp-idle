"""El bucle interactivo (REPL): leer → evaluar → imprimir → repetir.

Este archivo solo orquesta: lee la línea, decide si es un comando / o V+
y muestra el resultado. Lo demás vive en:
- pantalla.py y lateral.py: la pantalla completa, con el panel del robot al lado.
- comandos/: los comandos / (un archivo por tema).
- ejecucion.py: correr V+ en el backend.
- completado.py y estilos.py: autocompletado y colores del prompt.
- formato.py y bienvenida.py: cómo se ven la línea y el resultado, y el banner.

Sin terminal (pruebas, tubería) no hay pantalla completa: se lee con input() y
se imprime directo.
"""

import logging
import sys
import threading
from pathlib import Path

from prompt_toolkit.history import FileHistory, InMemoryHistory
from rich.console import Console
from rich.table import Table
from rich.text import Text

from .. import registro
from ..paleta import ERROR, TENUE
from ..backends import fabrica
from ..mascota import Cubo
from . import bienvenida, ejecucion
from .comandos import ejecutar_comando
from .completado import CompletadorVPlus
from .formato import eco_de_linea, pinza_de_linea, resultado_chat
from .selector import Opcion

HISTORIAL = Path.home() / ".vplus_idle_history"
log = logging.getLogger(__name__)


class IDLE:
    def __init__(self, interactivo=None, input=None, output=None):
        """interactivo: pantalla completa. Por defecto, si stdin es una terminal.
        input/output: los de prompt_toolkit (las pruebas usan una tubería)."""
        self.consola = Console(highlight=False)
        self.cubo = Cubo()
        self.backend = fabrica.simulador()
        self.inicio = None  # comando / a correr después del banner (--ace / --real)
        self.interactivo = sys.stdin.isatty() if interactivo is None else interactivo
        self.pantalla = None
        self.ultimo_error = None   # lo dice la franja de arriba mientras Cubo está en error
        if self.interactivo:
            from .pantalla import Pantalla   # importa prompt_toolkit solo si hace falta
            try:
                historial = FileHistory(str(HISTORIAL))
            except OSError:
                log.debug("No se pudo abrir el historial %s", HISTORIAL, exc_info=True)
                historial = InMemoryHistory()
            self.pantalla = Pantalla(self, historial, CompletadorVPlus(self), input=input, output=output)
            self.consola = self.pantalla.consola

    # -- backend --------------------------------------------------------------
    def cambiar_backend(self, nuevo, conexion):
        """Cierra el backend actual y pasa al nuevo. conexion: sim | emulador | real."""
        self.cerrar_backend()
        self.backend = nuevo
        self.cubo.conexion = conexion
        nuevo.al_imprimir = self._salida_de_programa   # tiempo real: TYPE de los programas
        nuevo.al_terminar = self._fin_de_programa      # y fin de /correr

    def cerrar_backend(self):
        self.backend.cerrar()

    # -- tiempo real ---------------------------------------------------------
    def en_vivo(self, renderable):
        """Imprime desde otro hilo (eventos de la DLL, el hilo del backend). La pantalla
        lo agrega a la salida aunque se esté escribiendo en el prompt."""
        self.consola.print(renderable)

    def _salida_de_programa(self, tarea, texto):
        self.en_vivo(Text.assemble(("▏", "cyan"), (f"t{tarea} " if tarea else "", "dim"), texto))

    def _fin_de_programa(self, resultado):
        if resultado.ok:
            self.en_vivo(self.con_cubo(resultado.texto, "listo", "bold green", brazos="arriba"))
        else:
            self.ultimo_error = resultado.texto
            self.en_vivo(self.con_cubo(resultado.texto, "error", "bold red"))

    # -- presentación --------------------------------------------------------
    def con_cubo(self, mensaje, animo, estilo="", cara=True, **dibujo):
        """Cubo a la izquierda y un mensaje (texto o renderable de rich) a la derecha.
        cara=True dibuja solo la pantalla (4 filas), para mensajes en línea."""
        self.cubo.poner(animo)
        tabla = Table.grid(padding=(0, 2))
        tabla.add_column()
        tabla.add_column(vertical="middle")
        if isinstance(mensaje, str):
            mensaje = Text(mensaje, style=estilo)  # Text: sin interpretar markup
        tabla.add_row(self.cubo.dibujo(cara=cara, **dibujo), mensaje)
        return tabla

    def con_espera(self, mensaje, funcion, *args):
        """Ejecuta algo lento con Cubo pensando y un spinner."""
        self.cubo.poner("pensando")
        if self.pantalla:   # el spinner va en la línea de 'ejecutando' de la pantalla
            antes = self.pantalla.ocupado
            self.pantalla.ocupar(mensaje)
            try:
                return funcion(*args)
            finally:
                self.pantalla.ocupado = antes
        with self.consola.status(mensaje):
            return funcion(*args)

    def en_area(self, vista):
        """Abre una vista (jog, editor) en el área izquierda de la pantalla y espera a
        que se cierre. Sin pantalla, la vista corre como su propia aplicación."""
        return self.pantalla.en_area(vista) if self.pantalla else vista.correr()

    def interrumpir(self):
        """Ctrl+C mientras corre algo."""
        ejecucion.interrumpir(self)

    def banner(self):
        bienvenida.banner(self)

    def mostrar(self, resultado, linea=""):
        if resultado.texto.startswith("Error de comunicación"):
            self.cubo.conexion = "nada"
        if not resultado.texto:
            return
        if not resultado.ok:
            self.mostrar_error(resultado.texto)
            return
        pinza = pinza_de_linea(linea)
        if pinza:
            self.consola.print(self.con_cubo(resultado.texto, "feliz", "green", pinza=pinza))
            return
        estilo = "green" if resultado.tipo == "movimiento" else "white"
        self.cubo.poner("listo" if resultado.tipo == "movimiento" else "normal")
        if self.pantalla:
            self.consola.print(resultado_chat(resultado))
            return
        self.consola.print(Text(resultado.texto, style=estilo))

    def mostrar_error(self, msg):
        self.ultimo_error = msg
        if self.pantalla:   # Cubo ya está en la franja, en error: aquí solo el mensaje
            self.cubo.poner("error")
            self.consola.print(Text(msg, style=ERROR))
            return
        self.consola.print(self.con_cubo(msg, "error", "bold red"))

    def uso(self, texto):
        self.consola.print(Text(f"Uso: {texto}", style="yellow"))

    # -- entrada -------------------------------------------------------------
    def leer(self, continuacion=False) -> str:
        return self.preguntar("...   " if continuacion else "V+ > ")

    def confirmar_en_real(self, linea: str) -> bool:
        """Con el robot real, EXECUTE pide confirmación: corre un programa entero."""
        partes = linea.split(None, 1)
        if not (self.backend.real and partes and partes[0].upper() == "EXECUTE"):
            return True
        vel = self.backend.velocidad
        texto = (f"¿Ejecutar {partes[1] if len(partes) > 1 else ''} en el ROBOT REAL"
                 f"{f' (velocidad del monitor {vel:g}%)' if vel is not None else ''}?")
        if self.confirmar(texto, "el programa entero se ejecuta en el robot"):
            return True
        self.consola.print("[dim]Cancelado.[/]")
        return False

    def preguntar(self, texto):
        """Pregunta abierta (una IP, un nombre): se escribe la respuesta.
        Ctrl+C / Ctrl+D en la pantalla: EOFError, como input()."""
        if self.pantalla:
            respuesta = self.pantalla.preguntar(texto)
            if respuesta is None:
                raise EOFError
            self.consola.print(Text.assemble((texto, TENUE), respuesta))
            return respuesta
        return input(texto)

    def elegir(self, pregunta, opciones, inicial=0):
        """Elegir una opción con las flechas y Enter. Devuelve su valor, o None si se canceló.

        opciones: lista de Opcion(valor, etiqueta, descripcion). Sin terminal interactiva
        (pruebas, tubería) se muestra la lista numerada y se escribe el número o la etiqueta."""
        if self.pantalla:
            valor = self.pantalla.elegir(pregunta, opciones, inicial)
            elegida = next((o for o in opciones if o.valor == valor), None)
            self.consola.print(Text.assemble((pregunta, "bold"), " ",
                                             (f"› {elegida.etiqueta}", "bold cyan") if elegida
                                             else ("› cancelado", "dim")))
            return valor
        for i, o in enumerate(opciones, 1):
            self.consola.print(f"  {i}. {o.etiqueta}" + (f"   [dim]{o.descripcion}[/]" if o.descripcion else ""))
        numeros = " o ".join(str(i) for i in range(1, len(opciones) + 1))
        respuesta = self.preguntar(f"{pregunta} Elige {numeros} (Enter cancela): ").strip().lower()
        if respuesta.isdigit() and 1 <= int(respuesta) <= len(opciones):
            return opciones[int(respuesta) - 1].valor
        sin_tilde = respuesta.replace("í", "i").replace("á", "a").replace("ó", "o")
        for o in opciones:
            if sin_tilde in (o.valor.lower(), o.etiqueta.lower().replace("í", "i").replace("á", "a")):
                return o.valor
        return None

    def confirmar(self, pregunta, detalle_si="", detalle_no=""):
        """Sí / No con las flechas. El cursor empieza en No: confirmar es un paso a propósito."""
        return self.elegir(pregunta, [Opcion("si", "Sí", detalle_si),
                                      Opcion("no", "No", detalle_no or "cancelar")], inicial=1) == "si"

    def leer_programa(self, primera: str) -> str:
        """Lee líneas hasta .END para definir un programa completo."""
        lineas = [primera]
        self.cubo.poner("pensando")
        while True:
            linea = self.leer(continuacion=True)
            lineas.append(linea)
            if linea.strip().upper() == ".END":
                self.cubo.poner("normal")
                return "\n".join(lineas)

    # -- bucle principal -----------------------------------------------------
    def procesar(self, linea) -> bool:
        """Una línea escrita en el prompt. Devuelve False si hay que salir."""
        linea = linea.strip()
        if not linea:
            return True
        if self.pantalla:   # la línea queda en la salida, como en un chat
            self.pantalla.eco(eco_de_linea(linea))
        if linea.startswith("/"):
            return ejecutar_comando(self, linea)
        try:
            if linea.upper().startswith(".PROGRAM"):
                linea = self.leer_programa(linea)
        except (KeyboardInterrupt, EOFError):
            self.cubo.poner("normal")
            self.consola.print("[dim]Programa cancelado.[/]")
            return True
        if not self.confirmar_en_real(linea):
            return True
        try:
            resultado = ejecucion.ejecutar(self, linea)
        except KeyboardInterrupt:
            ejecucion.interrumpir(self)
            return True
        self.mostrar(resultado, linea)
        return True

    def correr(self):
        registro.configurar()   # los tracebacks van al archivo de registro, no a la pantalla
        self.banner()
        if self.pantalla:   # ¿hay una versión nueva? En otro hilo: no demora el arranque
            from .comandos.actualizar import avisar_si_hay_nueva
            threading.Thread(target=avisar_si_hay_nueva, args=(self,), daemon=True).start()
            self.pantalla.correr(al_empezar=(lambda: ejecutar_comando(self, self.inicio)) if self.inicio else None)
        else:
            if self.inicio:
                ejecutar_comando(self, self.inicio)
            while True:
                try:
                    linea = self.leer()
                except KeyboardInterrupt:
                    self.consola.print("[dim](Ctrl+C) Escribe /salir o Ctrl+D para terminar.[/]")
                    continue
                except EOFError:
                    break
                if not self.procesar(linea):
                    break
        self.cerrar_backend()
        if self.pantalla:   # la pantalla ya se cerró: la despedida va a la terminal
            self.consola = Console(highlight=False)
        self.consola.print(self.con_cubo("Sesión terminada. ¡Hasta luego!", "durmiendo", "dim", cara=False))
