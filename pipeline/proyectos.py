"""Main Future Projects: sincroniza la lista del Excel con el último reporte de Min. Energía.

Hoja "Market Share Estimate", sección 7: encabezado en la fila 92, proyectos desde la fila 93.
Solo proyectos que aún no están en operación y con >= 1.000 MWh. El resto de la hoja no se toca.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace

from .excel_xml import LibroXml
from .fuentes.minenergia import Proyecto
from .modelos import Periodo

UMBRAL_MWH = 1000
HOJA = "Market Share Estimate"
FILA_FUENTE, FILA_INICIO = 91, 93
_PALABRAS_VACIAS = {"bess", "parque", "fotovoltaico", "pfv", "hibrido", "de", "del", "la", "el", "y"}
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


@dataclass(frozen=True)
class FilaProyecto:
    nombre: str
    titular: str
    mw: int
    mwh: int
    etapa: str       # "En pruebas" | "En construccion (mar-27)" | "En operacion desde ago-2026"
    movimiento: str  # "Se mantiene" | "ALTA (...)" | "Cambia de etapa: ... (...)"


@dataclass
class Cambios:
    altas: list[str] = field(default_factory=list)
    bajas: list[str] = field(default_factory=list)
    cambios_etapa: list[tuple[str, str, str]] = field(default_factory=list)
    sin_aparecer: list[str] = field(default_factory=list)
    filas_nuevas: list[FilaProyecto] = field(default_factory=list)


def _tokens(nombre: str) -> frozenset[str]:
    s = "".join(c for c in unicodedata.normalize("NFD", nombre) if unicodedata.category(c) != "Mn").lower()
    return frozenset(t for t in re.sub(r"[^a-z0-9]+", " ", s).split() if t not in _PALABRAS_VACIAS)


def _tipo(etapa: str) -> str | None:
    e = etapa.lower()
    return "operacion" if e.startswith("en operacion") else "construccion" if e.startswith("en construccion") else "pruebas" if e.startswith("en pruebas") else None


def _fecha(etapa: str) -> str | None:
    m = re.search(r"\(([^)]+)\)", etapa)
    return m.group(1) if m else None


def _texto_etapa(p: Proyecto, respaldo: str | None = None) -> str:
    if p.etapa == "pruebas":
        return "En pruebas"
    fecha = p.fecha_estimada or respaldo
    return f"En construccion ({fecha})" if fecha else "En construccion"


def _emparejar(fila: FilaProyecto, reporte: list[Proyecto], usados: set[int]) -> Proyecto | None:
    """Mismo conjunto de palabras del nombre, o misma capacidad (MW y MWh) con una de las dos listas de palabras contenida en la otra."""
    t = _tokens(fila.nombre)
    libres = [p for p in reporte if id(p) not in usados]
    for p in libres:
        if t and _tokens(p.nombre) == t:
            return p
    for p in libres:
        tp = _tokens(p.nombre)
        if (p.mw, p.mwh) == (fila.mw, fila.mwh) and t and tp and (t <= tp or tp <= t):
            return p
    return None


def sincronizar(actual: list[FilaProyecto], reporte: list[Proyecto], etiqueta: str) -> Cambios:
    """Compara la tabla del Excel con un reporte. `etiqueta` p. ej. "Min. Energia oct-26"."""
    c = Cambios()
    usados: set[int] = set()
    for fila in actual:
        actual_tipo = _tipo(fila.etapa)
        p = _emparejar(fila, reporte, usados)
        if p is not None:
            usados.add(id(p))
        if actual_tipo == "operacion" or (p is not None and p.etapa == "operacion"):
            c.bajas.append(fila.nombre)  # ya está (o pasó a) operación: sale de la lista
            continue
        if p is None:
            c.sin_aparecer.append(fila.nombre)  # no se borra: puede estar cancelado o renombrado
            c.filas_nuevas.append(fila)
            continue
        movimiento = "Se mantiene"
        if actual_tipo != p.etapa:
            c.cambios_etapa.append((fila.nombre, actual_tipo or "?", p.etapa))
            movimiento = f"Cambia de etapa: {actual_tipo} -> {p.etapa} ({etiqueta})"
        elif p.etapa == "construccion" and p.fecha_estimada and _fecha(fila.etapa) != p.fecha_estimada:
            movimiento = f"Cambia fecha estimada: {_fecha(fila.etapa)} -> {p.fecha_estimada} ({etiqueta})"
        c.filas_nuevas.append(replace(fila, etapa=_texto_etapa(p, _fecha(fila.etapa)), movimiento=movimiento))
    for p in reporte:
        if id(p) in usados or p.etapa == "operacion" or p.mwh < UMBRAL_MWH:
            continue
        c.altas.append(p.nombre)
        c.filas_nuevas.append(FilaProyecto(p.nombre, p.titular, p.mw, p.mwh, _texto_etapa(p), f"ALTA ({etiqueta})"))
    return c


def leer_tabla(libro: LibroXml) -> list[FilaProyecto]:
    """Filas de la tabla desde la 93 hasta la primera con el nombre vacío."""
    filas = []
    for v in libro.leer_filas(HOJA, FILA_INICIO, FILA_INICIO + 100, columnas=6):
        if not v[0]:
            break
        filas.append(FilaProyecto(str(v[0]), str(v[1] or ""), int(v[2] or 0), int(v[3] or 0), str(v[4] or ""), str(v[5] or "")))
    return filas


def actualizar_tabla(libro: LibroXml, reporte: list[Proyecto], periodo: Periodo) -> Cambios:
    """Sincroniza la tabla del Excel con el reporte del mes `periodo` y la reescribe (corriendo lo que queda debajo)."""
    actual = leer_tabla(libro)
    etiqueta = f"Min. Energia {_MESES[periodo.mes - 1][:3]}-{periodo.año % 100:02d}"
    cambios = sincronizar(actual, reporte, etiqueta)
    filas = [[f.nombre, f.titular, f.mw, f.mwh, f.etapa, f.movimiento] for f in cambios.filas_nuevas]
    libro.reemplazar_filas(HOJA, FILA_INICIO, FILA_INICIO + len(actual) - 1, filas)
    libro.actualizar_texto(HOJA, f"A{FILA_FUENTE}", f"Fuente: Ministerio de Energia, Reporte de Proyectos {_MESES[periodo.mes - 1]} {periodo.año} (/MIN ENERGIA/).")
    return cambios
