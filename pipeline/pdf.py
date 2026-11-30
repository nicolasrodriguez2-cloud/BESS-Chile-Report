"""Lectura de texto de PDFs con poppler (`pdftotext`)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .modelos import ExtraccionError


def texto(pdf: Path, primera: int | None = None, ultima: int | None = None) -> str:
    """Texto del PDF con el diseño de columnas conservado."""
    cmd = ["pdftotext", "-layout"]
    if primera is not None:
        cmd += ["-f", str(primera), "-l", str(ultima if ultima is not None else primera)]
    r = subprocess.run([*cmd, str(pdf), "-"], capture_output=True, text=True)
    if r.returncode != 0:
        raise ExtraccionError(f"pdftotext falló en {pdf.name}: {r.stderr.strip()[:120]}")
    return r.stdout


def entero(s: str) -> int:
    """'3.672' -> 3672 (punto como separador de miles)."""
    return int(s.replace(".", ""))
