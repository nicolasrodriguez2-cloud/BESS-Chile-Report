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


def editar_celdas(ruta: Path, vaciar=(), poner=None, hoja_xml="xl/worksheets/sheet1.xml") -> None:
    """Edita el XML de una hoja del .xlsx: deja vacías las celdas de `vaciar` y pone otro valor a las de `poner` (dict ref -> número)."""
    import re
    import zipfile

    poner = poner or {}
    with zipfile.ZipFile(ruta) as z:
        orden = z.namelist()
        partes = {n: z.read(n) for n in orden}
    xml = partes[hoja_xml].decode("utf-8")
    for ref in vaciar:
        xml, n = re.subn(rf'<c r="{ref}"((?: [a-z]+="[^"]*")*)>(?:<f[^>]*>[^<]*</f>|<f[^>]*/>)?<v>[^<]*</v></c>', rf'<c r="{ref}"\1/>', xml)
        assert n == 1, f"no pude vaciar {ref}"
    for ref, valor in poner.items():
        xml, n = re.subn(rf'(<c r="{ref}"(?: [a-z]+="[^"]*")*>)<v>[^<]*</v>', rf"\g<1><v>{valor}</v>", xml)
        assert n == 1, f"no pude cambiar {ref}"
    partes[hoja_xml] = xml.encode("utf-8")
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for n in orden:
            z.writestr(n, partes[n])
