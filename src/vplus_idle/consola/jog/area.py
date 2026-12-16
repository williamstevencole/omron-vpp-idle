"""Jog: la vista que arma el estado (niveles.py), los dos modos de movimiento
(continuo.py, pasos.py), el dibujo (vista.py) y las teclas (teclas.py)."""

import threading

from prompt_toolkit.application import Application
from prompt_toolkit.layout import Layout, Window

from ...backends import Capacidad
from ...vistas import EstadoBanda
from ..estilos import ESTILO_JOG
from .continuo import Continuo
from .niveles import Niveles
from .pasos import Pasos
from . import teclas as _teclas
from .teclas import nombre_eje
from .vista import Lienzo


class Jog(Niveles, Continuo, Pasos):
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
        self._ventana = Window(Lienzo(self), style="class:jog-area", wrap_lines=False)
        self._kb = _teclas.teclas(self)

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
