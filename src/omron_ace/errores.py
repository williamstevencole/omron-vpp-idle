"""Errores de la conexion con el controlador."""


class VPlusError(RuntimeError):
    """El controlador rechazo un comando o una instruccion termino con error.

    El mensaje trae la instruccion, el codigo de V+ y su texto
    (ver docs/08-errores.md)."""
