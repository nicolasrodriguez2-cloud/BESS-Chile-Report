"""Tipos compartidos del pipeline."""
from __future__ import annotations

from dataclasses import dataclass

# (MW, MWh)
Triple = tuple[int, int]


@dataclass(frozen=True, order=True)
class Periodo:
    """Mes de los datos (el real, leído dentro del documento)."""

    año: int
    mes: int


class ExtraccionError(Exception):
    """El PDF no tiene la estructura esperada: no se devuelve ningún dato."""


class FormatoAnterior(ExtraccionError):
    """Informe de un mes viejo, con otro formato, que el extractor no lee; ese mes ya está cargado a mano en el Excel."""


class FueraDeRango(Exception):
    """El período no tiene fila/columna en el Excel (las filas de la hoja BESS son de 2026)."""


class CeldaOcupada(Exception):
    """La celda ya tiene un dato: nunca se sobrescribe."""


@dataclass(frozen=True)
class Escritura:
    """Una celda a escribir. `formula` va sin el signo `=` (como en el XML del .xlsx)."""

    hoja: str
    ref: str
    valor: float | None = None
    formula: str | None = None
    cache: float | None = None
