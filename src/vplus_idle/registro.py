"""Registro (logging) de vplus_idle: los errores con su traceback van a un archivo.

La pantalla muestra al usuario un mensaje corto; el detalle queda en el archivo
de registro (por defecto ~/.vplus_idle.log). Nada se escribe en la consola.
"""

import logging
import os
from pathlib import Path

# Se puede cambiar con la variable de entorno VPLUS_IDLE_LOG (las pruebas la mandan a tmp)
ARCHIVO = Path(os.environ.get("VPLUS_IDLE_LOG", Path.home() / ".vplus_idle.log"))

_FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_configurado = False


def configurar(archivo=None, nivel=logging.DEBUG):
    """Manda el logger "vplus_idle" a un archivo. Llamarla más de una vez no hace nada."""
    global _configurado
    if _configurado:
        return
    _configurado = True
    log = logging.getLogger("vplus_idle")
    log.setLevel(nivel)
    log.propagate = False   # que nada llegue al handler de la consola (pantalla completa)
    try:
        manejador = logging.FileHandler(Path(archivo or ARCHIVO), encoding="utf-8", delay=True)
    except OSError:
        manejador = logging.NullHandler()
    manejador.setFormatter(logging.Formatter(_FORMATO))
    log.addHandler(manejador)
