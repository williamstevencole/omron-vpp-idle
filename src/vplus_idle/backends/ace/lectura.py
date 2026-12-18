"""Lo que BackendAce lee del controlador y guarda en caché, y la salud del enlace.

La barra de estado y el panel se redibujan varias veces por segundo y no deben
consultar al controlador: leen pose, juntas, estado y velocidad de aquí. Un hilo de
vigilancia (_vigilar) las mantiene al día y dice, con estado_enlace, si lo que se
muestra es de ahora o de la última lectura buena.

LecturaAce es una parte de BackendAce (la usa como clase base): usa su robot y, al
terminar un programa de /correr, su _fin_de_fondo().
"""

import time

from omron_ace.identidad import con_limites_leidos

from ..base import EstadoEnlace


class LecturaAce:
    INTERVALO_POSE = 0.5  # s entre lecturas de posición para la barra de estado

    def refrescar(self):
        """Lee estado del robot, velocidad y posición. Cada lectura por separado:
        si una falla (por ejemplo SPEED(1), no verificada en el emulador) las demás siguen."""
        lecturas = {
            "estado": lambda: int(self.robot.eval("state(1)")),
            "velocidad": lambda: self.robot.eval("speed(1)"),  # velocidad del monitor
            "pose": self.robot.where,
            "juntas": lambda: tuple(self.robot.joints()),
        }
        posicion_ok = True
        for atributo, leer in lecturas.items():
            try:
                setattr(self, atributo, leer())
            except Exception as e:  # noqa: BLE001 - se refleja en la barra
                self._ultimo_error = str(e)
                if atributo in ("pose", "juntas"):
                    posicion_ok = False
                    self._fallo_lectura(e)
        if posicion_ok:
            self._lectura_ok()

    def leer_juntas(self):
        self.juntas = tuple(self.robot.joints())
        self._lectura_ok()
        return self.juntas

    def leer_posicion(self):
        """Pose y articulaciones de ahora, sin esperar al hilo de vigilancia."""
        self.pose = self.robot.where()
        self.leer_juntas()

    def leer_limites(self):
        """Límites de software de las articulaciones, del controlador (AceRobot.joint_limits,
        con INRANGE). Una sola vez, al conectar: son ~150 consultas. Si falla, quedan los
        de catálogo."""
        try:
            leidos = self.robot.joint_limits()
            if any(lim is not None for par in leidos for lim in par):
                self.articulaciones = con_limites_leidos(self.articulaciones, leidos)
                self.origen_limites = "leídos del controlador (INRANGE)"
        except Exception as e:  # noqa: BLE001 - sin límites del controlador, sigue el catálogo
            self._ultimo_error = str(e)
        finally:
            self.limites_leidos.set()

    def _vigilar(self):
        """Hilo: lee la posición en vivo (y cada tanto el estado) para la barra,
        y avisa cuando termina el programa de /correr."""
        self.leer_limites()
        n = 0
        while not self._parar.wait(self.INTERVALO_POSE):
            if getattr(self, "_jog", None) is not None:
                continue      # el jog lee la posición él mismo: que no compita por el enlace
            try:
                self.pose = self.robot.where()
                self.juntas = tuple(self.robot.joints())
                self._lectura_ok()
            except Exception as e:  # noqa: BLE001 - el panel lo muestra como datos viejos
                self._ultimo_error = str(e)
                self._fallo_lectura(e)
                continue
            try:
                n += 1
                if n % 6 == 0:
                    self.estado = int(self.robot.eval("state(1)"))
                if self.en_fondo and not self.robot.task_running(0):
                    self._fin_de_fondo()
            except Exception as e:  # noqa: BLE001
                self._ultimo_error = str(e)

    # -- salud del enlace ----------------------------------------------------
    def _lectura_ok(self):
        self._ultima_lectura = time.monotonic()
        self._error_lectura = ""

    def _fallo_lectura(self, e):
        self._error_lectura = (str(e).strip().splitlines() or [type(e).__name__])[0]

    @property
    def ultimo_error(self) -> str:
        """El último error de cualquier lectura o consulta en segundo plano ("" = ninguno)."""
        return self._ultimo_error

    @property
    def ultima_lectura(self):
        """time.monotonic() de la última lectura buena de la posición, o None."""
        return self._ultima_lectura

    @property
    def estado_enlace(self) -> EstadoEnlace:
        """Si la posición en caché está al día: el panel y la franja la muestran
        como vieja si la última lectura falló o hace rato que no hay una buena."""
        ultima = self._ultima_lectura
        hace = None if ultima is None else max(0.0, time.monotonic() - ultima)
        return EstadoEnlace(error=self._error_lectura, hace=hace)
