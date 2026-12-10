"""V+ IDLE: consola interactiva para Omron V+ / eV+."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("omron-vpp-idle")
except PackageNotFoundError:  # corriendo sin instalar
    __version__ = "0.0.0"
