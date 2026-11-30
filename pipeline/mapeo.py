"""De lecturas de cada fuente a celdas del Excel.

Hoja BESS: fila = 3 + mes (solo 2026). Energy Matrix: columna = letra del mes (enero = B … diciembre = M).
E. Abierta no se mapea (columnas H y X quedan sin alimentar).
"""
from __future__ import annotations

import re

from .excel_xml import LibroXml
from .fuentes.acera import LecturaAcera
from .fuentes.coordinador import CATEGORIAS, LecturaCoordinador
from .fuentes.generadoras import LecturaGeneradoras
from .fuentes.minenergia import LecturaMin
from .modelos import CeldaOcupada, Escritura, FueraDeRango, Periodo

MESES_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
LETRAS_MES = "BCDEFGHIJKLM"  # enero = B
CHART2 = "xl/charts/chart2.xml"
DIBUJO2 = "xl/drawings/drawing2.xml"
ESTILO_DATO, ESTILO_TOTAL = 4, 8  # estilos de la tabla de Energy Matrix


def fila_bess(p: Periodo) -> int:
    if p.año != 2026:
        raise FueraDeRango(f"la hoja BESS tiene filas solo para 2026; {p.año}-{p.mes:02d} no tiene fila")
    return 3 + p.mes


def _bess(p: Periodo, pares: dict[str, float]) -> list[Escritura]:
    r = fila_bess(p)
    return [Escritura("BESS", f"{col}{r}", valor=v) for col, v in pares.items()]


def escrituras_acera(l: LecturaAcera) -> list[Escritura]:
    return _bess(l.periodo, {"E": l.operacion[0], "J": l.operacion[1], "P": l.pruebas[0], "T": l.pruebas[1],
                             "AA": l.construccion[0], "AE": l.construccion[1]})


def escrituras_generadoras(l: LecturaGeneradoras) -> list[Escritura]:
    return _bess(l.periodo, {"C": l.operacion[0], "I": l.operacion[1], "M": l.pruebas[0], "S": l.pruebas[1],
                             "Y": l.construccion[0], "AD": l.construccion[1]})


def escrituras_min(l: LecturaMin, lamina: dict | None) -> list[Escritura]:
    """D = operativos y N = pruebas (de la tabla). Z = construcción (tabla) + declarado (lámina), solo si la lámina está resuelta."""
    r = fila_bess(l.periodo)
    salida = [Escritura("BESS", f"D{r}", valor=l.operativos_mw), Escritura("BESS", f"N{r}", valor=l.pruebas_mw)]
    if lamina is not None:
        suma = l.construccion_mw + lamina["declarado"]
        salida.append(Escritura("BESS", f"Z{r}", formula=f"+({l.construccion_mw}+{lamina['declarado']})", cache=suma))
    return salida


def escrituras_coordinador(l: LecturaCoordinador) -> list[Escritura]:
    """Solo la columna O de la hoja BESS (MW de centrales híbridas en pruebas). La matriz energética va por `aplicar_energy_matrix`."""
    formula = l.pruebas_bess_formula
    if "*" not in formula:  # suma de barras: se escribe como "+(a+b)", igual que Z9 y Z10; la torta ya viene como "total*fracción"
        formula = f"+({formula})"
    return [Escritura("BESS", f"O{fila_bess(l.periodo)}", formula=formula, cache=l.pruebas_bess_mw)]


def aplicar(libro: LibroXml, escrituras: list[Escritura]) -> None:
    """Escribe las celdas. Lanza CeldaOcupada si alguna ya tiene dato (nunca se sobrescribe)."""
    for e in escrituras:
        if e.formula is not None:
            libro.set_formula(e.hoja, e.ref, e.formula, e.cache)
        else:
            libro.set_num(e.hoja, e.ref, e.valor)


def _columna_del_resumen(libro: LibroXml) -> int | None:
    """Mes al que apunta hoy la tabla resumen (C25 = '+J13' -> 9)."""
    f = libro.formula("Energy Matrix", "C25")
    m = re.match(r"\+([A-Z])13$", f or "")
    return LETRAS_MES.index(m.group(1)) + 1 if m and m.group(1) in LETRAS_MES else None


def aplicar_energy_matrix(libro: LibroXml, l: LecturaCoordinador) -> None:
    """Agrega la columna del mes (filas 2-13). Si el mes es el más reciente, también recalcula la tabla resumen (filas 16-25),
    su caché y el gráfico `chart2` (título y posición)."""
    p = l.periodo
    if p.año != 2026:
        raise FueraDeRango(f"Energy Matrix tiene columnas solo para 2026; {p.año}-{p.mes:02d} no tiene columna")
    c = LETRAS_MES[p.mes - 1]
    try:
        libro.set_texto("Energy Matrix", f"{c}2", MESES_EN[p.mes - 1], ESTILO_DATO)
    except CeldaOcupada:
        pass  # el encabezado del mes ya existe
    for k, nombre in enumerate(CATEGORIAS):
        libro.set_num("Energy Matrix", f"{c}{3 + k}", l.categorias[nombre], ESTILO_DATO)
    total = sum(l.categorias.values())
    libro.set_formula("Energy Matrix", f"{c}13", f"+SUM({c}3:{c}12)", total, ESTILO_TOTAL)

    vigente = _columna_del_resumen(libro)
    if vigente is not None and p.mes < vigente:
        return  # mes anterior al del resumen: el resumen y el gráfico no retroceden
    v = l.categorias
    partes = {
        17: ((v["Reservoir Hydraulics"] + v["Run of the River Hydraulics"]), f"+SUM({c}3:{c}4)/${c}$13"),
        18: (v["Natural Gas"], f"+{c}5/${c}$13"),
        19: (v["Coal"], f"+{c}6/${c}$13"),
        20: (v["Diesel"], f"+{c}7/${c}$13"),
        21: (v["Other thermal"], f"+{c}8/${c}$13"),
        22: (v["Eolic"], f"+{c}9/${c}$13"),
        23: (v["Solar Thermal"] + v["Solar PV"], f"+({c}10+{c}11)/${c}$13"),
        24: (v["Geothermal"], f"+({c}12)/${c}$13"),
    }
    fracciones = []
    for fila, (mw, formula) in partes.items():
        frac = mw / total
        fracciones.append(frac)
        libro.actualizar_formula("Energy Matrix", f"C{fila}", formula, frac)
        libro.actualizar_cache("Energy Matrix", f"B{fila}", frac * total)
    libro.actualizar_formula("Energy Matrix", "C25", f"+{c}13", total)
    libro.actualizar_cache("Energy Matrix", "B25", total)
    libro.set_cache_grafico(CHART2, "'Energy Matrix'!$C$17:$C$24", fracciones)
    actual = re.search(r"\(([A-Z]+ \d{4})\)", libro.leer_parte(CHART2))
    if actual:
        libro.reemplazar_en_parte(CHART2, f"({actual.group(1)})", f"({MESES_EN[p.mes - 1].upper()} {p.año})")
    libro.mover_grafico_derecha(DIBUJO2, min_col=p.mes + 1)  # la columna del mes es la n.º `mes` (base 0): el gráfico parte después
