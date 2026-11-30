import glob

import openpyxl
import pytest

from pipeline.fuentes.coordinador import extraer
from pipeline.validaciones import Veredicto, calibrar_rangos, horas, suma_categorias, suma_filas, variacion
from tests.conftest import RAIZ

C = RAIZ / "COORDINADOR"
EXCEL = glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0]


def test_suma_categorias_septiembre_ok():
    l = extraer(C / "202609_Coordinador_InformeMensual.pdf")
    assert suma_categorias(l.total_reportado, l.categorias) == Veredicto.OK  # 41.314,93 vs 41.314,9


def test_suma_categorias_agosto_ok():
    # categorías del cierre de agosto suman 41.192,77 y el informe dice 41.196,1 (0,008 %)
    cats = {"a": 4130.61, "b": 3382.18, "c": 5237.28, "d": 3138.25, "e": 3109.90, "f": 1014.56,
            "g": 6870.71, "h": 114.40, "i": 14099.98, "j": 94.9}
    assert suma_categorias(41196.1, cats) == Veredicto.OK


def test_suma_categorias_umbrales():
    cats = {"x": 10000.0}
    assert suma_categorias(10050.0, cats) == Veredicto.ANOMALIA   # 0,5 %
    assert suma_categorias(10150.0, cats) == Veredicto.BLOQUEO    # 1,5 %


def test_total_con_error_de_tipeo_bloquea():
    # el informe de abril dice "39.3647,4 MW" (error de tipeo): leído como 393.647,4 no cuadra con las categorías
    l = extraer(C / "CEN_Informe_Mensual_SEN_Abr26.pdf")
    assert suma_categorias(l.total_reportado, l.categorias) == Veredicto.BLOQUEO


def test_horas():
    assert horas(3672, 17202) == Veredicto.OK
    assert horas(100, 900) == Veredicto.BLOQUEO
    assert horas(100, 150) == Veredicto.BLOQUEO
    assert horas(0, 0) == Veredicto.OK


def test_suma_filas():
    assert suma_filas(3565, [2093, 45, 1356, 71]) == Veredicto.OK
    assert suma_filas(5346, [2848, 2158, 340]) == Veredicto.OK
    assert suma_filas(6361, [3248, 0, 2764, 0, 340, 10]) == Veredicto.OK   # marzo: redondeo de 1 MW
    assert suma_filas(3565, [2093, 45, 1356]) == Veredicto.BLOQUEO         # falta una fila


def test_variacion():
    assert variacion(None, 3125, 0.5) == Veredicto.OK
    assert variacion(3116, 3125, 0.5) == Veredicto.OK
    assert variacion(3116, 6000, 0.5) == Veredicto.BLOQUEO


def test_calibrar_rangos_cubre_todo_el_historico():
    rangos = calibrar_rangos(__import__("pathlib").Path(EXCEL))
    ws = openpyxl.load_workbook(EXCEL, data_only=True)["BESS"]
    assert rangos
    for col, max_ratio in rangos.items():
        assert max_ratio > 0
        previo = None
        for fila in range(4, 16):
            v = ws[f"{col}{fila}"].value
            if isinstance(v, (int, float)):
                if previo:
                    assert variacion(previo, v, max_ratio) == Veredicto.OK, (col, fila)
                previo = v
