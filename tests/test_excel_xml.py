import glob
import re
import shutil
import zipfile
from pathlib import Path

import openpyxl
import pytest

from pipeline.excel_xml import LibroXml, comparar_con_libreoffice
from pipeline.modelos import CeldaOcupada
from tests.conftest import RAIZ

ORIGINAL = Path(glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0])


@pytest.fixture
def copia(tmp_path):
    destino = tmp_path / "copia.xlsx"
    shutil.copyfile(ORIGINAL, destino)
    return destino


def _partes(ruta):
    z = zipfile.ZipFile(ruta)
    return z.namelist(), {n: z.read(n) for n in z.namelist()}


def test_escribe_una_celda_vacia_y_no_toca_los_graficos(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    libro.set_num("BESS", "E14", 1234)           # noviembre, vacía
    salida = tmp_path / "salida.xlsx"
    libro.guardar(salida)
    assert openpyxl.load_workbook(salida)["BESS"]["E14"].value == 1234
    nombres_a, a = _partes(ORIGINAL)
    nombres_b, b = _partes(salida)
    assert nombres_a == nombres_b                       # mismas partes y mismo orden
    for n in ("xl/charts/chart1.xml", "xl/charts/chart2.xml", "xl/drawings/drawing1.xml", "xl/drawings/drawing2.xml"):
        assert a[n] == b[n], n
    assert libro.verificar(ORIGINAL, salida) == []


def test_celda_ocupada_lanza_error(copia):
    libro = LibroXml.abrir(copia)
    with pytest.raises(CeldaOcupada):
        libro.set_num("BESS", "E12", 1)                  # ACERA septiembre ya está cargada
    with pytest.raises(CeldaOcupada):
        libro.set_formula("BESS", "Z12", "+(1+2)", 3)    # celda con fórmula


def test_formula_nueva_con_cache(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    libro.set_formula("BESS", "Z14", "+(10+5)", 15)
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    assert openpyxl.load_workbook(salida)["BESS"]["Z14"].value == "=+(10+5)"
    assert openpyxl.load_workbook(salida, data_only=True)["BESS"]["Z14"].value == 15


def test_actualizar_formula_derivada_y_cache_de_grafico(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    libro.actualizar_formula("Energy Matrix", "C25", "+K13", 123.0)   # permitido: celda derivada
    libro.set_cache_grafico("xl/charts/chart2.xml", "'Energy Matrix'!$C$17:$C$24", [0.1] * 8)
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    assert openpyxl.load_workbook(salida)["Energy Matrix"]["C25"].value == "=+K13"
    chart = zipfile.ZipFile(salida).read("xl/charts/chart2.xml").decode()
    assert chart.count("<c:v>0.1</c:v>") == 8
    assert libro.verificar(ORIGINAL, salida) == []


def test_mover_grafico_a_la_derecha(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    libro.mover_grafico_derecha("xl/drawings/drawing2.xml", min_col=12)  # el gráfico parte hoy en la columna 10 (K)
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    dibujo = zipfile.ZipFile(salida).read("xl/drawings/drawing2.xml").decode()
    assert re.search(r"<xdr:from><xdr:col>12</xdr:col>", dibujo)
    assert re.search(r"<xdr:to><xdr:col>22</xdr:col>", dibujo)      # conserva el ancho (10 columnas)


def test_reemplazar_filas_corre_lo_que_queda_debajo(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    antes = openpyxl.load_workbook(copia)["Market Share Estimate"]
    texto_103 = antes["B103"].value
    assert texto_103.startswith("Fabricante de estos proyectos")
    nuevas = [[f"Proyecto {i}", "Titular", 100 + i, 1000 + i, "En pruebas", "Se mantiene"] for i in range(7)]
    libro.reemplazar_filas("Market Share Estimate", 93, 101, nuevas)   # 9 filas -> 7: lo de abajo sube 2
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    ws = openpyxl.load_workbook(salida)["Market Share Estimate"]
    assert ws["A93"].value == "Proyecto 0" and ws["C99"].value == 106 and ws["A100"].value is None
    assert ws["B101"].value == texto_103 and ws["B103"].value != texto_103
    assert ws["A92"].value == "Proyecto"                                 # el encabezado no se mueve
    assert libro.verificar(ORIGINAL, salida) == []


@pytest.mark.slow
def test_recalculo_con_libreoffice_coincide_con_lo_guardado(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    libro.set_formula("BESS", "Z14", "+(10+5)", 15)
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    assert comparar_con_libreoffice(salida) == []
