"""/actualizar y vplus_idle/actualizacion.py, contra un GitHub falso (un servidor local)."""

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from rich.console import Console

from vplus_idle import __version__, actualizacion
from vplus_idle.consola import IDLE
from vplus_idle.consola.comandos import ejecutar_comando
from vplus_idle.consola.comandos.actualizar import avisar_si_hay_nueva

INSTALADOR = b"MZ instalador falso " * 1000


class GitHubFalso:
    """Sirve /latest (el JSON de la API), el instalador y su .sha256."""

    def __init__(self):
        self.version = "9.9.9"
        self.huella = hashlib.sha256(INSTALADOR).hexdigest()
        self.con_huella = True
        self.con_instalador = True
        self.estado = 200
        self.pedidos = []
        github = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                github.pedidos.append((self.path, self.headers.get("User-Agent")))
                if self.path == "/latest":
                    cuerpo = json.dumps(github.release()).encode()
                elif self.path.endswith(".exe"):
                    cuerpo = INSTALADOR
                elif self.path.endswith(".sha256"):
                    cuerpo = f"{github.huella}  VPlusIDLE-Setup-{github.version}.exe\n".encode()
                else:
                    cuerpo = b""
                self.send_response(github.estado if self.path == "/latest" else 200)
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def release(self):
        nombre = f"VPlusIDLE-Setup-{self.version}.exe"
        assets = []
        if self.con_instalador:
            assets.append({"name": nombre, "size": len(INSTALADOR),
                           "browser_download_url": f"{self.url}/{nombre}"})
        if self.con_huella:
            assets.append({"name": nombre + ".sha256", "browser_download_url": f"{self.url}/{nombre}.sha256"})
        return {"tag_name": f"v{self.version}", "body": "- feat: algo nuevo\n- fix: algo arreglado",
                "html_url": f"{self.url}/release", "assets": assets}


@pytest.fixture
def github(monkeypatch):
    g = GitHubFalso()
    monkeypatch.setattr(actualizacion, "API", g.url + "/latest")
    yield g
    g.servidor.shutdown()


@pytest.fixture
def idle():
    i = IDLE(interactivo=False)
    i.consola = Console(record=True, width=120, force_terminal=False)
    yield i
    i.cerrar_backend()


def texto(idle):
    return idle.consola.export_text(clear=False)


# -- versiones ---------------------------------------------------------------------
@pytest.mark.parametrize("publicada, instalada, nueva", [
    ("0.3.0", "0.2.0", True), ("0.10.0", "0.9.9", True), ("v1.0.0", "0.2.0", True),
    ("0.2.0", "0.2.0", False), ("0.1.9", "0.2.0", False), ("0.2.1-beta", "0.2.0", True),
])
def test_es_mas_nueva(publicada, instalada, nueva):
    assert actualizacion.es_mas_nueva(publicada, instalada) is nueva


# -- consultar y descargar ----------------------------------------------------------
def test_ultima_lee_el_release(github):
    v = actualizacion.ultima()
    assert v.version == "9.9.9" and v.tamano == len(INSTALADOR)
    assert v.url_instalador.endswith("VPlusIDLE-Setup-9.9.9.exe") and v.url_huella.endswith(".sha256")
    assert "algo nuevo" in v.notas
    assert github.pedidos[0][1] == actualizacion.AGENTE   # User-Agent genérico, nada del usuario


def test_ultima_sin_red_o_sin_releases(github):
    github.estado = 404
    with pytest.raises(actualizacion.ErrorActualizacion, match="No pude consultar"):
        actualizacion.ultima()


def test_ultima_sin_instalador(github):
    github.con_instalador = False
    with pytest.raises(actualizacion.ErrorActualizacion, match="no trae instalador"):
        actualizacion.ultima()


def test_descargar_verifica_la_huella(github, tmp_path):
    avances = []
    ruta = actualizacion.descargar(actualizacion.ultima(), tmp_path, lambda b, t: avances.append((b, t)))
    assert ruta.read_bytes() == INSTALADOR
    assert avances[-1] == (len(INSTALADOR), len(INSTALADOR))


def test_descargar_borra_si_la_huella_no_coincide(github, tmp_path):
    github.huella = "0" * 64
    with pytest.raises(actualizacion.ErrorActualizacion, match="no coincide"):
        actualizacion.descargar(actualizacion.ultima(), tmp_path / "bajada")
    assert not list((tmp_path / "bajada").iterdir())


