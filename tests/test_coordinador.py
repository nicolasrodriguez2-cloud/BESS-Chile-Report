import pytest

from pipeline.fuentes import coordinador
from pipeline.fuentes.coordinador import CATEGORIAS, extraer
from pipeline.modelos import ExtraccionError, Periodo
from tests.conftest import RAIZ, excel_val

C = RAIZ / "COORDINADOR"
# Informes con el formato antiguo de la Fig. 2 (torta con porcentajes). El nombre es el mes de publicación;
# los datos son del mes anterior (el período sale del texto "al cierre de …").
ANTIGUOS = ["CEN_Informe_Mensual_SEN_Feb26.pdf", "CEN_Informe_Mensual_SEN_Mar26.pdf",
            "CEN_Informe_Mensual_SEN_Abr26.pdf", "CEN_Informe_Mensual_SEN_May26.pdf",
            "CEN_Informe_Mensual_SEN_Jun26.pdf", "CEN_Informe_Mensual_SEN_Jul26.pdf",
            "CEN_Informe_Mensual_SEN_Ago26_v2.pdf"]


@pytest.mark.parametrize("nombre", ANTIGUOS)
def test_categorias_coinciden_con_energy_matrix(nombre):
    l = extraer(C / nombre)
    col = "BCDEFGHIJ"[l.periodo.mes - 1]  # enero = B
    assert set(l.categorias) == set(CATEGORIAS)
    for k, nombre_cat in enumerate(CATEGORIAS):
        esperado = excel_val("Energy Matrix", f"{col}{3 + k}")
        assert l.categorias[nombre_cat] == pytest.approx(esperado, abs=1e-6), (l.periodo, nombre_cat)


@pytest.mark.parametrize("nombre", ANTIGUOS)
def test_bess_en_pruebas_formato_antiguo_coincide_con_columna_o(nombre):
    l = extraer(C / nombre)
    esperado = excel_val("BESS", f"O{3 + l.periodo.mes}")  # método histórico: total en pruebas x % de "*BESS"
    assert l.pruebas_bess_mw == pytest.approx(esperado, abs=0.1)


def test_septiembre_formato_nuevo():
    l = extraer(C / "202609_Coordinador_InformeMensual.pdf")
    assert l.periodo == Periodo(2026, 9)
    assert l.categorias["Solar PV"] == 14081.15
    assert l.categorias["Other thermal"] == 1024.22
    assert l.categorias["Solar Thermal"] == 114.40
    assert l.total_reportado == 41314.9
    assert l.pruebas_bess_mw == 798  # Eólico + BESS 128 + Solar + BESS 670
    assert l.pruebas_bess_formula == "128+670"
    for k, nombre_cat in enumerate(CATEGORIAS):
        assert l.categorias[nombre_cat] == pytest.approx(excel_val("Energy Matrix", f"J{3 + k}"), abs=1e-6)


def test_falla_sin_tabla_de_capacidad():
    with pytest.raises(ExtraccionError):
        extraer(RAIZ / "ACERA" / "202610_ACERA.pdf")


def test_falla_si_falta_una_categoria(monkeypatch):
    real = coordinador.texto(C / "202609_Coordinador_InformeMensual.pdf")
    monkeypatch.setattr(coordinador, "texto", lambda pdf: real.replace("Geotérmica", "Xxxxxxxxxx"))
    with pytest.raises(ExtraccionError):
        extraer(C / "202609_Coordinador_InformeMensual.pdf")


def test_formula_historica_en_formato_antiguo():
    l = extraer(C / "CEN_Informe_Mensual_SEN_Ago26_v2.pdf")  # total 2.357,2 MW x 56,0 %
    assert l.pruebas_bess_formula == "2357.2*0.56"


def test_porcentaje_bess_cuando_comparte_linea_con_otra_etiqueta():
    """En el informe de enero el rótulo '*BESS [4]' comparte línea con 'Eólica [3]'."""
    seccion = (
        "                                   Solar [45]\n"
        "                                     40,1%\n"
        "                                 1.751,9 MW\n"
        "                          *BESS [4]                      Eólica [3]\n"
        "                           21,9%                          27,5%\n"
        "                                Térmica [2]\n"
    )
    assert coordinador._porcentaje_bess(seccion) == "21,9"
