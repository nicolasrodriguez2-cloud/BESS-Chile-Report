import hashlib

from pipeline.manifiesto import Manifiesto
from pipeline.modelos import Periodo

OCT = Periodo(2026, 10)


def test_es_nuevo_y_registrar(tmp_path):
    m = Manifiesto.cargar(tmp_path / "m.json")
    assert m.es_nuevo("ACERA", OCT, "aaa")
    m.registrar("ACERA", OCT, "https://x/y.pdf", "aaa", {"E13": 3672})
    assert not m.es_nuevo("ACERA", OCT, "aaa")          # mismo hash
    assert m.es_nuevo("ACERA", OCT, "bbb")               # mismo período, otro contenido
    assert m.tiene_periodo("ACERA", OCT) and not m.tiene_periodo("ACERA", Periodo(2026, 9))
    assert m.conocida_url("https://x/y.pdf") and not m.conocida_url("https://x/z.pdf")


def test_se_guarda_y_se_recarga(tmp_path):
    ruta = tmp_path / "estado" / "m.json"
    m = Manifiesto.cargar(ruta)
    m.registrar("Generadoras", Periodo(2026, 9), "https://g/p.pdf", "abc", {}, origen="https://g/post/")
    m.guardar()
    otro = Manifiesto.cargar(ruta)
    assert otro.conocida_url("https://g/post/") and otro.conocida_url("https://g/p.pdf")  # también el origen
    assert not otro.es_nuevo("Generadoras", Periodo(2026, 9), "abc")
