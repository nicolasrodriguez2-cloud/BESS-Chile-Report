from datetime import date
from pathlib import Path

import pytest

from pipeline.descubrimiento import (
    candidatos_acera, descubrir, enlaces_acera, enlaces_coordinador, enlaces_generadoras, nuevos_en_carpeta, pdf_de_post, url_acera,
)
from pipeline.manifiesto import Manifiesto
from pipeline.modelos import Periodo
from tests.conftest import RAIZ

FX = RAIZ / "tests" / "fixtures"


def _html(nombre):
    return (FX / nombre).read_text(encoding="utf-8", errors="replace")


@pytest.mark.parametrize("p,esperado", [
    (Periodo(2026, 9), "https://cdn.acera.cl/wp-content/uploads/2026/10/2026-09-Boletin-Estadisticas-ACERA.pdf"),
    (Periodo(2026, 10), "https://cdn.acera.cl/wp-content/uploads/2026/11/2026-10-Boletin-Estadisticas-ACERA.pdf"),
    (Periodo(2026, 3), "https://cdn.acera.cl/wp-content/uploads/2026/04/2026-03-Boletin-Estadisticas-ACERA.pdf"),
    (Periodo(2026, 12), "https://cdn.acera.cl/wp-content/uploads/2027/01/2026-12-Boletin-Estadisticas-ACERA.pdf"),  # cruza el año
])
def test_url_acera(p, esperado):
    assert url_acera(p) == esperado


def test_url_acera_con_mes_de_publicacion_mas_uno():
    assert url_acera(Periodo(2026, 9), extra=1).endswith("/2026/11/2026-09-Boletin-Estadisticas-ACERA.pdf")
    assert url_acera(Periodo(2026, 12), extra=1).endswith("/2027/02/2026-12-Boletin-Estadisticas-ACERA.pdf")


def test_candidatos_acera_son_los_tres_ultimos_meses_cerrados():
    assert candidatos_acera(date(2026, 11, 27)) == [Periodo(2026, 10), Periodo(2026, 9), Periodo(2026, 8)]
    assert candidatos_acera(date(2027, 1, 5)) == [Periodo(2026, 12), Periodo(2026, 11), Periodo(2026, 10)]


def test_listado_de_acera_trae_el_pdf_de_octubre():
    assert "https://cdn.acera.cl/wp-content/uploads/2026/11/2026-10-Boletin-Estadisticas-ACERA.pdf" in enlaces_acera(_html("acera_listado.html"))


def test_generadoras_listado_y_post():
    posts = enlaces_generadoras(_html("generadoras_listado.html"), 2026)
    assert "https://generadoras.cl/boletin-generadoras-de-chile-septiembre-2026/" in posts
    assert "https://generadoras.cl/boletin-generadoras-de-chile-mayo-2026-2/" in posts   # el slug "mayo-2026-2" es junio
    assert all("2026" in p for p in posts) and not any("2025" in p or "2024" in p for p in posts)
    assert pdf_de_post(_html("generadoras_post_sep2026.html")) == "https://generadoras.cl/wp-content/uploads/2026/11/Boletin_septiembre_2026.pdf"


def test_coordinador_devuelve_todos_los_enlaces_incluidos_los_de_igual_nombre():
    urls = enlaces_coordinador(_html("coordinador_2026.html"))
    assert len(urls) == 10
    assert "https://www.coordinador.cl/wp-content/uploads/2026/09/CEN_Informe_Mensual_SEN_Sep26.pdf" in urls
    assert "https://www.coordinador.cl/wp-content/uploads/2026/10/CEN_Informe_Mensual_SEN_Sep26.pdf" in urls   # mismo nombre, otra carpeta
    assert any(u.endswith("Feb26-v2.pdf") for u in urls)


def test_min_energia_solo_pdfs_nuevos_de_la_carpeta(tmp_path):
    carpeta = tmp_path / "MIN ENERGIA"
    carpeta.mkdir()
    (carpeta / "reporte_de_proyectos_-_octubre_2026.pdf").write_bytes(b"%PDF-1.7 a")
    (carpeta / "Min").write_bytes(b"")                       # archivo sin extensión de origen desconocido: se ignora
    m = Manifiesto.cargar(tmp_path / "m.json")
    h = nuevos_en_carpeta(tmp_path, m)
    assert [x.ruta.name for x in h] == ["reporte_de_proyectos_-_octubre_2026.pdf"] and h[0].fuente == "Ministerio_Energia"
    import hashlib
    m.registrar("Ministerio_Energia", Periodo(2026, 10), None, hashlib.sha256(b"%PDF-1.7 a").hexdigest(), {})
    assert nuevos_en_carpeta(tmp_path, m) == []


def test_descubrir_con_red_simulada(tmp_path):
    m = Manifiesto.cargar(tmp_path / "m.json")
    m.registrar("ACERA", Periodo(2026, 9), "u", "h", {})      # septiembre ya procesado
    paginas = {
        "https://generadoras.cl/category/boletines-mensuales/": _html("generadoras_listado.html"),
        "https://generadoras.cl/boletin-generadoras-de-chile-septiembre-2026/": _html("generadoras_post_sep2026.html"),
        "https://www.coordinador.cl/reportes/documentos/informe-mensual-coordinador-electrico-nacional/2026-informe-mensual-coordinador-electrico-nacional": _html("coordinador_2026.html"),
    }
    existentes = {url_acera(Periodo(2026, 10))}
    h = descubrir(m, tmp_path, date(2026, 11, 27), abrir=lambda u: paginas.get(u), existe=lambda u: u in existentes)
    por_fuente = {}
    for x in h:
        por_fuente.setdefault(x.fuente, []).append(x)
    assert [x.periodo for x in por_fuente["ACERA"]] == [Periodo(2026, 10)]         # sep ya estaba; ago no existe
    assert any(x.url.endswith("Boletin_septiembre_2026.pdf") for x in por_fuente["Generadoras"])
    assert len(por_fuente["Coordinador"]) == 10
