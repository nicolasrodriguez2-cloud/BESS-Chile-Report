"""Reglas de validación que deciden si una cifra se publica."""
from __future__ import annotations

from enum import Enum
from pathlib import Path

import openpyxl

UMBRAL_ANOMALIA = 0.002  # 0,2 %: hasta aquí la suma de categorías cuadra con el total
UMBRAL_BLOQUEO = 0.01    # 1 %: sobre esto no se publica
HORAS_MIN, HORAS_MAX = 2.0, 8.0
TOLERANCIA_FILAS_MW = 2  # los componentes del PDF están redondeados por separado
FACTOR_RANGO = 2.0       # el rango de variación es 2 x el mayor cambio mensual histórico
RANGO_MINIMO = 1.0       # al menos 100 %: el almacenamiento crece a saltos (ACERA ya tuvo +99 % en un mes); la regla busca errores gruesos


class Veredicto(Enum):
    OK = "ok"
    ANOMALIA = "anomalia"  # se publica y se anota
    BLOQUEO = "bloqueo"    # no se publica y se alerta


def suma_categorias(total_reportado: float, categorias: dict[str, float]) -> Veredicto:
    """Las categorías deben sumar el total que reporta el informe."""
    if total_reportado <= 0:
        return Veredicto.BLOQUEO
    desvio = abs(sum(categorias.values()) - total_reportado) / total_reportado
    if desvio <= UMBRAL_ANOMALIA:
        return Veredicto.OK
    return Veredicto.ANOMALIA if desvio <= UMBRAL_BLOQUEO else Veredicto.BLOQUEO


def horas(mw: float, mwh: float) -> Veredicto:
    """Duración implícita MWh/MW entre 2 y 8 horas (0 MW y 0 MWh es válido)."""
    if mw == 0:
        return Veredicto.OK if mwh == 0 else Veredicto.BLOQUEO
    return Veredicto.OK if HORAS_MIN <= mwh / mw <= HORAS_MAX else Veredicto.BLOQUEO


def suma_filas(total: float, filas: list[float]) -> Veredicto:
    """Las filas de una tabla deben sumar su total (±2 por redondeo)."""
    return Veredicto.OK if abs(sum(filas) - total) <= TOLERANCIA_FILAS_MW else Veredicto.BLOQUEO


def variacion(anterior: float | None, nuevo: float, max_ratio: float) -> Veredicto:
    """Cambio relativo contra el mes anterior dentro de `max_ratio`. Sin dato anterior no se compara."""
    if not anterior:
        return Veredicto.OK
    return Veredicto.OK if abs(nuevo - anterior) / abs(anterior) <= max_ratio else Veredicto.BLOQUEO


def calibrar_rangos(excel: Path) -> dict[str, float]:
    """Rango de variación por columna de la hoja BESS (filas 4-15) a partir de los cambios mensuales del histórico."""
    ws = openpyxl.load_workbook(excel, data_only=True)["BESS"]
    rangos: dict[str, float] = {}
    for col in ("C", "D", "E", "I", "J", "M", "N", "O", "P", "S", "T", "Y", "Z", "AA", "AD", "AE"):
        previo = None
        mayor = 0.0
        for fila in range(4, 16):
            v = ws[f"{col}{fila}"].value
            if isinstance(v, (int, float)):
                if previo:
                    mayor = max(mayor, abs(v - previo) / abs(previo))
                previo = v
        if previo is not None:
            rangos[col] = max(FACTOR_RANGO * mayor, RANGO_MINIMO)
    return rangos
