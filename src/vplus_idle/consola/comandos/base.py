"""El registro de los comandos / y cómo se ejecuta una línea que empieza con /.

Para agregar un comando, escribir una función con el decorador @comando en el
archivo de su tema (ayuda, conexion, robot, programas, movimiento):

    @comando("/hola", "saluda a alguien", args="nombre", grupo="Consola")
    def _hola(idle, args):
        idle.consola.print(f"Hola {args[0]}")

`args` son los argumentos como se muestran (en gris) junto al comando y la
descripción es corta: cabe al lado en el menú de "/" y en /ayuda, que agrupa
los comandos por `grupo` (ver GRUPOS). La ayuda y el autocompletado se arman
solos con este registro. Un archivo nuevo se importa en comandos/__init__.py.
"""

from dataclasses import dataclass, field
from typing import Callable

from rich.text import Text

from .. import ejecucion


@dataclass
class Comando:
    funcion: Callable
    descripcion: str          # corta: qué hace
    args: str = ""            # cómo se muestran los argumentos: "nombre [mm]"
    grupo: str = "Consola"
    variantes: dict = field(default_factory=dict)  # "/cmd sub" -> (args, descripción), solo ayuda


@dataclass(frozen=True)
class Entrada:
    """Una línea del menú de / y de /ayuda."""
    nombre: str
    args: str
    descripcion: str
    grupo: str


COMANDOS: dict = {}       # "/nombre" -> Comando
ALIAS: dict = {}          # "/alias" -> "/nombre"
SALIR = ("/salir", "/exit", "/q")
GRUPOS = ("Conexión", "Movimiento", "Robot", "Programas", "Consola")  # orden en /ayuda


def comando(nombre, descripcion, *alias, args="", grupo="Consola", variantes=None):
    def registrar(funcion):
        COMANDOS[nombre] = Comando(funcion, descripcion, args, grupo, variantes or {})
        for a in alias:
            ALIAS[a] = nombre
        return funcion
    return registrar


def entradas() -> list:
    """Todos los comandos (y sus variantes) en orden alfabético, más /salir."""
    lista = [Entrada("/salir", "", "sale del IDLE (o Ctrl+D)", "Consola")]
    for nombre, c in COMANDOS.items():
        lista.append(Entrada(nombre, c.args, c.descripcion, c.grupo))
        lista += [Entrada(n, a, d, c.grupo) for n, (a, d) in c.variantes.items()]
    return sorted(lista, key=lambda e: e.nombre)


def ejecutar_comando(idle, linea) -> bool:
    """Procesa una línea que empieza con /. Devuelve False si hay que salir."""
    partes = linea.split()
    nombre, args = "/" + partes[0][1:].lower(), partes[1:]
    if nombre in SALIR:
        return False
    nombre = ALIAS.get(nombre, nombre)
    if nombre not in COMANDOS:
        idle.consola.print(Text(f"Comando desconocido: {nombre}. Escribe /ayuda", style="yellow"))
        return True
    try:
        if COMANDOS[nombre].funcion(idle, args) is False:   # el comando pide cerrar (/actualizar)
            return False
    except Exception as e:  # noqa: BLE001 - errores de V+ / .NET / red
        import logging   # solo hace falta cuando un comando falla
        logging.getLogger(__package__).exception("Falló el comando %r", linea)   # traceback al registro
        idle.mostrar_error(f"{nombre}: {e}")
    return True


def ejecutar_linea(idle, linea):
    """Manda una instrucción como si se hubiera escrito, con la animación de Cubo.
    Devuelve si salió bien."""
    r = ejecucion.ejecutar(idle, linea)
    idle.mostrar(r, linea)
    return r.ok
