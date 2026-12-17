"""Genera empaquetado/vplus-idle.ico: Cubo en pixel art, con los colores de paleta.py.

    .\\.venv\\Scripts\\python.exe empaquetado\\icono.py

Sin dependencias: escribe los PNG (zlib) y el contenedor ICO a mano. El .ico queda en
el repositorio; solo hay que volver a generarlo si cambia el dibujo o la paleta.
"""

import struct
import sys
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from vplus_idle.paleta import ACENTO, CONEXION, CUBO_CUERPO, CUBO_PANTALLA, CUBO_SOMBRA  # noqa: E402

# 16 x 16. L = luz de la antena, S = sombra (antena, brazos, piernas), B = cuerpo,
# P = pantalla de la cara, E = ojos.
DIBUJO = [
    "       LL       ",
    "       LL       ",
    "       SS       ",
    "  BBBBBBBBBBBB  ",
    "  BPPPPPPPPPPB  ",
    "  BPEEPPPPEEPB  ",
    "  BPEEPPPPEEPB  ",
    "  BPPPPPPPPPPB  ",
    "  BPPPPPPPPPPB  ",
    "  BBBBBBBBBBBB  ",
    " SBBBBBBBBBBBBS ",
    " S BBBBBBBBBB S ",
    "   BBBBBBBBBB   ",
    "    SS    SS    ",
    "    SS    SS    ",
    "                ",
]
COLORES = {"L": CONEXION["sim"], "S": CUBO_SOMBRA, "B": CUBO_CUERPO,
           "P": CUBO_PANTALLA, "E": ACENTO}
TAMANOS = (16, 24, 32, 48, 64, 128, 256)


def _rgba(color):
    color = color.lstrip("#")
    return bytes(int(color[i:i + 2], 16) for i in (0, 2, 4)) + b"\xff"


def _png(lado):
    """El dibujo escalado a lado x lado (vecino más cercano), como PNG RGBA."""
    filas = []
    for y in range(lado):
        fila = DIBUJO[y * len(DIBUJO) // lado]
        pixeles = b"".join(
            _rgba(COLORES[c]) if (c := fila[x * len(fila) // lado]) in COLORES else b"\0\0\0\0"
            for x in range(lado))
        filas.append(b"\0" + pixeles)            # filtro 0 por fila

    def bloque(tipo, datos):
        return (struct.pack(">I", len(datos)) + tipo + datos
                + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + bloque(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 6, 0, 0, 0))
            + bloque(b"IDAT", zlib.compress(b"".join(filas), 9))
            + bloque(b"IEND", b""))


def ico(tamanos=TAMANOS) -> bytes:
    imagenes = [_png(t) for t in tamanos]
    cabecera = struct.pack("<HHH", 0, 1, len(imagenes))
    desplazamiento = 6 + 16 * len(imagenes)
    entradas = b""
    for t, img in zip(tamanos, imagenes):
        lado = t if t < 256 else 0                # 0 significa 256
        entradas += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(img), desplazamiento)
        desplazamiento += len(img)
    return cabecera + entradas + b"".join(imagenes)


if __name__ == "__main__":
    destino = Path(__file__).resolve().parent / "vplus-idle.ico"
    destino.write_bytes(ico())
    print(f"{destino} ({destino.stat().st_size} bytes)")
