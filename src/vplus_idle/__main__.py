"""Punto de entrada:  aceidle (o vplus-idle, o python -m vplus_idle)  [--ace [OFFSET] | --real [IP]]"""

import argparse

from . import __version__
from .consola import IDLE


def main():
    p = argparse.ArgumentParser(prog="aceidle", description="Consola interactiva para Omron V+ / eV+ (V+ IDLE)")
    p.add_argument("--version", action="version", version=f"V+ IDLE {__version__}")
    modo = p.add_mutually_exclusive_group()
    modo.add_argument("--ace", nargs="?", const="", metavar="OFFSET",
                      help="conectar al emulador de ACE al arrancar (detecta el offset si no se da)")
    modo.add_argument("--real", nargs="?", const="", metavar="IP",
                      help="conectar a un robot real al arrancar (pide la IP si no se da, y confirmación)")
    args = p.parse_args()

    idle = IDLE()
    if args.ace is not None:
        idle.inicio = f"/conectar emulador {args.ace}".strip()
    elif args.real is not None:
        idle.inicio = f"/conectar real {args.real}".strip()
    idle.correr()


if __name__ == "__main__":
    main()
