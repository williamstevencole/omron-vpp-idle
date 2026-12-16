"""Modo jog: mover el robot con el teclado viendo la posición en vivo.

Dos sistemas (Tab cambia):
- articular (por defecto): se elige una articulación con su número (1-6) y se
  mueve con ↑/↓. Es lo más simple en un brazo de 6 ejes (Viper): no hay que
  pensar en coordenadas ni se choca con los límites de la orientación.
- mundo: X, Y, Z y giro de la herramienta con las flechas y PgUp/PgDn.

Dos modos de movimiento (M cambia):
- continuo: mientras la tecla está apretada el robot se mueve; al soltarla para.
- pasos: cada pulsación es un movimiento corto y exacto (DRIVE en articular,
  MOVES en mundo).

+/- cambian la velocidad (continuo) o el tamaño del paso (pasos).

La terminal no avisa cuando se suelta una tecla: se nota porque dejan de llegar las
repeticiones automáticas del teclado. Por eso, en modo continuo, el robot sigue
mientras lleguen repeticiones y para poco después de la última.

Dónde se ve: Jog es una vista de la pantalla (cumple vistas.Vista, idle.en_area): se
dibuja en el área izquierda, bajo la franja de Cubo, con el panel del robot a la
derecha. Sin pantalla (pruebas, tubería) idle.en_area llama correr(), que abre una
aplicación propia con el mismo contenedor.

Este archivo tiene el estado, los hilos y las llamadas al backend; el dibujo y las
teclas están en jog_vista.py.
"""

import logging
import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.layout import Layout, Window

from ..backends import Capacidad
from ..vistas import EstadoBanda
from . import jog_vista
from .jog_vista import ESTILO_JOG, NOMBRE_EJE, nombre_eje

_log = logging.getLogger("vplus_idle.jog")

# Modo continuo: cuánto se espera una repetición de la tecla antes de dar por hecho
# que se soltó. La primera repetición tarda más (el retardo del teclado, ~0,5 s).
ESPERA_PRIMERA = 0.55     # s
ESPERA_REPETICION = 0.15  # s
INTERVALO = 0.05          # s entre llamadas al controlador (mantiene vivo el jog)

# Niveles que se eligen con +/-; con el robot real no se ofrece el último.
VELOCIDADES = [10, 20, 35, 50, 75, 100]   # % de la velocidad del monitor (continuo).
# Con la aceleración de fábrica, más de 25 % forzaba al Viper: idle.jog la baja (ACCEL).
PASOS_ARTICULAR = [1, 5, 15]        # grados (mm si la articulación es lineal)
PASOS_MUNDO = [1, 10, 50]           # mm (grados para el giro: 1, 5, 15)
GIRO_POR_PASO = {1: 1, 10: 5, 50: 15}