def test_limpiar_descargas_anteriores(tmp_path):
    vieja = tmp_path / (actualizacion.PREFIJO + "abc")
    vieja.mkdir()
    (vieja / "VPlusIDLE-Setup-0.1.0.exe").write_bytes(b"MZ")
    otra = tmp_path / "otra-cosa"
    otra.mkdir()
    actualizacion.limpiar_descargas(tmp_path)
    assert not vieja.exists() and otra.exists()


def test_descargar_sin_huella_no_instala(github, tmp_path):
    github.con_huella = False
    with pytest.raises(actualizacion.ErrorActualizacion, match="huella"):
        actualizacion.descargar(actualizacion.ultima(), tmp_path)


# -- /actualizar ----------------------------------------------------------------------
def test_ya_tiene_la_ultima(github, idle):
    github.version = __version__
    assert ejecutar_comando(idle, "/actualizar") is True
    assert "Ya tienes la última versión" in texto(idle)


def test_desde_el_codigo_fuente_no_instala(github, idle, monkeypatch):
    lanzados = []
    monkeypatch.setattr(actualizacion, "lanzar", lanzados.append)
    assert ejecutar_comando(idle, "/actualizar") is True
    assert "9.9.9" in texto(idle) and "git pull" in texto(idle)
    assert not lanzados


def test_instalada_descarga_lanza_y_sale(github, idle, monkeypatch, tmp_path):
    lanzados = []
    monkeypatch.setattr(actualizacion, "instalada", lambda: True)
    monkeypatch.setattr(actualizacion, "lanzar", lanzados.append)
    monkeypatch.setattr(actualizacion.tempfile, "mkdtemp", lambda prefix="": str(tmp_path))
    idle.preguntar = lambda t: "1"                      # Sí
    assert ejecutar_comando(idle, "/actualizar") is False   # la consola se cierra
    assert lanzados and lanzados[0].read_bytes() == INSTALADOR
    assert "se vuelve a abrir sola" in texto(idle)


def test_instalada_cancelar(github, idle, monkeypatch):
    lanzados = []
    monkeypatch.setattr(actualizacion, "instalada", lambda: True)
    monkeypatch.setattr(actualizacion, "lanzar", lanzados.append)
    idle.preguntar = lambda t: "2"                      # No
    assert ejecutar_comando(idle, "/actualizar") is True
    assert not lanzados and "Cancelado" in texto(idle)


def test_no_actualiza_con_un_programa_corriendo(github, idle, monkeypatch):
    monkeypatch.setattr(actualizacion, "instalada", lambda: True)
    idle.backend.en_fondo = "pick"
    assert ejecutar_comando(idle, "/actualizar") is True
    assert "Hay un programa corriendo (pick)" in texto(idle)


def test_sin_red_muestra_el_error(github, idle):
    github.estado = 500
    assert ejecutar_comando(idle, "/actualizar") is True
    assert "No pude consultar GitHub" in texto(idle)


# -- aviso al arrancar -------------------------------------------------------------------
def test_aviso_al_arrancar_una_vez_al_dia(github, idle, monkeypatch, tmp_path):
    monkeypatch.setenv("VPLUS_IDLE_ACTUALIZAR", "1")
    monkeypatch.setattr(actualizacion, "instalada", lambda: True)
    monkeypatch.setattr(actualizacion, "CACHE", tmp_path / "revision.json")
    avisar_si_hay_nueva(idle)
    assert "Hay una versión nueva de V+ IDLE: 9.9.9" in texto(idle)
    consultas = len(github.pedidos)
    avisar_si_hay_nueva(idle)                       # mismo día: no vuelve a consultar
    assert len(github.pedidos) == consultas


def test_aviso_apagado_en_el_codigo_fuente(github, idle, monkeypatch, tmp_path):
    monkeypatch.setenv("VPLUS_IDLE_ACTUALIZAR", "1")
    monkeypatch.setattr(actualizacion, "CACHE", tmp_path / "revision.json")
    avisar_si_hay_nueva(idle)
    assert not github.pedidos and "versión nueva" not in texto(idle)


def test_aviso_sin_red_no_dice_nada(github, idle, monkeypatch, tmp_path):
    monkeypatch.setenv("VPLUS_IDLE_ACTUALIZAR", "1")
    monkeypatch.setattr(actualizacion, "instalada", lambda: True)
    monkeypatch.setattr(actualizacion, "CACHE", tmp_path / "revision.json")
    github.estado = 503
    avisar_si_hay_nueva(idle)
    assert texto(idle).strip() == ""
    assert actualizacion.revisar_hoy()             # sin red no cuenta como revisado
