"""Conexion con controladores Omron eV+ (emulador de ACE o robot real).

AceRobot carga pythonnet y la DLL de ACE al importarse, asi que se importa
recien cuando se pide: `from omron_ace import AceRobot`.
"""

__all__ = ["AceRobot", "VPlusError"]


def __getattr__(nombre):
    if nombre in __all__:
        from . import robot
        return getattr(robot, nombre)
    raise AttributeError(nombre)
