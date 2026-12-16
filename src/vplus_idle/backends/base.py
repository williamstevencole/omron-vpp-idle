"""El contrato de todos los backends: a quién se le mandan los comandos.

La consola solo habla con un `Backend` (abajo) y nunca pregunta de qué clase es:
lo que un backend sabe hacer además de lo básico lo dice en `capacidades`
(constantes de `Capacidad`). `BackendBase` trae valores por defecto para todo lo
que no es obligatorio; un backend nuevo hereda de ella y escribe al menos
ejecutar(linea) -> Resultado, estado_corto() y ficha().

estado_corto(), ficha() y estado_enlace se llaman varias veces por segundo para el
panel lateral y la franja: no deben consultar al controlador (usan valores en caché).
"""

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass
class Resultado:
    texto: str = ""
    ok: bool = True
    tipo: str = "info"  # info | movimiento | error


@dataclass
class FichaRobot:
    """Qué robot es y dónde están sus articulaciones (lo que muestra /robot)."""
    conexion: str                  # Simulador | Emulador de ACE | ROBOT REAL
    direccion: str = ""            # 127.0.0.1:1020
    modelo: str = "?"              # i4 350L 180mm Robot.
    tipo: str = ""                 # SCARA | 6 ejes
    codigo: str = ""               # código de producto del robot
    controlador: str = "?"
    version: str = ""              # software eV+
    estado: str = "?"
    velocidad: float = None
    potencia: str = ""             # solo el simulador la sabe sin consultar
    pose: tuple = ()
    juntas: tuple = ()
    articulaciones: list = field(default_factory=list)  # omron_ace.identidad.Articulacion (con límites)
    origen_limites: str = ""       # de dónde salen los límites: "leídos del controlador (INRANGE)"...
    nota: str = ""


@dataclass(frozen=True)
class EstadoEnlace:
    """Salud del enlace con el controlador (backend.estado_enlace), para no mostrar
    datos viejos como si fueran en vivo."""
    error: str = ""         # la última lectura de posición falló con esto ("" = salió bien)
    hace: float = 0.0       # s desde la última lectura buena; None = nunca hubo una

    VENCIDO = 2.0           # s sin una lectura buena para dar los datos por viejos

    @property
    def vencido(self) -> bool:
        return bool(self.error) or self.hace is None or self.hace > self.VENCIDO


class Capacidad:
    """Lo que un backend sabe hacer además de lo básico (backend.capacidades).
    Sin la capacidad, los métodos que la cumplen lanzan NotImplementedError."""
    CONTROLADOR = "controlador"     # habla con un controlador: refrescar() lo consulta y un hilo
                                    # mantiene la posición al día mientras corre un comando
    PROGRAMAS = "programas"         # modulos(), leer_programa(), guardar_programa()
    MODULOS = "modulos"             # guardar_programa(..., modulo) respeta el módulo
    EXPORTAR = "exportar"           # exportar_programas(): sus programas como texto (/guardar)
    POSICIONES = "posiciones"       # posiciones(), alcance_de(), guardar_posicion(), definir_posicion()
    JOG_MUNDO = "jog_mundo"         # mover_relativo()
    JOG_ARTICULAR = "jog_articular"  # mover_articulacion()
    JOG_CONTINUO = "jog_continuo"   # jog_mover(), jog_detener(), jog_terminar()
    ALCANCE = "alcance"             # alcance(x, y, z, ...)
    DETENER = "detener"             # detener(): ABORT de lo que corre
    PANICO = "panico"               # panico(): PANIC, parar todo ya
    FONDO = "fondo"                 # correr_en_fondo(): un programa sin bloquear la consola


def fmt_pose(p) -> str:
    etiquetas = ["X", "Y", "Z", "y", "p", "r"]
    return "  ".join(f"{e}={v:9.3f}" for e, v in zip(etiquetas, p))


# ---------------------------------------------------------------------------
# Contratos por tema (cada uno lo cumple quien tiene la capacidad)
# ---------------------------------------------------------------------------
class ConProgramas(Protocol):
    def modulos(self) -> dict:
        """{módulo: [programas]} del usuario."""

    def leer_programa(self, nombre: str):
        """Las líneas de .PROGRAM a .END, o None si no existe."""

    def guardar_programa(self, lineas, modulo=None) -> list:
        """Guarda (o reemplaza) el programa. Devuelve las líneas con error de sintaxis."""

    def exportar_programas(self) -> list:
        """Los programas como bloques de texto .PROGRAM ... .END (Capacidad.EXPORTAR)."""


class ConPosiciones(Protocol):
    def posiciones(self) -> list:
        """Las posiciones guardadas, como omron_ace.posiciones.Posicion."""

    def alcance_de(self, nombre):
        """Motivos por los que no se alcanza ([] = alcanzable), o None si no se sabe."""

    def guardar_posicion(self, nombre) -> None:
        """nombre = la posición actual (HERE)."""

    def definir_posicion(self, nombre, valores) -> None:
        """nombre = TRANS(valores), sin mover el robot."""

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0) -> tuple:
        """Jog: mueve en línea recta desde la posición actual y devuelve la nueva."""

    def mover_articulacion(self, junta, cambio) -> tuple:
        """Jog: mueve una sola articulación (grados o mm) y devuelve las articulaciones.
        Quien lo implementa deja en 'juntas' los valores actuales."""


class ConJogContinuo(Protocol):
    def jog_mover(self, eje, signo, velocidad) -> tuple:
        """Mueve (o sigue moviendo) 'eje' ("j1".."j6" o dx, dy, dz, droll) en la dirección 'signo' a
        'velocidad' % de la velocidad de jog. Hay que llamarlo seguido mientras la tecla
        está apretada. Devuelve la posición."""

    def jog_detener(self) -> None:
        """Detiene el movimiento (se soltó la tecla)."""

    def jog_terminar(self) -> None:
        """Se cerró /jog: deja el robot listo para los demás comandos."""


