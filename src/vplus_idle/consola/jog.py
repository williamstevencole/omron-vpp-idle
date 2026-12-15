"""Modo jog: mover el robot con el teclado viendo la posición en vivo.

Dos modos (M cambia de uno a otro):

- continuo: mientras la flecha está apretada el robot se mueve sin parar, como con
  el pendant; al soltarla se detiene. 1/2/3 eligen la velocidad (% de la velocidad
  manual del controlador).
- pasos: cada pulsación es un movimiento recto corto (1, 10 o 50 mm). Sirve para
  avanzar una distancia exacta.

    ←/→  X−/X+      ↑/↓  Y+/Y−      PgUp/PgDn (o W/S)  Z+/Z−
    ,/.  girar      Espacio  parar      M  modo      Esc/Q  salir

La terminal no avisa cuando se suelta una tecla: se nota porque dejan de llegar las
repeticiones automáticas del teclado. Por eso, en modo continuo, el robot sigue
mientras lleguen repeticiones y para poco después de la última.
"""

import threading
import time
from dataclasses import dataclass

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style

ESTILO_JOG = Style.from_dict({
    "titulo": "bold #5fd7ff",
    "eje": "#6c7086",
    "valor": "bold",
    "paso": "bold #ffd75f",
    "ok": "#87ff87",
    "error": "#ff5f5f bold",
    "moviendo": "#ffd75f bold",
    "ayuda": "#6c7086",
    "tecla": "bold #c8c8c8",
})

# Modo continuo: cuánto se espera una repetición de la tecla antes de dar por hecho
# que se soltó. La primera repetición tarda más (el retardo del teclado, ~0,5 s).
ESPERA_PRIMERA = 0.55   # s
ESPERA_REPETICION = 0.15  # s
INTERVALO = 0.05        # s entre llamadas al controlador (mantiene vivo el jog)


@dataclass
class Paso:
    mm: float
    grados: float

    def __str__(self):
        return f"{self.mm:g} mm / {self.grados:g}°"


PASOS = [Paso(1, 1), Paso(10, 5), Paso(50, 15)]
PASOS_REAL = PASOS[:2]          # con el robot real no se ofrece el paso de 50 mm
VELOCIDADES = [5, 20, 50]       # % de la velocidad manual del controlador
VELOCIDADES_REAL = [5, 20]

# tecla -> (eje, signo)
TECLAS = {
    "right": ("dx", 1), "left": ("dx", -1),
    "up": ("dy", 1), "down": ("dy", -1),
    "pageup": ("dz", 1), "pagedown": ("dz", -1), "w": ("dz", 1), "s": ("dz", -1),
    ".": ("droll", 1), ",": ("droll", -1),
}
NOMBRE_EJE = {"dx": "X", "dy": "Y", "dz": "Z", "droll": "giro"}


