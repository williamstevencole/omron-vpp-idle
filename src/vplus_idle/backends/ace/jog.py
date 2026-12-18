"""El jog de BackendAce (backends.base.ConJogContinuo): continuo con el programa
idle.jog del controlador (omron_ace.jog) y en pasos con DRIVE y MOVES.

JogAce es una parte de BackendAce (la usa como clase base): usa su robot y sus
lecturas (leer_juntas, de lectura.py).
"""

import time

from omron_ace.jog import EJES


class JogAce:
    # Programa idle.jog en el controlador (omron_ace.jog): encadena movimientos
    # cortos mientras la consola lo mantiene vivo.
    EJES_JOG = {"dx": EJES["x"], "dy": EJES["y"], "dz": EJES["z"], "droll": EJES["giro"]}
    # Mientras se mueve, la posición se lee como mucho cada tanto: cada lectura son dos
    # viajes al controlador y el jog_keep() de cada tick (~50 ms) tiene que llegar a tiempo.
    LEER_POSICION_JOG = 0.5   # s

    @staticmethod
    def paso_jog(eje, velocidad):
        """Tamaño de cada movimiento corto. Con tramos muy cortos el robot no alcanza a
        acelerar y el jog se siente lento (visto con un Viper: 1° a 25 %); con tramos
        largos tarda más en parar al soltar (termina el tramo en curso)."""
        if eje in ("dx", "dy", "dz"):
            return min(30.0, max(6.0, velocidad * 0.6))   # mm: 10 % → 6; 50 % → 30 (tope)
        return min(8.0, max(2.0, velocidad / 5))          # grados: 10 % → 2; 40 % o más → 8 (tope)

    def jog_mover(self, eje, signo, velocidad):
        """Mientras se llame seguido, el robot se mueve en 'eje' ("j1".."j6" o dx, dy,
        dz, droll) a 'velocidad' % de la velocidad del monitor. Devuelve la posición."""
        if not getattr(self, "_jog_sesion", False):
            self._jog_sesion = True                # aunque falle a la mitad, jog_terminar limpia
            self.robot.jog_open()                  # suelta la tarea 0 y arranca idle.jog
        clave = (eje, signo, velocidad)
        try:
            if getattr(self, "_jog", None) != clave:
                self._jog = None
                eje_jog = int(eje[1:]) if eje.startswith("j") else self.EJES_JOG[eje]
                self.robot.jog_move(eje_jog, signo * self.paso_jog(eje, velocidad), velocidad)
                self._jog = clave
            else:
                self.robot.jog_keep()
        except Exception:
            self._jog = None
            raise
        ahora = time.monotonic()
        if ahora - getattr(self, "_jog_leido", 0.0) >= self.LEER_POSICION_JOG:
            self._jog_leido = ahora
            self.pose = self.robot.where()
            self.leer_juntas()
        return self.pose

    def jog_detener(self):
        if getattr(self, "_jog", None) is None:
            return
        self._jog = None
        self._jog_leido = 0.0                      # al soltar, la siguiente lectura va enseguida
        self.robot.jog_halt()

    def jog_terminar(self):
        """Al salir de /jog: termina idle.jog y toma el robot otra vez para DO."""
        if not getattr(self, "_jog_sesion", False):
            return
        self._jog_sesion = False
        self._jog = None
        try:
            self.robot.jog_close()
        finally:
            self.pose = self.robot.where()
            self.leer_juntas()

    def mover_articulacion(self, junta, cambio):
        """Jog en pasos: mueve una sola articulación (DRIVE), en grados o mm."""
        self.robot.do(f"drive {junta}, {cambio:g}, 100")
        self.pose = self.robot.where()
        return self.leer_juntas()

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0):
        """Jog: línea recta (MOVES) desde la posición actual. Devuelve la nueva posición."""
        x, y, z, yaw, pitch, roll = self.robot.where()
        self.robot.do(f"moves trans({x + dx:.3f},{y + dy:.3f},{z + dz:.3f},{yaw:.3f},{pitch:.3f},{roll + droll:.3f})")
        self.pose = self.robot.where()
        return self.pose
