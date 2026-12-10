"""Programas y modulos V+ como texto (sin dependencias de la DLL).

En el controlador cada programa vive en un modulo (los "V+ Modules" del
proyecto de ACE). Los modulos que empiezan con "a." son de ACE.

Comportamiento comprobado en el emulador de ACE 4.8:
- MDIRECTORY lista los modulos: "     .MODULE program0", con una marca al
  inicio si el modulo cambio y no se guardo ("M  .MODULE idle_mod").
- Directory() devuelve los programas con su firma: "program0()".
- SendProgram acepta un programa aunque tenga errores de sintaxis; al
  leerlo con ListP, las lineas invalidas empiezan con "?".
"""

import re
from dataclasses import dataclass

_MODULO = re.compile(r"^\s*(?P<marca>\S+)?\s*\.MODULE\s+(?P<nombre>\S+)", re.I)
_ENCABEZADO = re.compile(r"^\s*\.PROGRAM\s+(?P<nombre>[\w.$]+)\s*(?P<args>\(.*\))?", re.I)


@dataclass(frozen=True)
class Modulo:
    nombre: str
    modificado: bool = False   # cambio en el controlador y todavia no se guardo

    @property
    def de_sistema(self) -> bool:
        return es_de_sistema(self.nombre)


def es_de_sistema(nombre_modulo: str) -> bool:
    """Los modulos de ACE (a.ace_srvr, a.pmgr...) no son del usuario."""
    return nombre_modulo.lower().startswith("a.")


def leer_mdirectory(texto: str) -> list:
    """Los modulos que imprime el comando de monitor MDIRECTORY."""
    modulos = []
    for linea in (texto or "").splitlines():
        m = _MODULO.match(linea)
        if m:
            modulos.append(Modulo(m.group("nombre"), modificado=bool(m.group("marca"))))
    return modulos


def nombre_sin_firma(nombre: str) -> str:
    """'program0()' -> 'program0'; 'get_size(queue, size)' -> 'get_size'."""
    return nombre.split("(", 1)[0].strip()


def nombre_del_programa(lineas) -> str:
    """El nombre en el encabezado '.PROGRAM nombre(...)'. ValueError si no hay encabezado."""
    for linea in lineas:
        if not linea.strip():
            continue
        m = _ENCABEZADO.match(linea)
        if not m:
            raise ValueError("La primera línea debe ser .PROGRAM nombre()")
        return m.group("nombre")
    raise ValueError("El programa está vacío")


def revisar(lineas) -> list:
    """Problemas de forma que conviene avisar antes de mandar el programa.
    La sintaxis de cada línea la revisa el controlador (ver lineas_con_error)."""
    problemas = []
    texto = [l for l in lineas if l.strip()]
    try:
        nombre_del_programa(texto)
    except ValueError as e:
        problemas.append(str(e))
    if not texto or texto[-1].strip().upper() != ".END":
        problemas.append("La última línea debe ser .END")
    encabezados = sum(1 for l in texto if _ENCABEZADO.match(l))
    if encabezados > 1:
        problemas.append("Hay más de un .PROGRAM: guarda cada programa por separado")
    return problemas


def lineas_con_error(listado) -> list:
    """Números de línea (desde 1, contando el .PROGRAM) que V+ marcó con '?' en ListP."""
    return [i for i, linea in enumerate(listado, start=1) if linea.startswith("?")]


def plantilla(nombre: str) -> list:
    return [
        f".PROGRAM {nombre}()",
        "    ; Escribe aquí tu programa",
        "    ATTACH ()",
        "    SPEED 20",
        "",
        ".END",
    ]
