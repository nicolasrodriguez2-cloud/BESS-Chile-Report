import glob
from functools import lru_cache
from pathlib import Path

import openpyxl
import pytest

RAIZ = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def _excel():
    ruta = glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0]
    return openpyxl.load_workbook(ruta, data_only=True)


def excel_val(hoja: str, ref: str):
    """Valor guardado de una celda del Excel versionado (None si está vacía)."""
    return _excel()[hoja][ref].value


@pytest.fixture
def raiz() -> Path:
    return RAIZ
