"""Cómo se muestran los errores del robot en el jog (los usan continuo.py y pasos.py)."""


def motivo(e) -> str:
    """El error completo en una línea, para diagnosticar."""
    return " ".join(str(e).split())[:300] or type(e).__name__


def primera_linea(e) -> str:
    """Solo la primera línea del error, corta, para la línea de estado."""
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:110]
