"""Parseo del período real desde el texto de cada informe."""
from __future__ import annotations

import re
import unicodedata

from .modelos import ExtraccionError, Periodo

_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _mes(nombre: str) -> int | None:
    """'Septiembre', 'sept' y 'SEP' dan 9; lo que no es mes da None."""
    clave = _sin_acentos(nombre).lower()[:3]
    return _MESES.index(clave) + 1 if clave in _MESES and len(nombre) >= 3 else None


def _periodo(mes_txt: str, año: int, contexto: str) -> Periodo:
    mes = _mes(mes_txt)
    if mes is None:
        raise ExtraccionError(f"mes desconocido {mes_txt!r} en {contexto!r}")
    return Periodo(año, mes)


def de_titulo_acera(texto: str) -> Periodo:
    """Título de tabla de ACERA, p. ej. '... Octubre-26 [1]'."""
    for m in re.finditer(r"([A-Za-zÁÉÍÓÚáéíóúñÑ]{3,})-(\d{2})\b", texto):
        if _mes(m.group(1)) is not None:
            return Periodo(2000 + int(m.group(2)), _mes(m.group(1)))
    raise ExtraccionError(f"no hay período 'Mes-AA' en {texto[:80]!r}")


def de_resumen_generadoras(texto: str) -> Periodo:
    """'RESUMEN CIFRAS DEL MES DE SEPTIEMBRE 2026'."""
    for m in re.finditer(r"([A-Za-zÁÉÍÓÚáéíóúñÑ]{3,})\s+(\d{4})\b", texto):
        if _mes(m.group(1)) is not None:
            return Periodo(int(m.group(2)), _mes(m.group(1)))
    raise ExtraccionError(f"no hay período 'MES AAAA' en {texto[:80]!r}")


def de_cierre_coordinador(texto: str) -> Periodo:
    """'al cierre de septiembre de 2026' (los datos son de ese mes)."""
    m = re.search(r"al cierre de ([A-Za-zÁÉÍÓÚáéíóúñÑ]+) de (\d{4})", texto, re.IGNORECASE)
    if not m:
        raise ExtraccionError(f"no hay 'al cierre de <mes> de <año>' en {texto[:80]!r}")
    return _periodo(m.group(1), int(m.group(2)), texto[:80])


def de_corte_min(texto: str) -> Periodo:
    """'al 30 de octubre de 2026'."""
    m = re.search(r"al (\d{1,2}) de ([A-Za-zÁÉÍÓÚáéíóúñÑ]+) de (\d{4})", texto, re.IGNORECASE)
    if not m:
        raise ExtraccionError(f"no hay 'al <día> de <mes> de <año>' en {texto[:80]!r}")
    return _periodo(m.group(2), int(m.group(3)), texto[:80])
