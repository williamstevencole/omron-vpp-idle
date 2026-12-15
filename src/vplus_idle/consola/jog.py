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
"""

import threading
import time

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style

ESTILO_JOG = Style.from_dict({
    "titulo": "bold #5fd7ff",
    "eje": "#6c7086",
    "valor": "bold",
    "elegida": "bold reverse #5fd7ff",
    "paso": "bold #ffd75f",
    "ok": "#87ff87",
    "error": "#ff5f5f bold",
    "moviendo": "#ffd75f bold",
    "ayuda": "#6c7086",
    "tecla": "bold #c8c8c8",
})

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

# Mundo: tecla -> (eje, signo)
TECLAS_MUNDO = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}


def nombre_eje(eje):
    return f"J{eje[1:]}" if eje.startswith("j") else NOMBRE_EJE[eje]


class Jog:
    def __init__(self, backend, titulo="", real=False, en_hilo=True, input=None, output=None,
                 pantalla_completa=False):
        self.backend = backend
        self.titulo = titulo
        self.real = real
        self.articular = hasattr(backend, "mover_articulacion")
        self.n_juntas = len(getattr(backend, "juntas", None) or ()) or 6
        self.junta = 1
        self.i_nivel = 0
        self.continuo_posible = hasattr(backend, "jog_mover")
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
        self._hilo_paso = None
        self._vivo = threading.Event()
        self.app = Application(
            layout=Layout(Window(FormattedTextControl(self._dibujar, show_cursor=False),
                                 dont_extend_height=True)),
            key_bindings=self._teclas(),
            style=ESTILO_JOG,
            full_screen=pantalla_completa,
            erase_when_done=True,
            refresh_interval=0.2,
            input=input,
            output=output,
        )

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
    def nivel(self):
        v = self.valor_nivel
        if self.continuo:
            monitor = getattr(self.backend, "velocidad", None)
            if isinstance(monitor, (int, float)) and monitor > 0:
                return f"velocidad {v} % del monitor (≈{v * monitor / 100:g} % real)"
            return f"velocidad {v} %"
        if self.articular:
            return f"paso {v}° (mm si la articulación es lineal)"
        return f"paso {v} mm / {GIRO_POR_PASO[v]}°"

    def _saludo(self):
        if self.articular:
            texto = "Elige la articulación con su número y muévela con ↑/↓."
        else:
            texto = "Muévete con las flechas y PgUp/PgDn."
        if self.continuo:
            texto += " Mantén la tecla; suéltala para parar."
        self.mensaje = ("", texto)

    # -- dibujo ---------------------------------------------------------------
    def _dibujar(self):
        sistema = "articular" if self.articular else "mundo"
        modo = "continuo" if self.continuo else "pasos"
        p = [("class:titulo", f" JOG {sistema} · {modo}"),
             ("class:eje", f"  {self.titulo}\n" if self.titulo else "\n")]
        if self.articular:
            juntas = getattr(self.backend, "juntas", None) or ()
            for i in range(1, self.n_juntas + 1):
                valor = f"{juntas[i - 1]:9.3f}" if i <= len(juntas) else "        ?"
                estilo = "class:elegida" if i == self.junta else "class:valor"
                p += [("class:eje", "  "), (estilo, f"J{i}"), ("class:valor", valor)]
        else:
            pose = getattr(self.backend, "pose", None) or ()
            for e, v in zip(("X", "Y", "Z", "yaw", "pitch", "roll"), pose):
                p += [("class:eje", f"  {e} "), ("class:valor", f"{v:9.3f}")]
            if not pose:
                p.append(("class:eje", "  (posición desconocida)"))
        p += [("", "\n  "), ("class:paso", self.nivel), ("", "   ")]
        if self.moviendo:
            texto = "moviendo…"
            if self.continuo and self.tecla:
                texto = f"moviendo {nombre_eje(self.tecla[0])}{'+' if self.tecla[1] > 0 else '−'}…"
            p.append(("class:moviendo", texto))
        else:
            p.append((f"class:{self.mensaje[0]}" if self.mensaje[0] else "class:ayuda", self.mensaje[1]))
        p.append(("", "\n"))
        if self.aviso:
            p += [("class:error", f"  {self.aviso}"), ("", "\n")]
        if self.articular:
            ayuda = [(f"1-{self.n_juntas}", "articulación"), ("↑/↓", "mover"), ("←/→", "otra articulación")]
        else:
            ayuda = [("←/→", "X"), ("↑/↓", "Y"), ("PgUp/PgDn", "Z"), (",/.", "giro")]
        ayuda += [("+/-", "velocidad" if self.continuo else "paso"), ("Espacio", "parar")]
        if self.continuo_posible:
            ayuda.append(("M", "pasos" if self.continuo else "continuo"))
        if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
            ayuda.append(("Tab", "mundo" if self.articular else "articular"))
        ayuda.append(("Esc", "salir"))
        for tecla, que in ayuda:
            p += [("class:tecla", f"  {tecla}"), ("class:ayuda", f" {que}")]
        return p

    # -- teclas ---------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()

        for tecla, (eje, signo) in TECLAS_MUNDO.items():
            @kb.add(tecla)
            def _tecla(event, tecla=tecla, eje=eje, signo=signo):
                if not self.articular:
                    self.pulsar(eje, signo)
                elif tecla in ("up", "pageup"):
                    self.pulsar(f"j{self.junta}", 1)
                elif tecla in ("down", "pagedown"):
                    self.pulsar(f"j{self.junta}", -1)
                elif tecla in ("right", "left"):
                    self.elegir_junta(self.junta + (1 if tecla == "right" else -1))

        for n in range(1, 10):
            @kb.add(str(n))
            def _numero(event, n=n):
                if self.articular:
                    self.elegir_junta(n)

        @kb.add("+")
        @kb.add("=")
        def _mas(event):
            self.cambiar_nivel(1)

        @kb.add("-")
        def _menos(event):
            self.cambiar_nivel(-1)

        @kb.add(" ")
        def _parar(event):
            self.soltar()

        @kb.add("m")
        def _modo(event):
            if self.continuo_posible:
                self.soltar()
                self.continuo = not self.continuo
                self.i_nivel = 0
                if self.continuo:
                    self.aviso = ""             # reintenta: la próxima tecla vuelve a probar
                self.mensaje = ("", "Continuo: mantén la tecla para mover." if self.continuo
                                else "Pasos: cada pulsación es un movimiento corto.")

        @kb.add("tab")
        def _sistema(event):
            if hasattr(self.backend, "mover_relativo") and hasattr(self.backend, "mover_articulacion"):
                self.soltar()
                self.articular = not self.articular
                self.i_nivel = 0
                self._saludo()

        @kb.add("escape", eager=True)
        @kb.add("q")
        @kb.add("c-c")
        @kb.add("c-d")
        def _salir(event):
            self.soltar()
            event.app.exit(result=self.movimientos)

        return kb

    def elegir_junta(self, n):
        if 1 <= n <= self.n_juntas:
            self.soltar()
            self.junta = n
            self.mensaje = ("", f"Articulación J{n}: ↑/↓ para moverla.")

    def cambiar_nivel(self, delta):
        self.soltar()
        self.i_nivel = max(0, min(len(self.niveles) - 1, self.i_nivel + delta))
        self.mensaje = ("", self.nivel.capitalize())

    # -- modo continuo --------------------------------------------------------
    def pulsar(self, eje, signo, ahora=None):
        ahora = time.monotonic() if ahora is None else ahora
        if not self.continuo:
            self.mover(eje, signo)
            return
        if self.tecla == (eje, signo):
            self.limite = ahora + ESPERA_REPETICION      # sigue apretada
        else:
            self.tecla = (eje, signo)                    # tecla nueva (o cambio de dirección)
            self.limite = ahora + ESPERA_PRIMERA

    def soltar(self):
        self.tecla = None
        self.limite = 0.0

    def tick(self, ahora=None):
        """Lo llama el hilo del jog cada INTERVALO: mueve o detiene según la tecla."""
        ahora = time.monotonic() if ahora is None else ahora
        with self._candado:
            if self.tecla and ahora <= self.limite:
                eje, signo = self.tecla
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
                self.tecla = None
                self._detener()
                self.movimientos += 1
                self.mensaje = ("ok", "Detenido.")
        if self.app.is_running:
            self.app.invalidate()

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
            self.tick()
            time.sleep(INTERVALO)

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
                if self.app.is_running:
                    self.app.invalidate()

        if self.en_hilo:
            self._hilo_paso = threading.Thread(target=trabajo, daemon=True)
            self._hilo_paso.start()
        else:
            trabajo()

    # -- correr ---------------------------------------------------------------
    def correr(self) -> int:
        """Abre el panel. Devuelve cuántos movimientos se hicieron."""
        hilo = None
        if self.en_hilo and self.continuo_posible:
            self._vivo.set()
            hilo = threading.Thread(target=self._bucle, daemon=True)
            hilo.start()
        try:
            return self.app.run()
        finally:
            self._vivo.clear()
            if hilo:
                hilo.join()
            if self._hilo_paso:
                self._hilo_paso.join()
            self.terminar()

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
