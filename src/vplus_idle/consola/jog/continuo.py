"""El jog continuo: mientras la tecla está apretada el robot se mueve.

La terminal no avisa cuando se suelta una tecla: se nota porque dejan de llegar las
repeticiones automáticas del teclado. Por eso el robot sigue mientras lleguen
repeticiones y para poco después de la última. Un hilo llama a tick() cada INTERVALO
(eso mantiene vivo el jog en el controlador); _candado deja una sola llamada al
backend a la vez.
"""

import logging
import threading
import time

from .errores import motivo, primera_linea

_log = logging.getLogger("vplus_idle.jog")

# Cuánto se espera una repetición de la tecla antes de dar por hecho que se soltó.
# La primera repetición tarda más (el retardo del teclado, ~0,5 s).
ESPERA_PRIMERA = 0.55     # s
ESPERA_REPETICION = 0.22  # s
INTERVALO = 0.05          # s entre llamadas al controlador (mantiene vivo el jog)


class Continuo:
    """Parte de Jog (area.py), que crea los candados, los hilos y el estado de la tecla."""

    # Lo que pone Jog.__init__ y se usa aquí
    backend: object
    continuo: bool
    continuo_posible: bool
    i_nivel: int
    aviso: str
    mensaje: tuple
    moviendo: bool
    movimientos: int
    tecla: tuple | None
    limite: float
    _en_jog: bool
    _usado: bool
    _candado: threading.Lock
    _candado_tecla: threading.Lock
    _vivo: threading.Event

    def pulsar(self, eje, signo, ahora=None):
        ahora = time.monotonic() if ahora is None else ahora
        if not self.continuo:
            self.mover(eje, signo)
            return
        with self._candado_tecla:
            if self.tecla == (eje, signo):
                self.limite = ahora + ESPERA_REPETICION      # sigue apretada
            else:
                self.tecla = (eje, signo)                    # tecla nueva (o cambio de dirección)
                self.limite = ahora + ESPERA_PRIMERA

    def soltar(self):
        with self._candado_tecla:
            self.tecla = None
            self.limite = 0.0

    def _leer_tecla(self):
        """(tecla, limite) leídos juntos: soltar() puede correr en otro hilo."""
        with self._candado_tecla:
            return self.tecla, self.limite

    def _olvidar_tecla(self, tecla):
        """Borra la tecla solo si sigue siendo `tecla` (no una apretada recién)."""
        with self._candado_tecla:
            if self.tecla == tecla:
                self.tecla = None
                self.limite = 0.0

    def tick(self, ahora=None):
        """Lo llama el hilo del jog cada INTERVALO: mueve o detiene según la tecla."""
        ahora = time.monotonic() if ahora is None else ahora
        with self._candado:
            tecla, limite = self._leer_tecla()
            if tecla and ahora <= limite:
                eje, signo = tecla
                try:
                    self.backend.jog_mover(eje, signo, self.valor_nivel)
                    self._en_jog = self._usado = self.moviendo = True
                except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia, límite...
                    self.soltar()
                    self._detener()
                    self.mensaje = ("error", primera_linea(e))
                    if not isinstance(e, ValueError):
                        self.aviso = f"El jog continuo se detuvo: {motivo(e)}"
                    if not self._usado and self.continuo_posible and not isinstance(e, ValueError):
                        # El controlador no aceptó el jog continuo: se devuelve el robot
                        # a la tarea 0 y se sigue en pasos
                        try:
                            self.backend.jog_terminar()
                        except Exception:  # noqa: BLE001
                            pass
                        self.continuo = False
                        self.i_nivel = 0
                        self.aviso = f"Jog continuo no disponible: {motivo(e)}"
                        self.mensaje = ("", "Sigo en modo pasos. M reintenta el continuo.")
            elif self._en_jog:
                self._olvidar_tecla(tecla)
                self._detener()
                self.movimientos += 1
                self.mensaje = ("ok", "Detenido.")
        self._refrescar()

    def _detener(self):
        self.moviendo = False
        if self._en_jog:
            self._en_jog = False
            try:
                self.backend.jog_detener()
            except Exception as e:  # noqa: BLE001
                self.mensaje = ("error", primera_linea(e))

    def _bucle(self):
        while self._vivo.is_set():
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001 - un fallo no debe matar el hilo
                self._fallo_inesperado(e)
            time.sleep(INTERVALO)

    def _fallo_inesperado(self, e):
        """Un error que tick() no esperaba: para el robot, lo muestra y el jog sigue
        respondiendo (si el hilo muriera, la franja quedaría en «Moviendo…»)."""
        _log.exception("Error inesperado en el hilo del jog")
        self.soltar()
        try:
            with self._candado:
                self._detener()
        except Exception:  # noqa: BLE001
            _log.exception("No se pudo detener el jog")
        self.moviendo = False
        self.mensaje = ("error", primera_linea(e))
        self.aviso = f"El jog continuo se detuvo: {motivo(e)}"
        try:
            self._refrescar()
        except Exception:  # noqa: BLE001
            pass

    def terminar(self):
        """Para el robot si quedó en jog y lo devuelve al control de programa."""
        with self._candado:
            self.soltar()
            self._cerrar_continuo()

    def _cerrar_continuo(self):
        """Si hubo jog continuo, lo termina (el robot vuelve a la consola). Con el candado."""
        self._detener()
        if self._usado:
            self._usado = False
            self.backend.jog_terminar()
