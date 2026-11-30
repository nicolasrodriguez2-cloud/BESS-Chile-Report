import hashlib
import urllib.error

import pytest

from pipeline import descarga
from pipeline.descarga import descargar

PDF = b"%PDF-1.7 contenido de prueba"


class _Resp:
    def __init__(self, datos):
        self._d = datos

    def read(self, n=-1):
        return self._d

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def _robots_abierto(monkeypatch):
    monkeypatch.setattr(descarga, "_robots_ok", lambda url, robots_url: True)


def test_descarga_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(descarga, "urlopen", lambda req, timeout=60: _Resp(PDF))
    d = descargar("https://x/y.pdf", "ACERA", tmp_path, nombre="202610_ACERA.pdf")
    assert d.estado == "guardado" and d.sha256 == hashlib.sha256(PDF).hexdigest()
    assert (tmp_path / "202610_ACERA.pdf").read_bytes() == PDF


@pytest.mark.parametrize("codigo", [401, 403, 429])
def test_bloqueo_no_reintenta(tmp_path, monkeypatch, codigo):
    llamadas = []

    def falso(req, timeout=60):
        llamadas.append(1)
        raise urllib.error.HTTPError(req.full_url, codigo, "x", {}, None)
    monkeypatch.setattr(descarga, "urlopen", falso)
    d = descargar("https://x/y.pdf", "ACERA", tmp_path)
    assert d.estado == "bloqueado" and d.ruta is None and len(llamadas) == 1


def test_robots_prohibe_no_descarga(tmp_path, monkeypatch):
    monkeypatch.setattr(descarga, "_robots_ok", lambda url, robots_url: False)
    monkeypatch.setattr(descarga, "urlopen", lambda *a, **k: pytest.fail("no debe pedir el archivo"))
    assert descargar("https://x/y.pdf", "ACERA", tmp_path).estado == "politica"


def test_no_es_pdf_es_fallo_tecnico(tmp_path, monkeypatch):
    monkeypatch.setattr(descarga, "urlopen", lambda req, timeout=60: _Resp(b"<html>no soy pdf</html>"))
    assert descargar("https://x/y.pdf", "ACERA", tmp_path).estado == "tecnico"
