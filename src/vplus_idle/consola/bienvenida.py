"""El saludo al arrancar: el banner con Cubo saludando.

Con la pantalla completa Cubo ya está en la franja de arriba, así que solo va el
texto. Sin pantalla, en una terminal, Cubo saluda con el brazo y parpadea.
"""

import time

from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .. import __version__

PRUEBA = ("[dim]Prueba:[/] ENABLE POWER · HERE p1 · SET p2 = TRANS(100,450,200,0,180,0) · "
          "DO MOVE p2 · /ayuda\n")


def animar(idle, cuadros, intervalo, final=None):
    """Muestra una secuencia de renderables. Sin terminal, solo el último."""
    if idle.pantalla or not idle.consola.is_terminal:
        if final is not None:
            idle.consola.print(final)
        return
    with Live(cuadros[0], console=idle.consola, auto_refresh=False) as live:
        for c in cuadros:
            live.update(c, refresh=True)
            time.sleep(intervalo)
        if final is not None:
            live.update(final, refresh=True)


def banner(idle):
    idle.cubo.poner("feliz")
    info = Text()
    info.append(f"V+ IDLE {__version__}\n", style="bold")
    info.append("Consola interactiva para Omron V+ / eV+\n\n", style="dim")
    info.append("Modo actual: ", style="dim")
    info.append("SIMULADOR", style="bold green")

    if idle.pantalla:   # Cubo ya está en la franja de arriba: aquí solo el texto
        idle.consola.print(info)
        idle.consola.print("\n" + PRUEBA)
        idle.cubo.poner("normal")
        return

    def panel(**dibujo):
        cuerpo = Table.grid(padding=(0, 3))
        cuerpo.add_column()
        cuerpo.add_column(vertical="middle")
        cuerpo.add_row(idle.cubo.dibujo(**dibujo), info)
        return Panel(cuerpo, border_style="cyan", padding=(1, 2), expand=False)

    # Saluda con el brazo derecho y parpadea una vez
    pasos = ["saludo", "abajo", "saludo", "abajo", "saludo", "saludo"]
    cuadros = [panel(brazos=b, ojos="cerrado" if i == 4 else None) for i, b in enumerate(pasos)]
    animar(idle, cuadros, 0.18, final=panel())
    idle.cubo.poner("normal")
    idle.consola.print(PRUEBA)
