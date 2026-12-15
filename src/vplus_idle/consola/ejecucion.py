"""Ejecutar una línea en el backend sin congelar la consola.

Sin pantalla completa, el backend corre en un hilo; mientras tanto Cubo se anima.
Si responde rápido (como el simulador) no se muestra la animación para no parpadear.
Con la pantalla completa la línea ya corre en un hilo de trabajo (pantalla.py).
"""

import threading
import time

from rich.live import Live
from rich.text import Text

from ..backends import BackendAce, Resultado

ESPERA_ANTES_DE_ANIMAR = 0.15  # s
INTERVALO_CUADRO = 0.15        # s


def cuadro_trabajando(idle, linea, n, segundos):
    """Un cuadro de la animación: el LED parpadea y Cubo pestañea de vez en cuando."""
    info = Text()
    info.append("Ejecutando ", style="dim")
    info.append(linea.splitlines()[0][:60], style="bold")
    info.append(f"\n{'·' * (n % 4)}{' ' * (3 - n % 4)} {segundos:4.1f} s", style="yellow")
    pose = getattr(idle.backend, "pose", None)
    if pose and isinstance(idle.backend, BackendAce):   # posición en vivo (la lee el hilo de la barra)
        info.append("\n" + "  ".join(f"{e} {v:8.2f}" for e, v in zip("XYZ", pose[:3])), style="cyan")
    return idle.con_cubo(
        info, "trabajando", cara=False,
        led_encendido=n % 2 == 0,
        ojos="cerrado" if n % 12 == 11 else None,
    )


def ejecutar(idle, linea) -> Resultado:
    """Manda la línea al backend en un hilo y anima a Cubo mientras espera."""
    caja = {}

    def trabajo():
        try:
            caja["r"] = idle.backend.ejecutar(linea)
        except Exception as e:  # noqa: BLE001 - se muestra al usuario
            caja["r"] = Resultado(f"Error inesperado: {e}", ok=False, tipo="error")

    idle.cubo.poner("trabajando")
    if idle.pantalla:
        # Ya estamos en el hilo de trabajo: la pantalla muestra 'ejecutando' y el panel
        # del robot sigue la posición en vivo.
        idle.pantalla.ocupar(linea.splitlines()[0])
        trabajo()
        return caja["r"]
    hilo = threading.Thread(target=trabajo, daemon=True)
    hilo.start()
    hilo.join(ESPERA_ANTES_DE_ANIMAR)
    if hilo.is_alive() and idle.consola.is_terminal:
        t0, n = time.time(), 0
        with Live(cuadro_trabajando(idle, linea, 0, 0.0), console=idle.consola,
                  transient=True, auto_refresh=False) as live:
            while hilo.is_alive():
                hilo.join(INTERVALO_CUADRO)
                n += 1
                live.update(cuadro_trabajando(idle, linea, n, time.time() - t0), refresh=True)
    hilo.join()
    return caja["r"]


def interrumpir(idle):
    """Ctrl+C mientras corre un comando: con el robot real, PANIC (para ya); con el
    emulador, ABORT 0 (para al terminar el movimiento actual)."""
    idle.cubo.poner("normal")
    if isinstance(idle.backend, BackendAce) and idle.backend.real:
        try:
            idle.backend.panico()
            idle.consola.print("[bold yellow](Ctrl+C) PANIC enviado: el robot se detuvo. La potencia sigue "
                               "encendida; revisa la celda antes de seguir.[/]")
        except Exception as e:  # noqa: BLE001
            idle.mostrar_error(f"No pude mandar PANIC: {e}. ¡Usa el paro de emergencia!")
    elif isinstance(idle.backend, BackendAce):
        try:
            idle.backend.detener()
            idle.consola.print("[yellow](Ctrl+C) ABORT 0 enviado: el robot se detiene al terminar "
                               "el movimiento actual. Para parar ya: /panico o el paro físico.[/]")
        except Exception as e:  # noqa: BLE001
            idle.mostrar_error(f"No pude mandar ABORT 0: {e}. ¡Usa el paro de emergencia!")
    else:
        idle.consola.print("[yellow](Ctrl+C) Comando interrumpido.[/]")
