"""El modo pasos: cada pulsación es un movimiento corto y exacto (DRIVE en articular,
MOVES en mundo), en otro hilo para que la pantalla siga respondiendo."""

import threading

from .errores import primera_linea
from .niveles import GIRO_POR_PASO
from .teclas import NOMBRE_EJE


class Pasos:
    """Parte de Jog (area.py)."""

    # Lo que pone Jog.__init__ y se usa aquí
    backend: object
    en_hilo: bool
    mensaje: tuple
    moviendo: bool
    movimientos: int
    _en_jog: bool
    _candado: threading.Lock
    _hilo_paso: threading.Thread | None

    def mover(self, eje, signo):
        if self.moviendo and not self._en_jog:   # un paso en curso (el continuo se cierra abajo)
            return
        v = self.valor_nivel
        self.moviendo = True

        def trabajo():
            try:
                with self._candado:
                    self._cerrar_continuo()     # idle.jog tiene el robot: se lo devuelve a la consola
                    if eje.startswith("j"):
                        self.backend.mover_articulacion(int(eje[1:]), v * signo)
                        hecho = f"J{eje[1:]} {v * signo:+g}"
                    elif eje == "droll":
                        self.backend.mover_relativo(droll=GIRO_POR_PASO[v] * signo)
                        hecho = f"giro {GIRO_POR_PASO[v] * signo:+g}°"
                    else:
                        self.backend.mover_relativo(**{eje: v * signo})
                        hecho = f"{NOMBRE_EJE[eje]} {v * signo:+g} mm"
                self.movimientos += 1
                self.mensaje = ("ok", hecho)
            except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia...
                self.mensaje = ("error", primera_linea(e))
            finally:
                self.moviendo = False
                self._refrescar()

        if self.en_hilo:
            self._hilo_paso = threading.Thread(target=trabajo, daemon=True)
            self._hilo_paso.start()
        else:
            trabajo()
