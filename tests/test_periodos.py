import pytest

from pipeline.modelos import ExtraccionError, Periodo
from pipeline.periodos import (
    de_cierre_coordinador,
    de_corte_min,
    de_resumen_generadoras,
    de_titulo_acera,
)


def test_titulo_acera():
    assert de_titulo_acera("Tabla 6: Capacidad instalada ... Octubre-26 [1]") == Periodo(2026, 10)


def test_cierre_coordinador():
    assert de_cierre_coordinador("información al cierre de septiembre de 2026, el cual") == Periodo(2026, 9)


def test_corte_min_energia():
    assert de_corte_min("al 30 de octubre de 2026") == Periodo(2026, 10)


def test_resumen_generadoras():
    assert de_resumen_generadoras("RESUMEN CIFRAS DEL MES DE SEPTIEMBRE 2026") == Periodo(2026, 9)


def test_periodo_ordenable():
    assert Periodo(2026, 9) < Periodo(2026, 10) < Periodo(2027, 1)


@pytest.mark.parametrize("fn", [de_titulo_acera, de_cierre_coordinador, de_corte_min, de_resumen_generadoras])
def test_sin_mes_lanza_extraccion_error(fn):
    with pytest.raises(ExtraccionError):
        fn("texto sin ningún período")


def test_mes_desconocido_lanza_extraccion_error():
    with pytest.raises(ExtraccionError):
        de_titulo_acera("Foo-26")
