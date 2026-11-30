import re
from pathlib import Path

import pytest

from pipeline.fuentes.acera import extraer
from pipeline.modelos import ExtraccionError, Periodo
from tests.conftest import RAIZ, excel_val

PDFS = sorted((RAIZ / "ACERA").glob("*.pdf"))


def _mes(pdf: Path) -> int:
    m = re.match(r"2026-?(\d{2})[-_]", pdf.name)
    return int(m.group(1))


@pytest.mark.parametrize("pdf", PDFS, ids=lambda p: p.name)
def test_coincide_con_el_excel(pdf):
    fila = 3 + _mes(pdf)
    l = extraer(pdf)
    assert l.periodo == Periodo(2026, _mes(pdf))
    esperado = [excel_val("BESS", f"{c}{fila}") for c in ("E", "J", "P", "T", "AA", "AE")]
    # columnas del Excel: E,J = operación (MW, MWh); P,T = pruebas; AA,AE = construcción
    assert [l.operacion[0], l.operacion[1], l.pruebas[0], l.pruebas[1], l.construccion[0], l.construccion[1]] == esperado


def test_marzo():
    l = extraer(RAIZ / "ACERA" / "202603_ACERA.pdf")
    assert (l.operacion, l.pruebas, l.construccion) == ((1691, 6964), (1832, 7102), (6385, 29018))


def test_septiembre():
    l = extraer(RAIZ / "ACERA" / "202609_ACERA.pdf")
    assert (l.operacion, l.pruebas, l.construccion) == ((3125, 13555), (3017, 13735), (5130, 22123))


def test_octubre():
    l = extraer(RAIZ / "ACERA" / "202610_ACERA.pdf")
    assert l.periodo == Periodo(2026, 10)
    assert (l.operacion, l.pruebas, l.construccion) == ((3672, 17202), (2880, 11659), (4837, 21078))


def test_falla_sin_tabla_6():
    # un PDF de otra fuente no trae la Tabla 6 de ACERA: debe fallar, nunca devolver ceros
    with pytest.raises(ExtraccionError):
        extraer(RAIZ / "COORDINADOR" / "202609_Coordinador_InformeMensual.pdf")
