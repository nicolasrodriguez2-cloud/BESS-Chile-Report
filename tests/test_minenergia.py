import pytest

from pipeline.fuentes import minenergia
from pipeline.fuentes.minenergia import extraer, proyectos, renderizar_lamina
from pipeline.modelos import ExtraccionError, Periodo
from tests.conftest import RAIZ, excel_val

M = RAIZ / "MIN ENERGIA"


def pdf(mes: str):
    return M / f"reporte_de_proyectos_-_{mes}_2026.pdf"


@pytest.mark.parametrize("mes,periodo,operativos,pruebas,pruebas_texto,construccion", [
    ("agosto", Periodo(2026, 8), 3123, 2686, 2688, 4368),      # texto 2.688 vs tabla 2.686: vale la tabla
    ("septiembre", Periodo(2026, 9), 3123, 3459, 3459, 3702),
    ("octubre", Periodo(2026, 10), 3880, 2887, 2917, 3607),    # texto 2.917 vs tabla 2.887: vale la tabla
])
def test_resumen_y_tablas(mes, periodo, operativos, pruebas, pruebas_texto, construccion):
    l = extraer(pdf(mes))
    assert l.periodo == periodo
    assert l.operativos_mw == operativos
    assert l.pruebas_mw == pruebas
    assert l.pruebas_mw_texto == pruebas_texto
    assert l.construccion_mw == construccion
    assert l.construccion_mw_texto == construccion


@pytest.mark.parametrize("mes,fila", [("agosto", 11), ("septiembre", 12), ("octubre", 13)])
def test_coincide_con_el_excel(mes, fila):
    l = extraer(pdf(mes))
    assert excel_val("BESS", f"D{fila}") == l.operativos_mw
    assert excel_val("BESS", f"N{fila}") == l.pruebas_mw


@pytest.mark.parametrize("mes", ["agosto", "septiembre", "octubre"])
def test_lamina_en_la_pagina_6(mes, tmp_path):
    destino = tmp_path / "lamina.png"
    assert renderizar_lamina(pdf(mes), destino) == 6
    assert destino.exists() and destino.stat().st_size > 10_000


def _por_nombre(lista, fragmento):
    return [p for p in lista if fragmento.lower() in p.nombre.lower()]


def test_proyectos_octubre():
    ps = proyectos(pdf("octubre"))
    elena = _por_nombre(ps, "Elena Fase I")[0]
    assert (elena.etapa, elena.mw, elena.mwh) == ("operacion", 430, 3010)
    assert elena.titular == "Grenergy"
    sand = _por_nombre(ps, "Sandstone")[0]
    assert (sand.etapa, sand.mw, sand.mwh, sand.fecha_estimada) == ("construccion", 300, 1500, "oct-27")
    assert all(p.etapa in {"operacion", "pruebas", "construccion"} for p in ps)


def test_proyectos_septiembre_elena_en_pruebas_y_pampas_en_pruebas():
    ps = proyectos(pdf("septiembre"))
    assert _por_nombre(ps, "Elena Fase I")[0].etapa == "pruebas"
    pampas = _por_nombre(ps, "Pampas")[0]
    assert (pampas.etapa, pampas.mw, pampas.mwh) == ("pruebas", 340, 1360)


def test_proyectos_agosto_tabla_2_mal_rotulada_es_operacion():
    # el informe de agosto titula "en pruebas" a su Tabla 2, que en realidad lista los 5 sistemas que entraron en operación
    ps = proyectos(pdf("agosto"))
    assert _por_nombre(ps, "Gabriela")[0].etapa == "operacion"
    assert _por_nombre(ps, "Elena Fase I")[0].etapa == "pruebas"


def test_falla_sin_resumen(monkeypatch):
    monkeypatch.setattr(minenergia, "texto", lambda p, *a, **k: "texto sin nada útil")
    with pytest.raises(ExtraccionError):
        extraer(pdf("octubre"))


@pytest.mark.parametrize("mes", ["enero", "febrero", "marzo"])
def test_informes_de_enero_a_marzo_son_formato_anterior(mes):
    from pipeline.modelos import FormatoAnterior
    with pytest.raises(FormatoAnterior):
        extraer(RAIZ / "MIN ENERGIA" / f"reporte_de_proyectos_-_{mes}_2026.pdf")
