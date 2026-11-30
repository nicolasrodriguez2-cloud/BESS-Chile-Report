import json

import pytest

from pipeline.fuentes.minenergia import LecturaMin
from pipeline.lamina import pendientes, registrar_pendiente, resolver
from pipeline.modelos import ExtraccionError, Periodo

OCT = Periodo(2026, 10)


def _oct():
    # texto del informe de octubre: 3.880 operativos, 2.917 pruebas (tabla: 2.887), 3.607 construcción
    return LecturaMin(OCT, 3880, 2887, 2917, 3607, 3607)


def test_resuelve_octubre_dentro_de_la_tolerancia(tmp_path):
    registrar_pendiente(OCT, tmp_path / "lamina.png", _oct(), estado=tmp_path)
    assert pendientes(estado=tmp_path) == [OCT]
    r = resolver(OCT, 819, 11222, estado=tmp_path)  # 3880 + 2917 + 3607 + 819 = 11.223, ±2 de tolerancia
    assert r["declarado"] == 819 and r["construccion"] == 3607 and r["marca"] is None
    assert json.loads((tmp_path / "laminas" / "202610.json").read_text())["declarado"] == 819
    assert pendientes(estado=tmp_path) == []


def test_no_cuadra_lanza_error_y_deja_el_pendiente(tmp_path):
    registrar_pendiente(OCT, tmp_path / "lamina.png", _oct(), estado=tmp_path)
    with pytest.raises(ExtraccionError):
        resolver(OCT, 819, 11300, estado=tmp_path)
    assert pendientes(estado=tmp_path) == [OCT]
    assert not (tmp_path / "laminas" / "202610.json").exists()


def test_declarado_igual_al_mes_anterior_se_marca(tmp_path):
    (tmp_path / "laminas").mkdir()
    (tmp_path / "laminas" / "202609.json").write_text(json.dumps({"declarado": 819}))
    registrar_pendiente(OCT, tmp_path / "lamina.png", _oct(), estado=tmp_path)
    r = resolver(OCT, 819, 11222, estado=tmp_path)
    assert r["marca"] == "posible dato desactualizado"


def test_sin_pendiente_lanza_error(tmp_path):
    with pytest.raises(ExtraccionError):
        resolver(OCT, 819, 11222, estado=tmp_path)
