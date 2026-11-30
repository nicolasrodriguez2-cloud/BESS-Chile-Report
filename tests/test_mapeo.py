import dataclasses
import glob
import shutil
import zipfile
from pathlib import Path

import openpyxl
import pytest

from pipeline.excel_xml import LibroXml
from pipeline.fuentes import acera, coordinador, generadoras, minenergia
from pipeline.mapeo import aplicar, aplicar_energy_matrix, escrituras_acera, escrituras_coordinador, escrituras_generadoras, escrituras_min
from pipeline.modelos import FueraDeRango, Periodo
from tests.conftest import RAIZ

ORIGINAL = Path(glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0])


def _por_ref(escrituras):
    return {e.ref: e for e in escrituras}


def test_acera_septiembre():
    e = _por_ref(escrituras_acera(acera.extraer(RAIZ / "ACERA" / "202609_ACERA.pdf")))
    assert {r: e[r].valor for r in e} == {"E12": 3125, "J12": 13555, "P12": 3017, "T12": 13735, "AA12": 5130, "AE12": 22123}
    assert all(x.hoja == "BESS" for x in e.values())


def test_generadoras_septiembre():
    e = _por_ref(escrituras_generadoras(generadoras.extraer(RAIZ / "GENERADORAS" / "Boletin_septiembre_2026.pdf")))
    assert {r: e[r].valor for r in e} == {"C12": 3565, "I12": 16089, "M12": 2521, "S12": 10941, "Y12": 5346, "AD12": 23402}


def test_min_octubre_con_lamina_usa_la_tabla_y_escribe_z_como_formula():
    l = minenergia.extraer(RAIZ / "MIN ENERGIA" / "reporte_de_proyectos_-_octubre_2026.pdf")
    e = _por_ref(escrituras_min(l, {"declarado": 819}))
    assert e["D13"].valor == 3880 and e["N13"].valor == 2887          # pruebas: vale la tabla, no el texto (2.917)
    assert e["Z13"].formula == "+(3607+819)" and e["Z13"].cache == 4426


def test_min_sin_lamina_no_escribe_z():
    l = minenergia.extraer(RAIZ / "MIN ENERGIA" / "reporte_de_proyectos_-_octubre_2026.pdf")
    assert "Z13" not in _por_ref(escrituras_min(l, None))


def test_coordinador_columna_o_con_formula():
    l = coordinador.extraer(RAIZ / "COORDINADOR" / "202609_Coordinador_InformeMensual.pdf")
    e = _por_ref(escrituras_coordinador(l))
    assert e["O12"].formula == "+(128+670)" and e["O12"].cache == 798


def test_2027_fuera_de_rango():
    l = acera.extraer(RAIZ / "ACERA" / "202609_ACERA.pdf")
    with pytest.raises(FueraDeRango):
        escrituras_acera(dataclasses.replace(l, periodo=Periodo(2027, 1)))


@pytest.fixture
def copia(tmp_path):
    destino = tmp_path / "copia.xlsx"
    shutil.copyfile(ORIGINAL, destino)
    return destino


def _noviembre():
    """Las cifras de septiembre del Coordinador presentadas como noviembre: la columna L está vacía."""
    l = coordinador.extraer(RAIZ / "COORDINADOR" / "202609_Coordinador_InformeMensual.pdf")
    return dataclasses.replace(l, periodo=Periodo(2026, 11))


def test_energy_matrix_mes_nuevo_mueve_el_resumen_y_el_grafico(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    aplicar_energy_matrix(libro, _noviembre())
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    ws = openpyxl.load_workbook(salida)["Energy Matrix"]
    assert ws["L2"].value == "November" and ws["L11"].value == 14081.15
    assert ws["L13"].value == "=+SUM(L3:L12)"
    assert ws["C25"].value == "=+L13" and ws["C17"].value == "=+SUM(L3:L4)/$L$13" and ws["C23"].value == "=+(L10+L11)/$L$13"
    valores = openpyxl.load_workbook(salida, data_only=True)["Energy Matrix"]
    assert valores["C25"].value == pytest.approx(41314.93, abs=0.01)
    chart = zipfile.ZipFile(salida).read("xl/charts/chart2.xml").decode()
    assert "(NOVEMBER 2026)" in chart
    assert '<xdr:from><xdr:col>12</xdr:col>' in zipfile.ZipFile(salida).read("xl/drawings/drawing2.xml").decode()
    assert libro.verificar(ORIGINAL, salida) == []


def test_energy_matrix_mes_pasado_no_mueve_el_resumen(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    l = dataclasses.replace(_noviembre(), periodo=Periodo(2026, 8))     # agosto: su columna (I) está vacía
    aplicar_energy_matrix(libro, l)
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    ws = openpyxl.load_workbook(salida)["Energy Matrix"]
    assert ws["I11"].value == 14081.15 and ws["I13"].value == "=+SUM(I3:I12)"
    assert ws["C25"].value == "=+J13"                                    # el resumen sigue en septiembre


def test_aplicar_escrituras_y_celda_ocupada(copia, tmp_path):
    libro = LibroXml.abrir(copia)
    l = acera.extraer(RAIZ / "ACERA" / "202609_ACERA.pdf")
    from pipeline.modelos import CeldaOcupada
    with pytest.raises(CeldaOcupada):
        aplicar(libro, escrituras_acera(l))          # septiembre ya está cargado: no se pisa