class Jog:
    def __init__(self, backend, titulo="", real=False, en_hilo=True, input=None, output=None):
        self.backend = backend
        self.titulo = titulo
        self.pasos = PASOS_REAL if real else PASOS
        self.velocidades = VELOCIDADES_REAL if real else VELOCIDADES
        self.i_nivel = 0
        self.continuo_posible = hasattr(backend, "jog_mover")
        self.continuo = self.continuo_posible
        self.en_hilo = en_hilo
        self.pose = tuple(getattr(backend, "pose", None) or ())
        self.moviendo = False
        self.movimientos = 0
        self.mensaje = ("", "Mantén una flecha para mover; suéltala para parar." if self.continuo
                        else "Cada flecha es un paso.")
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
            full_screen=False,
            erase_when_done=True,
            refresh_interval=0.2,
            input=input,
            output=output,
        )

    @property
    def niveles(self):
        return self.velocidades if self.continuo else self.pasos

    @property
    def nivel(self):
        n = self.niveles[min(self.i_nivel, len(self.niveles) - 1)]
        return f"velocidad {n} %" if self.continuo else f"paso {n}"

    # -- dibujo ---------------------------------------------------------------
    def _dibujar(self):
        modo = "continuo" if self.continuo else "pasos"
        p = [("class:titulo", f" JOG cartesiano · {modo}"),
             ("class:eje", f"  {self.titulo}\n" if self.titulo else "\n")]
        etiquetas = ("X", "Y", "Z", "yaw", "pitch", "roll")
        if self.pose:
            for e, v in zip(etiquetas, self.pose):
                p += [("class:eje", f"  {e} "), ("class:valor", f"{v:9.3f}")]
        else:
            p.append(("class:eje", "  (posición desconocida)"))
        p += [("", "\n  "), ("class:paso", self.nivel), ("", "   ")]
        if self.moviendo:
            texto = f"moviendo {NOMBRE_EJE[self.tecla[0]]}{'+' if self.tecla[1] > 0 else '−'}…" \
                if self.continuo and self.tecla else "moviendo…"
            p.append(("class:moviendo", texto))
        else:
            p.append((f"class:{self.mensaje[0]}" if self.mensaje[0] else "class:ayuda", self.mensaje[1]))
        p.append(("", "\n"))
        ayuda = [("←/→", "X"), ("↑/↓", "Y"), ("PgUp/PgDn", "Z"), (",/.", "giro"),
                 ("/".join(str(n + 1) for n in range(len(self.niveles))),
                  "velocidad" if self.continuo else "paso"),
                 ("Espacio", "parar")]
        if self.continuo_posible:
            ayuda.append(("M", "pasos" if self.continuo else "continuo"))
        ayuda.append(("Esc", "salir"))
        for tecla, que in ayuda:
            p += [("class:tecla", f"  {tecla}"), ("class:ayuda", f" {que}")]
        return p

    # -- teclas ---------------------------------------------------------------
    def _teclas(self):
        kb = KeyBindings()

        for tecla, (eje, signo) in TECLAS.items():
            @kb.add(tecla)
            def _mover(event, eje=eje, signo=signo):
                self.pulsar(eje, signo)

        for n in range(3):
            @kb.add(str(n + 1))
            def _nivel(event, n=n):
                if n < len(self.niveles):
                    self.soltar()
                    self.i_nivel = n
                    self.mensaje = ("", self.nivel.capitalize())

        @kb.add(" ")
        def _parar(event):
            self.soltar()

        @kb.add("m")
        def _modo(event):
            if self.continuo_posible:
                self.soltar()
                self.continuo = not self.continuo
                self.i_nivel = 0
                self.mensaje = ("", "Modo continuo: mantén la flecha." if self.continuo
                                else "Modo pasos: cada flecha es un paso.")

        @kb.add("escape", eager=True)
        @kb.add("q")
        @kb.add("c-c")
        @kb.add("c-d")
        def _salir(event):
            self.soltar()
            event.app.exit(result=self.movimientos)

        return kb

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
                    pose = self.backend.jog_mover(eje, signo, self.velocidades[self.i_nivel])
                    self._en_jog = self._usado = self.moviendo = True
                    if pose:
                        self.pose = tuple(pose)
                except Exception as e:  # noqa: BLE001 - fuera de alcance, potencia, límite...
                    self.soltar()
                    self._detener()
                    self.mensaje = ("error", _primera_linea(e))
                    if not self._usado and self.continuo_posible and not isinstance(e, ValueError):
                        # El controlador no aceptó el jog continuo: se devuelve el robot
                        # a la tarea 0 y se sigue en pasos
                        try:
                            self.backend.jog_terminar()
                        except Exception:  # noqa: BLE001
                            pass
                        self.continuo_posible = self.continuo = False
                        self.i_nivel = 0
                        self.mensaje = ("error", f"Jog continuo no disponible ({_primera_linea(e)}). "
                                                 "Sigo en modo pasos.")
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
        if self.moviendo:
            return
        paso = self.pasos[min(self.i_nivel, len(self.pasos) - 1)]
        delta = (paso.grados if eje == "droll" else paso.mm) * signo
        self.moviendo = True

        def trabajo():
            try:
                with self._candado:
                    self.pose = tuple(self.backend.mover_relativo(**{eje: delta}))
                self.movimientos += 1
                unidad = "°" if eje == "droll" else " mm"
                self.mensaje = ("ok", f"{NOMBRE_EJE[eje]} {delta:+g}{unidad}")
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
            self._detener()
            if self._usado:
                self._usado = False
                self.backend.jog_terminar()
                self.pose = tuple(getattr(self.backend, "pose", None) or self.pose)


def _primera_linea(e) -> str:
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:90]
