"""Descarga de PDFs: respeta robots.txt, para ante 401/403/429 y no reintenta."""
from __future__ import annotations

import hashlib
import re
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import yaml

UA = "BESS-Chile-Report-bot/1.0"
MAX_BYTES = 60 * 1024 * 1024
RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Descarga:
    ruta: Path | None
    sha256: str | None
    estado: str  # "guardado" | "bloqueado" (401/403/429) | "politica" (robots) | "tecnico"
    detalle: str = ""


def _robots_ok(url: str, robots_url: str | None) -> bool:
    p = urlparse(url)
    rp = robotparser.RobotFileParser()
    rp.set_url(robots_url or f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()  # 401/403 en robots.txt cuenta como "no"
    except Exception:  # noqa: BLE001 - robots ilegible: se sigue y queda en el informe
        return True
    return rp.can_fetch("*", url)


def _robots_url_de(fuente: str, fuentes_yml: Path) -> str | None:
    for f in yaml.safe_load(fuentes_yml.read_text(encoding="utf-8")):
        if f.get("nombre") == fuente:
            return f.get("robots_url")
    return None


def descargar(url: str, fuente: str, carpeta: Path, nombre: str | None = None, *, fuentes_yml: Path = RAIZ / "fuentes.yml") -> Descarga:
    if not _robots_ok(url, _robots_url_de(fuente, fuentes_yml)):
        return Descarga(None, None, "politica", "robots.txt no permite la ruta")
    try:
        with urlopen(Request(url, headers={"User-Agent": UA}), timeout=60) as r:
            datos = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            return Descarga(None, None, "bloqueado", f"HTTP {e.code}")
        return Descarga(None, None, "tecnico", f"HTTP {e.code}")
    except Exception as e:  # noqa: BLE001
        return Descarga(None, None, "tecnico", str(e)[:120])
    if len(datos) > MAX_BYTES:
        return Descarga(None, None, "tecnico", "archivo demasiado grande")
    if not datos.startswith(b"%PDF"):
        return Descarga(None, None, "tecnico", "no es un PDF")
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / re.sub(r"[^\w.\- ]", "_", nombre or Path(urlparse(url).path).name or "reporte.pdf")
    destino.write_bytes(datos)
    return Descarga(destino, hashlib.sha256(datos).hexdigest(), "guardado")