@runtime_checkable
class Backend(ConProgramas, ConPosiciones, ConJogContinuo, Protocol):
    """Todo lo que la consola usa de un backend."""

    nombre: str                 # "SIM", "127.0.0.1:1020"
    real: bool                  # mueve un robot físico: la consola pide confirmaciones
    capacidades: frozenset      # de Capacidad
    pose: object                # (x, y, z, yaw, pitch, roll) en caché, o None
    juntas: tuple               # articulaciones en caché
    velocidad: object           # velocidad del monitor en %, o None si no se sabe
    articulaciones: list        # omron_ace.identidad.Articulacion de cada junta (con límites)
    en_fondo: object            # nombre del programa corriendo con /correr, o None
    al_imprimir: object         # gancho al_imprimir(tarea, texto): lo que imprime un programa
    al_terminar: object         # gancho al_terminar(Resultado): terminó el programa de /correr

    @property
    def estado_enlace(self) -> EstadoEnlace:
        """Si los datos en caché están al día."""

    def ejecutar(self, linea: str) -> Resultado: ...

    def estado_corto(self) -> str:
        """Texto para la barra de estado; no debe ser lento."""

    def ficha(self) -> FichaRobot:
        """Lo que muestra /robot y el panel lateral (con valores en caché)."""

    def cerrar(self) -> None: ...

    def refrescar(self) -> None:
        """Vuelve a leer estado, velocidad y posición (Capacidad.CONTROLADOR)."""

    def leer_posicion(self) -> None:
        """Deja pose y juntas al día ahora mismo, sin esperar al hilo (antes de /jog)."""

    def fmt_pose(self, pose) -> str: ...

    def nombres_conocidos(self) -> list:
        """Nombres que creó el usuario (variables, posiciones, programas) para autocompletar.
        Se llama a cada tecla: sin consultar al controlador."""

    def poner_velocidad(self, pct: int) -> None: ...

    def poner_potencia(self, encender: bool) -> str:
        """Enciende o apaga la alta potencia. Devuelve lo que dijo el controlador ("" = nada)."""

    def alcance(self, *coords) -> list: ...

    def detener(self) -> None: ...

    def panico(self) -> None: ...

    def correr_en_fondo(self, programa: str) -> Resultado: ...

    def donde_programas(self, modulo=None) -> str:
        """Adónde va un programa guardado desde el editor ("simulador", "ACE · módulo x")."""

    def titulo_programas(self) -> str:
        """Título de la lista de /programa."""


class BackendBase:
    """Valores por defecto del contrato Backend. Lo que depende de una capacidad que
    el backend no tiene lanza NotImplementedError."""

    nombre = "?"
    real = False
    capacidades = frozenset()
    pose = None
    juntas = ()
    velocidad = None
    articulaciones = ()
    en_fondo = None
    al_imprimir = None
    al_terminar = None

    @property
    def estado_enlace(self) -> EstadoEnlace:
        return EstadoEnlace()

    def cerrar(self):
        pass

    def refrescar(self):
        pass

    def leer_posicion(self):
        pass

    @staticmethod
    def fmt_pose(p):
        return fmt_pose(p)

    def nombres_conocidos(self) -> list:
        return []

    def donde_programas(self, modulo=None) -> str:
        return self.nombre

    def titulo_programas(self) -> str:
        return "Programas"

    def _no_sabe(self, capacidad):
        raise NotImplementedError(f"{type(self).__name__} no tiene la capacidad '{capacidad}'")

    def poner_velocidad(self, pct):
        self._no_sabe("velocidad")

    def poner_potencia(self, encender):
        self._no_sabe("potencia")

    # -- según capacidades ---------------------------------------------------
    def modulos(self):
        self._no_sabe(Capacidad.PROGRAMAS)

    def leer_programa(self, nombre):
        self._no_sabe(Capacidad.PROGRAMAS)

    def guardar_programa(self, lineas, modulo=None):
        self._no_sabe(Capacidad.PROGRAMAS)

    def exportar_programas(self):
        self._no_sabe(Capacidad.EXPORTAR)

    def posiciones(self):
        self._no_sabe(Capacidad.POSICIONES)

    def alcance_de(self, nombre):
        self._no_sabe(Capacidad.POSICIONES)

    def guardar_posicion(self, nombre):
        self._no_sabe(Capacidad.POSICIONES)

    def definir_posicion(self, nombre, valores):
        self._no_sabe(Capacidad.POSICIONES)

    def mover_relativo(self, dx=0.0, dy=0.0, dz=0.0, droll=0.0):
        self._no_sabe(Capacidad.JOG_MUNDO)

    def mover_articulacion(self, junta, cambio):
        self._no_sabe(Capacidad.JOG_ARTICULAR)

    def jog_mover(self, eje, signo, velocidad):
        self._no_sabe(Capacidad.JOG_CONTINUO)

    def jog_detener(self):
        self._no_sabe(Capacidad.JOG_CONTINUO)

    def jog_terminar(self):
        self._no_sabe(Capacidad.JOG_CONTINUO)

    def alcance(self, *coords):
        self._no_sabe(Capacidad.ALCANCE)

    def detener(self):
        self._no_sabe(Capacidad.DETENER)

    def panico(self):
        self._no_sabe(Capacidad.PANICO)

    def correr_en_fondo(self, programa):
        self._no_sabe(Capacidad.FONDO)
