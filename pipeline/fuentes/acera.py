"""ACERA — Boletín de Estadísticas: Tabla 6, fila BESS (operación, pruebas, construcción)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..modelos import ExtraccionError, Periodo, Triple
from ..pdf import entero, texto
from ..periodos import de_titulo_acera

_PAR = r"([\d\.]+)\s+–\s+([\d\.]+)"
_FILA_BESS = re.compile(rf"^\s*BESS\s+{_PAR}\s+{_PAR}\s+{_PAR}", re.MULTILINE)
_TITULO = re.compile(r"^.*Tabla 6: Capacidad instalada de Almacenamiento.*$", re.MULTILINE)


@dataclass(frozen=True)
class LecturaAcera:
    periodo: Periodo
    operacion: Triple
    pruebas: Triple
    construccion: Triple


def extraer(pdf: Path) -> LecturaAcera:
    t = texto(pdf)
    titulo = _TITULO.search(t)
    if not titulo:
        raise ExtraccionError(f"{pdf.name}: no está el título 'Tabla 6: Capacidad instalada de Almacenamiento'")
    periodo = de_titulo_acera(titulo.group(0))
    fila = _FILA_BESS.search(t, titulo.end())
    if not fila:
        raise ExtraccionError(f"{pdf.name}: no hay fila BESS con tres pares MW – MWh bajo la Tabla 6")
    n = [entero(x) for x in fila.groups()]
    return LecturaAcera(periodo, (n[0], n[1]), (n[2], n[3]), (n[4], n[5]))
