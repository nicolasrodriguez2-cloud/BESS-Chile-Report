"""Coordinador Eléctrico Nacional — Informe Mensual.

- Tabla 1.1 de capacidad instalada por tecnología (alimenta la hoja Energy Matrix).
- Figura 2, centrales en pruebas (alimenta BESS in test MW, columna O). Dos formatos:
  torta con porcentajes (informes antiguos: total x % de "*BESS") y barras con MW por
  categoría (informes recientes: suma de las categorías "+ BESS").
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..modelos import ExtraccionError, Periodo
from ..pdf import texto
from ..periodos import de_cierre_coordinador

# nombre en la hoja Energy Matrix -> rótulo en el informe
_ROTULOS = {
    "Reservoir Hydraulics": "Embalse",
    "Run of the River Hydraulics": "Pasada",
    "Natural Gas": "Gas Natural",
    "Coal": "Carbón",
    "Diesel": "Diésel",
    "Other thermal": r"Otros Térmicos\*?",
    "Eolic": "Eólica",
    "Solar Thermal": "Termosolar",
    "Solar PV": "Solar",
    "Geothermal": "Geotérmica",
}
CATEGORIAS = tuple(_ROTULOS)  # orden de las filas 3 a 12 de Energy Matrix


@dataclass(frozen=True)
class LecturaCoordinador:
    periodo: Periodo
    categorias: dict[str, float]  # MW
    total_reportado: float  # MW, tal como lo dice el texto del informe (puede traer errores de tipeo)
    pruebas_bess_mw: float  # MW de centrales híbridas con BESS en pruebas (no BESS puro)
    pruebas_bess_formula: str  # cómo se obtuvo, sin '=': '128+670' (barras) o '2357.2*0.56' (torta)


def _num(s: str) -> float:
    """'4.130,61' -> 4130.61; '40.205' -> 40205.0."""
    return float(s.replace(".", "").replace(",", "."))


def _region_capacidad(t: str) -> str:
    """Sección 1.1 real (la que trae 'alcanzó los … MW'); el índice también nombra '1.1. Capacidad Instalada'."""
    for ini in re.finditer(r"1\.1\.\s*Capacidad Instalada", t, re.IGNORECASE):
        for f in re.finditer(r"1\.2\.\s*Generaci", t, re.IGNORECASE):
            if f.start() > ini.start() and "alcanzó los" in t[ini.start():f.start()]:
                return t[ini.start():f.start()]
    raise ExtraccionError("no está la sección '1.1. Capacidad Instalada' con 'alcanzó los … MW'")


def _g(v: float) -> str:
    return f"{v:g}"


def _porcentaje_bess(seccion: str) -> str | None:
    """Porcentaje bajo el rótulo '*BESS [n]': la primera cifra con '%' de la línea siguiente más cercana a esa columna
    (en enero el rótulo comparte línea con 'Eólica [n]', así que no basta con tomar la primera)."""
    lineas = seccion.splitlines()
    for i, l in enumerate(lineas):
        r = re.search(r"\*BESS \[\d+\]", l)
        if not r:
            continue
        centro = (r.start() + r.end()) / 2
        for sig in lineas[i + 1:i + 3]:
            cand = [(abs((m.start() + m.end()) / 2 - centro), m.group(1)) for m in re.finditer(r"([\d]+,\d+)%", sig)]
            if cand:
                return min(cand)[1]
    return None


def _pruebas_bess(t: str) -> tuple[float, str]:
    fin = re.search(r"Figura 2:", t)
    previos = [m for m in re.finditer(r"3\.1\.1\.\s*Centrales en etapa de Puesta en Servicio", t, re.IGNORECASE)
               if fin and m.start() < fin.start()]
    if not fin or not previos:
        raise ExtraccionError("no está la Figura 2 de centrales en etapa de puesta en servicio")
    seccion = t[previos[-1].start():fin.start()]  # la última mención antes de la figura (la primera es el índice)

    # formato antiguo: torta con "<total> MW" y "*BESS [n]" seguido de su porcentaje
    pct_txt = _porcentaje_bess(seccion)
    total = re.search(r"([\d\.]+,\d)\s*MW", seccion)
    if pct_txt and total:
        tot, frac = _num(total.group(1)), _num(pct_txt) / 100
        return round(tot * frac, 1), f"{_g(tot)}*{_g(frac)}"

    # formato nuevo: barras "<MW> [n]" sobre una fila de rótulos; cada valor va al rótulo más cercano
    lineas = seccion.splitlines()
    valores = [(m.start() + len(m.group(0)) / 2, _num(m.group(1)))
               for l in lineas for m in re.finditer(r"(\d[\d\.]*) \[\d+\]", l)]
    fila_rotulos = next((l for l in lineas if "+ BESS" in l and "Solar" in l), None)
    if not valores or fila_rotulos is None:
        raise ExtraccionError("la Figura 2 no tiene ni torta con '*BESS' ni barras con rótulos '+ BESS'")
    rotulos = [(m.start() + len(m.group(0)) / 2, m.group(0))
               for m in re.finditer(r"Eólico \+ BESS|Solar \+ BESS|Hidroeléctrico|Termoeléctrica|Eólico|Solar", fila_rotulos)]
    sumandos: list[float] = []
    for x, mw in valores:
        _, rotulo = min(rotulos, key=lambda r: abs(r[0] - x))
        if "BESS" in rotulo:
            sumandos.append(mw)
    sumandos.sort()
    return sum(sumandos), "+".join(_g(v) for v in sumandos)


def extraer(pdf: Path) -> LecturaCoordinador:
    t = texto(pdf)
    region = _region_capacidad(t)
    cierre = re.search(r"al cierre de [A-Za-zÁÉÍÓÚáéíóúñÑ]+ de \d{4}", region)
    if not cierre:
        raise ExtraccionError(f"{pdf.name}: falta 'al cierre de <mes> de <año>' en la sección de capacidad")
    periodo = de_cierre_coordinador(cierre.group(0))
    total = re.search(r"alcanzó los ([\d\.]+(?:,\d+)?) MW", region)
    if not total:
        raise ExtraccionError(f"{pdf.name}: falta 'alcanzó los … MW'")

    categorias: dict[str, float] = {}
    for nombre, rotulo in _ROTULOS.items():
        m = re.search(rf"(?<![\wÀ-ÿ]){rotulo}\s+([\d\.]+(?:,\d+)?)\s+[\d,]+%", region)
        if not m:
            raise ExtraccionError(f"{pdf.name}: no está la categoría {rotulo!r} en la tabla de capacidad")
        categorias[nombre] = _num(m.group(1))
    mw, formula = _pruebas_bess(t)
    return LecturaCoordinador(periodo, categorias, _num(total.group(1)), mw, formula)
