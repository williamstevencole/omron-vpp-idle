"""/actualizar: buscar una versión nueva en GitHub Releases e instalarla.

La lógica (consultar, descargar, verificar, lanzar el instalador) está en
vplus_idle/actualizacion.py; aquí solo se muestra y se pregunta.
"""

from rich.console import Group
from rich.text import Text

from ... import __version__, actualizacion
from ...paleta import AVISO, SECUNDARIO, TENUE
from .base import comando

NOTAS_MAX = 12   # líneas de las notas del release que se muestran


def panel_version(v, actual=__version__):
    """Qué versión hay, cuánto pesa y sus notas (recortadas)."""
    mb = f" ({v.tamano / 1e6:.0f} MB)" if v.tamano else ""
    partes = [Text.assemble(("Versión instalada ", SECUNDARIO), actual,
                            ("  ·  nueva ", SECUNDARIO), (v.version, f"bold {AVISO}"), (mb, TENUE))]
    lineas = [l for l in v.notas.splitlines() if l.strip()]
    if lineas:
        partes += [Text(l, style=TENUE) for l in lineas[:NOTAS_MAX]]
        if len(lineas) > NOTAS_MAX:
            partes.append(Text(f"… más en {v.pagina}", style=TENUE))
    return Group(*partes)


@comando("/actualizar", "instala la versión más nueva", "/update")
def _actualizar(idle, args):
    try:
        v = idle.con_espera("Buscando versiones en GitHub...", actualizacion.ultima)
    except actualizacion.ErrorActualizacion as e:
        idle.mostrar_error(str(e))
        return None
    if not actualizacion.es_mas_nueva(v.version, __version__):
        idle.consola.print(idle.con_cubo(f"Ya tienes la última versión ({__version__}).", "feliz", "green"))
        return None
    idle.consola.print(panel_version(v))
    if not actualizacion.instalada():
        idle.consola.print(Text(f"Estás usando el código fuente: actualiza con git pull, o instala "
                                f"la versión nueva desde {actualizacion.PAGINA}", style="yellow"))
        return None
    if getattr(idle.backend, "en_fondo", None):
        idle.mostrar_error(f"Hay un programa corriendo ({idle.backend.en_fondo}): "
                           "detenlo con /parar antes de actualizar.")
        return None
    if not idle.confirmar(f"¿Descargar e instalar la {v.version}?",
                          "la consola se desconecta, se cierra y se vuelve a abrir sola"):
        idle.consola.print("[dim]Cancelado.[/]")
        return None

    def progreso(bajados, total):
        if idle.pantalla and total:
            idle.pantalla.ocupado = f"Descargando {v.version}... {bajados * 100 // total}%"
            idle.pantalla.app.invalidate()

    try:
        ruta = idle.con_espera(f"Descargando {v.version}...", actualizacion.descargar, v, None, progreso)
    except actualizacion.ErrorActualizacion as e:
        idle.mostrar_error(str(e))
        return None
    idle.consola.print(idle.con_cubo(f"Instalando la {v.version}: la consola se cierra y se vuelve "
                                     "a abrir sola en unos segundos.", "trabajando", AVISO))
    actualizacion.lanzar(ruta)
    return False   # salir: el instalador no puede reemplazar un .exe en uso


def avisar_si_hay_nueva(idle):
    """Al arrancar, en otro hilo: si hay una versión nueva, lo dice en la salida.
    Sin red no dice nada (se vuelve a intentar la próxima vez que se abra)."""
    if actualizacion.instalada():
        actualizacion.limpiar_descargas()
    if not actualizacion.revisar_hoy():
        return
    try:
        v = actualizacion.ultima(timeout=3.0)
    except actualizacion.ErrorActualizacion:
        return
    actualizacion.recordar_revision(v.version)
    if actualizacion.es_mas_nueva(v.version, __version__):
        idle.en_vivo(Text.assemble(("Hay una versión nueva de V+ IDLE: ", AVISO), (v.version, f"bold {AVISO}"),
                                   (f" (tienes {__version__}). Escribe ", AVISO), ("/actualizar", "bold"),
                                   (".", AVISO)))
