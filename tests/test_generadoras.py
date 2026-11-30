import pytest

from pipeline.fuentes import generadoras
from pipeline.fuentes.generadoras import extraer
from pipeline.modelos import ExtraccionError, Periodo
from tests.conftest import RAIZ, excel_val

G = RAIZ / "GENERADORAS"
MESES = {
    "BoletinGeneradorasdeChile_Ene_2026.pdf": 1,
    "BoletinGeneradorasdeChile_Feb.pdf": 2,
    "BoletinGeneradorasdeChile-Marzo_2026.pdf": 3,
    "Boletinpdf_Abril_2026_revAS.pdf": 4,
    "Boletinpdf_mayo-1.pdf": 5,
    "Boletin_septiembre_2026.pdf": 9,
}
# El PDF dice una cosa y el Excel otra (ver tests/discrepancias.md): se prueba el valor del PDF.
DISCREPANCIAS = {(4, "AD"): 24924}


@pytest.mark.parametrize("nombre,mes", MESES.items())
def test_coincide_con_el_excel(nombre, mes):
    l = extraer(G / nombre)
    assert l.periodo == Periodo(2026, mes)
    fila = 3 + mes
    leido = {"C": l.operacion[0], "I": l.operacion[1], "M": l.pruebas[0], "S": l.pruebas[1],
             "Y": l.construccion[0], "AD": l.construccion[1]}
    for col, valor in leido.items():
        esperado = DISCREPANCIAS.get((mes, col), excel_val("BESS", f"{col}{fila}"))
        assert valor == esperado, f"mes {mes} columna {col}: PDF {valor} vs esperado {esperado}"


def test_septiembre_valores_y_filas():
    l = extraer(G / "Boletin_septiembre_2026.pdf")
    assert (l.operacion, l.pruebas, l.construccion) == ((3565, 16089), (2521, 10941), (5346, 23402))
    assert l.filas["BESS (+ FV)"] == (2093, 1553, 2848)
    assert l.filas["BESS"] == (1356, 958, 2158)
    for k, total in enumerate((3565, 2521, 5346)):
        assert abs(sum(f[k] for f in l.filas.values()) - total) <= 2


def test_falla_si_las_filas_no_suman(monkeypatch):
    real = generadoras.texto(G / "Boletin_septiembre_2026.pdf")
    monkeypatch.setattr(generadoras, "texto", lambda pdf: real.replace("2.093", "2.000"))
    with pytest.raises(ExtraccionError):
        extraer(G / "Boletin_septiembre_2026.pdf")


def test_falla_sin_tabla():
    with pytest.raises(ExtraccionError):
        extraer(RAIZ / "ACERA" / "202610_ACERA.pdf")


def test_agosto_fila_con_cifras_en_la_linea_anterior():
    """En agosto las cifras de 'BESS (+ Eólico)' salen una línea antes que su etiqueta."""
    l = extraer(G / "Boletinpdf_agosto.pdf")
    assert l.filas["BESS (+ Eólico)"] == (71, 0, 36)
    assert l.periodo == Periodo(2026, 8)
    assert (l.operacion, l.pruebas, l.construccion) == ((3510, 16002), (2113, 9176), (5134, 22004))
    assert sum(f[0] for f in l.filas.values()) == 3510