class Jog:
    def __init__(self, backend, real=False, en_hilo=True, input=None, output=None):
        self.backend = backend
        self.real = real
        self.articular = Capacidad.JOG_ARTICULAR in backend.capacidades
        self.n_juntas = len(backend.juntas or ()) or 6
        self.junta = 1
        self.i_nivel = 0
        self.continuo_posible = Capacidad.JOG_CONTINUO in backend.capacidades
        self.continuo = self.continuo_posible
        self.aviso = ""            # por qué no hay jog continuo (queda fijo en el panel)
        self.en_hilo = en_hilo
        self.moviendo = False
        self.movimientos = 0
        self.mensaje = ("", "")
        self._saludo()
        # modo continuo
        self.tecla = None          # (eje, signo) apretada
        self.limite = 0.0          # hasta cuándo seguir sin una nueva repetición
        self._en_jog = False       # el controlador está en jog
        self._usado = False        # se usó el jog continuo (hay que terminarlo al salir)
        self._candado = threading.Lock()   # una sola llamada al backend a la vez
        # tecla y limite los escriben las teclas (hilo de prompt_toolkit) y el hilo del
        # jog: se leen y cambian juntos con este candado, que nunca espera al backend.
        self._candado_tecla = threading.Lock()
        self._hilo = None          # el que llama a tick() cada INTERVALO
        self._hilo_paso = None
        self._vivo = threading.Event()
        # vista
        self.al_terminar = None    # lo asigna la pantalla (idle.en_area)
        self.app = None            # la aplicación propia de correr(), sin pantalla
        self.app_visible = None    # la aplicación que dibuja el jog (para invalidar)
        self._input, self._output = input, output
        self._ventana = Window(jog_vista.Lienzo(self), style="class:jog-area", wrap_lines=False)
        self._kb = jog_vista.teclas(self)

    # -- vista (contrato de idle.en_area) ---------------------------------------
    def contenedor(self):
        return self._ventana

    def teclas(self):
        return self._kb

    def foco(self):
        return self._ventana

    def estilo(self):
        return ESTILO_JOG

    def banda(self) -> EstadoBanda:
        """Lo que dice la franja de Cubo mientras el jog está abierto."""
        titular = (f"Jog {'articular' if self.articular else 'mundo'}, "
                   f"{'continuo' if self.continuo else 'pasos'}")
        tecla = self.tecla          # una sola lectura: el hilo del jog puede borrarla
        if self.moviendo:
            if self.continuo and tecla:
                eje, signo = tecla
                return EstadoBanda("trabajando", titular,
                                   f"Moviendo {nombre_eje(eje)} en {'+' if signo > 0 else '−'}",
                                   "Suelta la tecla para parar.")
            return EstadoBanda("trabajando", titular, "Moviendo…", "Espacio lo detiene.")
        return EstadoBanda("error" if self.mensaje[0] == "error" else "normal", titular,
                           self.mensaje[1], "Esc vuelve a la consola.")

    def al_abrir(self):
        """Pone en marcha el hilo del jog continuo."""
        if self.en_hilo and self.continuo_posible and self._hilo is None:
            self._vivo.set()
            self._hilo = threading.Thread(target=self._bucle, daemon=True)
            self._hilo.start()

    def al_cerrar(self):
        """Para los hilos y, si el robot quedó en jog, lo devuelve a la consola.

        Se puede llamar desde cualquier hilo (la pantalla lo hace fuera del de
        prompt_toolkit): solo espera a los hilos y habla con el backend; para redibujar
        usa app.invalidate(), que es seguro entre hilos."""
        self._vivo.clear()
        actual = threading.current_thread()
        hilo, self._hilo = self._hilo, None
        if hilo is not None and hilo is not actual:
            hilo.join()
        paso, self._hilo_paso = self._hilo_paso, None
        if paso is not None and paso is not actual:
            paso.join()
        self.terminar()

    def salir(self):
        """Esc: suelta la tecla y cierra la vista con los movimientos hechos."""
        self.soltar()
        self._terminar(self.movimientos)

    def _terminar(self, resultado):
        """Cierra la vista: avisa a la pantalla o sale de la aplicación propia."""
        if self.al_terminar is not None:
            self.al_terminar(resultado)
        elif self.app is not None and self.app.is_running:
            self.app.exit(result=resultado)

    def _refrescar(self):
        """Pide redibujar (se llama desde los hilos del jog)."""
        for app in (self.app, self.app_visible):
            if app is not None and app.is_running:
                app.invalidate()
                return

    def ancho_terminal(self) -> int:
        """Sin área (dibujo suelto, pruebas): las columnas de la terminal, menos una."""
        try:
            columnas = self._output.get_size().columns
        except Exception:  # noqa: BLE001 - sin salida (pruebas)
            columnas = 80
        return max(40, columnas - 1)

    # -- estado ---------------------------------------------------------------
    @property
    def niveles(self):
        if self.continuo:
            # Es un % de la velocidad del monitor, que con el robot real ya arranca baja
            # (10 %): se ofrecen todas. El tope lo pone /velocidad.
            return VELOCIDADES
        n = PASOS_ARTICULAR if self.articular else PASOS_MUNDO
        return n[:-1] if self.real else n

    @property
    def valor_nivel(self):
        return self.niveles[min(self.i_nivel, len(self.niveles) - 1)]

    @property
    def giro_del_paso(self):
        """En mundo y pasos: grados que gira la herramienta en cada paso."""
        return GIRO_POR_PASO[self.valor_nivel]

    @property
    def nivel(self):
        v = self.valor_nivel
        if self.continuo:
            monitor = self.backend.velocidad
            if isinstance(monitor, (int, float)) and monitor > 0:
                return f"velocidad {v} % del monitor (≈{v * monitor / 100:g} % real)"
            return f"velocidad {v} %"
        if self.articular:
            return f"paso {v}° (mm si la articulación es lineal)"
        return f"paso {v} mm / {self.giro_del_paso}°"

    def dos_sistemas(self) -> bool:
        """Si el backend sabe mover en articulaciones y en mundo (Tab cambia entre ellos)."""
        return {Capacidad.JOG_ARTICULAR, Capacidad.JOG_MUNDO} <= self.backend.capacidades

    def _saludo(self):
        if self.articular:
            texto = "Elige la articulación con su número y muévela con ↑/↓."
        else:
            texto = "Muévete con las flechas y PgUp/PgDn."
        if self.continuo:
            texto += " Mantén la tecla; suéltala para parar."
        self.mensaje = ("", texto)

    # -- lo que hacen las teclas (jog_vista.teclas) ---------------------------
    def elegir_junta(self, n):
        if 1 <= n <= self.n_juntas:
            self.soltar()
            self.junta = n
            self.mensaje = ("", f"Articulación J{n}: ↑/↓ para moverla.")

    def cambiar_nivel(self, delta):
        self.soltar()
        self.i_nivel = max(0, min(len(self.niveles) - 1, self.i_nivel + delta))
        self.mensaje = ("", self.nivel.capitalize())

    def cambiar_modo(self):
        """M: continuo ↔ pasos."""
        if self.continuo_posible:
            self.soltar()
            self.continuo = not self.continuo
            self.i_nivel = 0
            if self.continuo:
                self.aviso = ""             # reintenta: la próxima tecla vuelve a probar
            self.mensaje = ("", "Continuo: mantén la tecla para mover." if self.continuo
                            else "Pasos: cada pulsación es un movimiento corto.")

    def cambiar_sistema(self):
        """Tab: articular ↔ mundo."""
        if self.dos_sistemas():
            self.soltar()
            self.articular = not self.articular
            self.i_nivel = 0
            self._saludo()

    # -- modo continuo --------------------------------------------------------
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
                    self.mensaje = ("error", _primera_linea(e))
                    if not isinstance(e, ValueError):
                        self.aviso = f"El jog continuo se detuvo: {_motivo(e)}"
                    if not self._usado and self.continuo_posible and not isinstance(e, ValueError):
                        # El controlador no aceptó el jog continuo: se devuelve el robot
                        # a la tarea 0 y se sigue en pasos
                        try:
                            self.backend.jog_terminar()
                        except Exception:  # noqa: BLE001
                            pass
                        self.continuo = False
                        self.i_nivel = 0
                        self.aviso = f"Jog continuo no disponible: {_motivo(e)}"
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
                self.mensaje = ("error", _primera_linea(e))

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
        self.mensaje = ("error", _primera_linea(e))
        self.aviso = f"El jog continuo se detuvo: {_motivo(e)}"
        try:
            self._refrescar()
        except Exception:  # noqa: BLE001
            pass

    # -- modo pasos -----------------------------------------------------------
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
                self.mensaje = ("error", _primera_linea(e))
            finally:
                self.moviendo = False
                self._refrescar()

        if self.en_hilo:
            self._hilo_paso = threading.Thread(target=trabajo, daemon=True)
            self._hilo_paso.start()
        else:
            trabajo()

    # -- correr ---------------------------------------------------------------
    def correr(self) -> int:
        """Sin pantalla: abre el jog con su propia aplicación. Devuelve cuántos
        movimientos se hicieron."""
        self.al_abrir()
        try:
            self.app = Application(
                layout=Layout(self.contenedor(), focused_element=self.foco()),
                key_bindings=self.teclas(),
                style=ESTILO_JOG,
                erase_when_done=True,
                refresh_interval=0.2,
                input=self._input,
                output=self._output,
            )
            return self.app.run()
        finally:
            self.al_cerrar()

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


def _motivo(e) -> str:
    """El error completo en una línea, para diagnosticar."""
    return " ".join(str(e).split())[:300] or type(e).__name__


def _primera_linea(e) -> str:
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:110]
