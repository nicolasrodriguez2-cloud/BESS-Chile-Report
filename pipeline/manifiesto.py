"""Registro de los reportes ya procesados (estado/manifiesto.json): permite actualizar solo lo que cambió."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .modelos import Periodo


def _k(p: Periodo) -> str:
    return f"{p.año}-{p.mes:02d}"


class Manifiesto:
    def __init__(self, ruta: Path, reportes: list[dict]):
        self.ruta = ruta
        self.reportes = reportes

    @classmethod
    def cargar(cls, ruta: Path) -> "Manifiesto":
        ruta = Path(ruta)
        datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {"reportes": []}
        return cls(ruta, datos["reportes"])

    def guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps({"reportes": self.reportes}, ensure_ascii=False, indent=2), encoding="utf-8")

    def es_nuevo(self, fuente: str, periodo: Periodo, sha256: str) -> bool:
        """Nuevo = no hay un registro de esa fuente y período con ese mismo contenido."""
        return not any(r["fuente"] == fuente and r["periodo"] == _k(periodo) and r["sha256"] == sha256 for r in self.reportes)

    def tiene_periodo(self, fuente: str, periodo: Periodo) -> bool:
        return any(r["fuente"] == fuente and r["periodo"] == _k(periodo) for r in self.reportes)

    def conocida_url(self, url: str) -> bool:
        return any(url in (r.get("url"), r.get("origen")) for r in self.reportes)

    def conocido_sha(self, sha256: str) -> bool:
        return any(r["sha256"] == sha256 for r in self.reportes)

    def registrar(self, fuente: str, periodo: Periodo, url: str | None, sha256: str, valores: dict, origen: str | None = None) -> None:
        self.reportes.append({
            "fuente": fuente, "periodo": _k(periodo), "url": url, "origen": origen, "sha256": sha256,
            "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "valores": valores,
        })
