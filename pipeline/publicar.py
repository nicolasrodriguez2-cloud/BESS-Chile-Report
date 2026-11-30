"""Gate de publicación: commit directo solo con PUBLICAR=true y sin fallo de verificación del Excel."""
from __future__ import annotations

import subprocess
from collections import Counter
from pathlib import Path

from .semanal import Resultado

EXCEL = "Información_reportes_Mensuales.xlsx"


def _ejecutar(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def _mensaje(res: Resultado) -> str:
    por_reporte = Counter((f, f"{p.año}-{p.mes:02d}") for f, p, _ in res.escritas)
    if not por_reporte:
        return "Corrida semanal: se registran reportes ya reflejados en el Excel"
    detalle = "; ".join(f"{f} {mes}: {n} celdas" for (f, mes), n in sorted(por_reporte.items()))
    return f"Corrida semanal: {detalle}"


def publicar(res: Resultado, raiz: Path, activo: bool, *, rama: str = "main", ejecutor=_ejecutar) -> str:
    """Devuelve "solo_aviso", "bloqueado", "nada" o "commit". Nunca descarta un commit local ni hace force-push."""
    if not activo:
        return "solo_aviso"
    if "Excel" in res.fallos:
        return "bloqueado"  # la verificación del Excel falló: no se sube nada
    rutas = [EXCEL]
    if (raiz / "estado").exists():
        rutas.append("estado")
    ejecutor(["git", "add", "-A", "--", *rutas], cwd=raiz)
    if ejecutor(["git", "diff", "--cached", "--quiet"], cwd=raiz).returncode == 0:
        return "nada"
    ejecutor(["git", "commit", "-m", _mensaje(res)], cwd=raiz)
    if ejecutor(["git", "push", "origin", f"HEAD:{rama}"], cwd=raiz).returncode != 0:
        # alguien subió algo en el intertanto (p. ej. Nicolás un PDF): un solo rebase y se reintenta una vez
        if ejecutor(["git", "pull", "--rebase", "origin", rama], cwd=raiz).returncode != 0:
            raise RuntimeError("git pull --rebase falló; el commit queda en local, no se perdió nada")
        if ejecutor(["git", "push", "origin", f"HEAD:{rama}"], cwd=raiz).returncode != 0:
            raise RuntimeError("el push fue rechazado dos veces; el commit queda en local, no se perdió nada")
    return "commit"
