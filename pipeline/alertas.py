"""Alertas como Issues de GitHub (GitHub avisa por correo). Se abre uno con fallos, se actualiza si cambian y se cierra al resolverse."""
from __future__ import annotations

import json
import subprocess


def _gh(metodo: str, ruta: str, campos: dict | None = None):
    cmd = ["gh", "api", "-X", metodo, ruta]
    for k, v in (campos or {}).items():
        cmd += ["-f", f"{k}={v}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {metodo} {ruta} falló: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def _cuerpo(fallos: dict[str, str]) -> str:
    return "Fallos de la corrida semanal (se cierra solo cuando una corrida posterior no tenga fallos):\n\n" + "\n".join(
        f"- **{k}**: {v}" for k, v in fallos.items())


def sincronizar_issue(titulo: str, fallos: dict[str, str], repo: str, etiqueta: str, *, gh=_gh) -> str:
    """Devuelve "creado", "actualizado", "cerrado" o "sin_cambios"."""
    abiertos = gh("GET", f"repos/{repo}/issues?labels={etiqueta}&state=open")
    if not fallos:
        for i in abiertos:
            gh("PATCH", f"repos/{repo}/issues/{i['number']}", {"state": "closed"})
        return "cerrado" if abiertos else "sin_cambios"
    cuerpo = _cuerpo(fallos)
    if not abiertos:
        gh("POST", f"repos/{repo}/issues", {"title": titulo, "body": cuerpo, "labels[]": etiqueta})
        return "creado"
    if abiertos[0]["body"] == cuerpo:
        return "sin_cambios"
    gh("PATCH", f"repos/{repo}/issues/{abiertos[0]['number']}", {"body": cuerpo})
    return "actualizado"


def crear_issue(titulo: str, cuerpo: str, repo: str, etiqueta: str, *, gh=_gh) -> None:
    """Un issue nuevo (el resumen semanal del modo 'solo avisar'): cada semana llega su propio aviso."""
    gh("POST", f"repos/{repo}/issues", {"title": titulo, "body": cuerpo, "labels[]": etiqueta})
