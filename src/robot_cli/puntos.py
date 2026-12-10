"""Puntos con nombre guardados en un archivo JSON."""

import json
from pathlib import Path


class Puntos:
    """Puntos con nombre guardados en un archivo JSON."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def guardar(self, nombre, world, joints):
        self.data[nombre] = {"world": list(world), "joints": list(joints)}
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def borrar(self, nombre):
        del self.data[nombre]
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")


def fmt(vals):
    return "(" + ", ".join(f"{v:.1f}" for v in vals) + ")"
