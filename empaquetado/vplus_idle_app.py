"""Punto de entrada del ejecutable (PyInstaller): lo mismo que el comando vplus-idle."""

import sys

# El ejecutable ignora PYTHONIOENCODING: si la salida no es una consola (por ejemplo,
# redirigida a un archivo) quedaría en cp1252, que no tiene los caracteres de Cubo.
for flujo in (sys.stdout, sys.stderr):
    if flujo and (flujo.encoding or "").lower().replace("-", "") != "utf8":
        flujo.reconfigure(encoding="utf-8", errors="replace")

from vplus_idle.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
