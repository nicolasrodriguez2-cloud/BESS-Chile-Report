"""Generadoras de Chile — Boletín mensual: página de almacenamiento.

Datos: tabla de configuraciones (BESS (+ FV), BESS, ..., Total) y los tres bloques
"x MW (y MWh)" de operación, pruebas y construcción. Se validan entre sí.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..modelos import ExtraccionError, Periodo, Triple
from ..pdf import entero, texto
from ..periodos import de_resumen_generadoras

TOLERANCIA_MW = 2  # los componentes del PDF están redondeados por separado

_PAR_MW_MWH = re.compile(r"([\d\.]+)\s*MW\s*\(\s*([\d\.]+)\s*M?Wh\s*\)")  # el PDF de abril trae "Wh"
_FILA = re.compile(r"(BESS[^\d]*?|Total)\s{2,}(\d[\d\.]*)\s+(\d[\d\.]*)\s+(\d[\d\.]*)(?!\d)")
_HUERFANA = re.compile(r"^\s{10,}(\d[\d\.]*)\s{2,}(\d[\d\.]*)\s{2,}(\d[\d\.]*)(?=\s{2,}|\s*$)")  # cifras de una fila cuya etiqueta quedó en la línea siguiente
_ETIQUETA = re.compile(r"^\s*(BESS[^\d]*?)\s*$")
_RESUMEN = re.compile(r"RESUMEN CIFRAS DEL MES DE\s+.*")


@dataclass(frozen=True)
class LecturaGeneradoras:
    periodo: Periodo
    operacion: Triple
    pruebas: Triple
    construccion: Triple
    filas: dict[str, tuple[int, int, int]]  # etiqueta -> (operación, pruebas, construcción) en MW


def _pagina_almacenamiento(t: str) -> str:
    for pagina in t.split("\f"):
        if "BESS (+ FV)" in pagina and re.search(r"^\s.*Total\s+\d", pagina, re.MULTILINE):
            return pagina
    raise ExtraccionError("no hay página con la tabla de configuraciones BESS (+ FV) … Total")


def extraer(pdf: Path) -> LecturaGeneradoras:
    t = texto(pdf)
    resumen = _RESUMEN.search(t)
    if not resumen:
        raise ExtraccionError(f"{pdf.name}: no está 'RESUMEN CIFRAS DEL MES DE …'")
    periodo = de_resumen_generadoras(resumen.group(0))

    pagina = _pagina_almacenamiento(t)
    lineas = pagina.splitlines()
    inicio = next(i for i, l in enumerate(lineas) if "BESS (+ FV)" in l)
    filas: dict[str, tuple[int, int, int]] = {}
    total: tuple[int, int, int] | None = None
    huerfana: tuple[int, int, int] | None = None
    for l in lineas[inicio:inicio + 14]:
        m = _FILA.search(l)
        if not m:
            h, e = _HUERFANA.search(l), _ETIQUETA.match(l)
            if h:  # el PDF de agosto imprime las cifras de "BESS (+ Eólico)" una línea antes que su etiqueta
                huerfana = (entero(h.group(1)), entero(h.group(2)), entero(h.group(3)))
            elif e and huerfana:
                filas[re.sub(r"\s+", " ", e.group(1)).strip()] = huerfana
                huerfana = None
            continue
        valores = (entero(m.group(2)), entero(m.group(3)), entero(m.group(4)))
        if m.group(1).strip() == "Total":
            total = valores
            break
        filas[re.sub(r"\s+", " ", m.group(1)).strip()] = valores
    if total is None or not filas:
        raise ExtraccionError(f"{pdf.name}: la tabla de configuraciones no tiene fila Total")
    for k, nombre in enumerate(("operación", "pruebas", "construcción")):
        suma = sum(f[k] for f in filas.values())
        if abs(suma - total[k]) > TOLERANCIA_MW:
            raise ExtraccionError(f"{pdf.name}: las filas de {nombre} suman {suma} y el Total dice {total[k]}")

    pares = _PAR_MW_MWH.findall(pagina)
    if len(pares) < 3:
        raise ExtraccionError(f"{pdf.name}: faltan los bloques 'x MW (y MWh)' de la página de almacenamiento")
    op, pr, co = ((entero(a), entero(b)) for a, b in pares[:3])
    for nombre, par, mw_total in (("operación", op, total[0]), ("pruebas", pr, total[1]), ("construcción", co, total[2])):
        if par[0] != mw_total:
            raise ExtraccionError(f"{pdf.name}: {nombre} dice {par[0]} MW en el bloque y {mw_total} en el Total de la tabla")
    return LecturaGeneradoras(periodo, op, pr, co, filas)
