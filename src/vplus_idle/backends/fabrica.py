"""Cómo se arma cada backend. La consola pide uno ("el simulador", "el emulador en
este offset", "el robot real en esta IP") y no sabe cómo se conecta.

Lo que hay que preguntarle al usuario a la mitad (qué hacer con un programa en la
tarea 0) llega como funciones; `esperar(mensaje, funcion)` es donde la consola
muestra que está trabajando.
"""

import ipaddress

from omron_ace.emulador import DLL_ACE, ace_instalado, buscar_ace
from omron_ace.errores import VPlusError

from .ace import BackendAce
from .simulador import Simulador

__all__ = ["buscar_ace", "buscar_emulador", "conectar_emulador", "conectar_real", "es_ip",
           "falta_ace", "simulador"]


def _directo(mensaje, funcion, *args):
    return funcion(*args)


def simulador():
    return Simulador()


def es_ip(texto) -> bool:
    try:
        ipaddress.ip_address(texto)
    except ValueError:
        return False
    return True


def falta_ace() -> str:
    """"" si ACE está instalado; si no, por qué no se puede conectar a un robot real."""
    if ace_instalado():
        return ""
    return ("ACE no está instalado en esta PC (o está en otra ruta).\n"
            "La conexión usa su DLL de comunicación, aunque ACE no esté abierto.\n"
            f"No encontré: {DLL_ACE}\n"
            "Instala Omron ACE o define ACE_BIN con la carpeta bin de ACE.")


def buscar_emulador():
    """(offset, "") del emulador de ACE, o (None, por qué no se encontró). El emulador
    solo existe si ACE está abierto con un proyecto online."""
    estado = buscar_ace()
    offset = estado.offset_unico
    if offset is not None:
        return offset, ""
    extra = ""
    if len(estado.emuladores) > 1:
        extra = "\nHay varios emuladores: elige uno con /conectar emulador <offset>."
    elif estado.emuladores:
        extra = "\nNo pude leer el port offset: indícalo con /conectar emulador <offset>."
    return None, estado.resumen() + extra


def conectar_emulador(offset):
    return BackendAce("127.0.0.1", offset, real=False)


def conectar_real(ip, offset=0, *, velocidad, sacar_de_tarea0, encender_potencia=None, calibrar=None,
                  esperar=_directo):
    """Conecta al robot real en ip, lo toma y deja la velocidad del monitor en 'velocidad'.

    Se conecta sin tomar el robot para revisar antes la tarea 0: en un robot de
    producción puede haber un programa pausado a propósito. Si lo hay,
    sacar_de_tarea0(estado, programa) decide si se saca (KILL 0); si no, se cancela
    con VPlusError. Sin alta potencia (no está en modo COMP) el robot no se puede tomar:
    encender_potencia(modo) decide si se enciende (ENABLE POWER) y, si después falta
    calibrar, calibrar(modo) si se calibra (CALIBRATE). Si algo falla, cierra la
    conexión antes de lanzar."""
    nuevo = esperar(f"Conectando a {ip}...", lambda: BackendAce(ip, offset, real=True, tomar=False))
    try:
        ocupada = nuevo.programa_en_tarea0()
        descartar = False
        if ocupada:
            estado, programa = ocupada
            descartar = sacar_de_tarea0(estado, programa)
            if not descartar:
                raise VPlusError(f"Conexión cancelada: {programa} sigue en la tarea 0.")
        if not nuevo.en_modo_comp() and not nuevo.falta_calibrar():
            modo = nuevo.modo_robot()
            if not (encender_potencia and encender_potencia(modo)):
                raise VPlusError(f"Conexión cancelada: el robot no tiene alta potencia ({modo}). "
                                 "Enciéndela y vuelve a conectar.")
            esperar("Encendiendo la alta potencia (si parpadea un botón en el robot o el pendant, púlsalo)...",
                    nuevo.encender_alta_potencia)
        if not nuevo.en_modo_comp() and nuevo.falta_calibrar():
            modo = nuevo.modo_robot()
            if not (calibrar and calibrar(modo)):
                raise VPlusError(f"Conexión cancelada: el robot no está calibrado ({modo}). "
                                 "Calíbralo (CALIBRATE) y vuelve a conectar.")
            esperar("Calibrando el robot...", nuevo.calibrar)
        esperar("Tomando el robot...", lambda: nuevo.tomar_robot(descartar_detenido=descartar))
        nuevo.poner_velocidad(velocidad)
    except Exception:
        nuevo.cerrar()
        raise
    return nuevo
