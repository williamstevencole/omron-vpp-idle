"""Abrir el enlace con el controlador: cargar la DLL de ACE y conectar sin colgarse.

pythonnet y la DLL de ACE se cargan recién al conectar, así el modo simulador
funciona en una PC sin ACE.
"""

import logging
import threading

_log = logging.getLogger("vplus_idle.ace")


def _cargar_ace_robot():
    """Importa omron_ace.robot (pythonnet + DLL de ACE) solo cuando hace falta."""
    try:
        from omron_ace import robot as ace_robot
    except ModuleNotFoundError as e:
        if e.name in ("pythonnet", "clr"):
            raise ConnectionError("Falta pythonnet. Instálalo con: pip install -r requirements.txt") from e
        raise
    except Exception as e:  # noqa: BLE001 - la DLL de ACE lanza excepciones de .NET
        raise ConnectionError(
            f"No pude cargar Ace.Communication.dll ({e}).\n"
            "¿Está instalado Omron ACE? Si está en otra carpeta, define la variable "
            "ACE_BIN con la ruta de su carpeta bin."
        ) from e
    return ace_robot


def _cerrar_abandonada(robot, nombre):
    """Cierra una conexión que llegó tarde (la consola ya se había rendido). Nunca lanza."""
    _log.warning("La conexión a %s llegó después del tiempo de espera: se cierra.", nombre)
    try:
        robot.close()
    except Exception:  # noqa: BLE001 - la DLL de ACE lanza excepciones de .NET
        _log.exception("No pude cerrar la conexión abandonada a %s", nombre)


def conectar(ip, offset, robot, tomar, timeout, real):
    """Un omron_ace.robot.AceRobot conectado a ip:offset, o ConnectionError con un
    mensaje para el usuario (y un consejo según sea el robot real o el emulador).

    OpenEthernet puede quedarse colgado si no hay nadie del otro lado: se conecta en
    un hilo y se abandona si no responde en `timeout` s. Si el hilo termina después de
    abandonado, cierra él mismo la conexión: nadie la va a usar y, abierta, podría
    quedarse con el robot real."""
    ace_robot = _cargar_ace_robot()
    nombre = f"{ip}:{offset}"
    caja = {}
    cerrojo = threading.Lock()

    def abrir():
        try:
            r = ace_robot.AceRobot(ip, offset, robot, attach=tomar)
        except Exception as e:  # noqa: BLE001
            with cerrojo:
                caja["e"] = e
            return
        with cerrojo:
            if not caja.get("abandonada"):
                caja["r"] = r
                return
        _cerrar_abandonada(r, nombre)

    hilo = threading.Thread(target=abrir, daemon=True, name=f"conectar {nombre}")
    hilo.start()
    hilo.join(timeout)
    with cerrojo:
        if "r" not in caja and "e" not in caja:
            caja["abandonada"] = True
            raise ConnectionError(f"El controlador en {nombre} no respondió en {timeout:g} s.")
    if "e" in caja:
        motivo = str(caja["e"]).strip().splitlines()[0]  # sin el rastro de .NET
        consejo = ("Revisa la IP, la red y el firewall (UDP 1992-1997, TCP 1999)." if real else
                   "¿ACE está online con el proyecto en emulación? ¿Es el offset correcto? (usa /ace)")
        raise ConnectionError(f"No pude conectar a {nombre}: {motivo}\n{consejo}")
    return caja["r"]
