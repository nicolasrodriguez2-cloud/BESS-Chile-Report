import glob
import hashlib
import json
import shutil
import zipfile
from datetime import date
from pathlib import Path

import openpyxl
import pytest

from pipeline.descarga import Descarga
from pipeline.descubrimiento import LISTADO_GENERADORAS, url_acera
from pipeline.manifiesto import Manifiesto
from pipeline.modelos import Periodo
from pipeline.semanal import ejecutar
from tests.conftest import RAIZ, editar_celdas

HOY = date(2026, 11, 27)
ACERA_OCT = url_acera(Periodo(2026, 10))
GEN_SEP = "https://generadoras.cl/wp-content/uploads/2026/11/Boletin_septiembre_2026.pdf"
LOCALES = {ACERA_OCT: RAIZ / "ACERA" / "202610_ACERA.pdf", GEN_SEP: RAIZ / "GENERADORAS" / "Boletin_septiembre_2026.pdf"}
CELDAS_ACERA_OCT = ["E13", "J13", "P13", "T13", "AA13", "AE13"]
CELDAS_GEN_SEP = ["C12", "I12", "M12", "S12", "Y12", "AD12"]


@pytest.fixture
def repo(tmp_path):
    """Copia mínima del repo: Excel, fuentes.yml y las lecturas de lámina ya resueltas. Sin carpeta MIN ENERGIA."""
    shutil.copyfile(glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0], tmp_path / "Información_reportes_Mensuales.xlsx")
    shutil.copyfile(RAIZ / "fuentes.yml", tmp_path / "fuentes.yml")
    shutil.copytree(RAIZ / "estado" / "laminas", tmp_path / "estado" / "laminas")
    return tmp_path


def excel(repo: Path) -> Path:
    return repo / "Información_reportes_Mensuales.xlsx"


def descarga_simulada(bloqueadas=()):
    def f(url, fuente, carpeta, nombre=None, **kw):
        if url in bloqueadas:
            return Descarga(None, None, "bloqueado", "HTTP 403")
        origen = LOCALES[url]
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / origen.name
        shutil.copyfile(origen, destino)
        return Descarga(destino, hashlib.sha256(destino.read_bytes()).hexdigest(), "guardado")
    return f


def red(solo_acera=True):
    paginas = {}
    if not solo_acera:
        paginas[LISTADO_GENERADORAS] = (RAIZ / "tests/fixtures/generadoras_listado.html").read_text(encoding="utf-8", errors="replace")
        paginas["https://generadoras.cl/boletin-generadoras-de-chile-septiembre-2026/"] = (RAIZ / "tests/fixtures/generadoras_post_sep2026.html").read_text(encoding="utf-8", errors="replace")
    return dict(abrir=lambda u: paginas.get(u), existe=lambda u: u == ACERA_OCT)


def correr(repo, publicar, descarga=None, solo_acera=True):
    return ejecutar(repo, publicar, hoy=HOY, descargar_fn=descarga or descarga_simulada(), verificar_lo=False, **red(solo_acera))


def valor(repo, ref, hoja="BESS"):
    return openpyxl.load_workbook(excel(repo), data_only=True)[hoja][ref].value


def test_reporte_nuevo_se_escribe_y_la_segunda_corrida_no_cambia_nada(repo):
    editar_celdas(excel(repo), vaciar=CELDAS_ACERA_OCT)
    antes = zipfile.ZipFile(excel(repo)).read("xl/charts/chart2.xml")
    r = correr(repo, publicar=True)
    assert r.fallos == {}
    assert sorted(e.ref for _, _, e in r.escritas) == sorted(CELDAS_ACERA_OCT)
    assert valor(repo, "E13") == 3672 and valor(repo, "AE13") == 21078
    assert zipfile.ZipFile(excel(repo)).read("xl/charts/chart2.xml") == antes      # el gráfico no se tocó
    assert Manifiesto.cargar(repo / "estado" / "manifiesto.json").tiene_periodo("ACERA", Periodo(2026, 10))
    r2 = correr(repo, publicar=True)
    assert r2.escritas == [] and r2.fallos == {} and "sin novedades" in r2.resumen.lower()


def test_solo_avisar_no_modifica_el_repo(repo):
    editar_celdas(excel(repo), vaciar=CELDAS_ACERA_OCT)
    bytes_antes = excel(repo).read_bytes()
    r = correr(repo, publicar=False)
    assert len(r.escritas) == 6 and r.excel_propuesto is not None
    assert excel(repo).read_bytes() == bytes_antes                                # el Excel oficial no cambia
    assert not (repo / "estado" / "manifiesto.json").exists()                     # ni el manifiesto
    assert openpyxl.load_workbook(r.excel_propuesto, data_only=True)["BESS"]["E13"].value == 3672


def test_celdas_ya_cargadas_e_iguales_se_registran_sin_fallo(repo):
    r = correr(repo, publicar=True)
    assert r.escritas == [] and r.fallos == {}
    assert Manifiesto.cargar(repo / "estado" / "manifiesto.json").tiene_periodo("ACERA", Periodo(2026, 10))


def test_celda_con_otro_valor_no_se_pisa_y_se_avisa(repo):
    editar_celdas(excel(repo), poner={"E13": 9999})
    r = correr(repo, publicar=True)
    assert r.escritas == [] and any("9999" in m and "3672" in m for m in r.fallos.values())
    assert valor(repo, "E13") == 9999


def test_discrepancia_aceptada_pasa_de_fallo_a_aviso(repo):
    """estado/aceptadas.json: Nicolás ya vio esa diferencia y decidió dejarla; no se alerta cada semana."""
    editar_celdas(excel(repo), poner={"E13": 9999})
    (repo / "estado" / "aceptadas.json").write_text(
        json.dumps([{"coincide": "2026-10-Boletin", "motivo": "E13 se corrigió a mano"}]), encoding="utf-8")
    r = correr(repo, publicar=True)
    assert r.fallos == {}
    assert any("E13 se corrigió a mano" in a for a in r.avisos)
    assert valor(repo, "E13") == 9999


def test_reporte_de_antes_de_2026_se_omite_sin_fallo(repo, monkeypatch):
    from pipeline import semanal
    real = semanal.EXTRACTORES["Generadoras"].extraer

    def antiguo(pdf):
        l = real(pdf)
        return type(l)(Periodo(2025, 12), l.operacion, l.pruebas, l.construccion, l.filas)
    monkeypatch.setitem(semanal.EXTRACTORES, "Generadoras", type("M", (), {"extraer": staticmethod(antiguo)}))
    r = correr(repo, publicar=False, solo_acera=False)
    assert not any(k.startswith("Generadoras") for k in r.fallos)
    assert any("Generadoras 2025-12" in o for o in r.omitidos)


def test_mismo_periodo_con_otro_contenido_no_pisa(repo):
    m = Manifiesto.cargar(repo / "estado" / "manifiesto.json")
    m.registrar("ACERA", Periodo(2026, 10), "https://otra/url.pdf", "hash-distinto", {})
    m.guardar()
    antes = excel(repo).read_bytes()
    r = correr(repo, publicar=True)
    assert any("republic" in msg.lower() for msg in r.fallos.values())
    assert excel(repo).read_bytes() == antes


def test_una_fuente_caida_no_frena_a_las_demas(repo):
    editar_celdas(excel(repo), vaciar=CELDAS_GEN_SEP)
    r = correr(repo, publicar=True, descarga=descarga_simulada(bloqueadas={ACERA_OCT}), solo_acera=False)
    assert any(k.startswith("ACERA") for k in r.fallos) and any("bloqueado" in v for v in r.fallos.values())
    assert sorted(e.ref for f, _, e in r.escritas if f == "Generadoras") == sorted(CELDAS_GEN_SEP)
    assert valor(repo, "C12") == 3565


def _con_min(repo, *meses):
    carpeta = repo / "MIN ENERGIA"
    carpeta.mkdir(exist_ok=True)
    for m in meses:
        shutil.copyfile(RAIZ / "MIN ENERGIA" / f"reporte_de_proyectos_-_{m}_2026.pdf", carpeta / f"reporte_de_proyectos_-_{m}_2026.pdf")


def test_min_energia_sin_z_vacio_no_pide_lamina(repo):
    _con_min(repo, "octubre")
    (repo / "estado" / "laminas" / "202610.json").unlink()                 # no hay lámina resuelta, pero Z13 ya tiene dato
    from pipeline.lamina import pendientes
    r = correr(repo, publicar=True)
    assert r.fallos == {} and pendientes(estado=repo / "estado") == []


def test_min_energia_con_z_vacio_deja_la_lamina_pendiente(repo):
    _con_min(repo, "octubre")
    (repo / "estado" / "laminas" / "202610.json").unlink()
    editar_celdas(excel(repo), vaciar=["Z13"])
    from pipeline.lamina import pendientes
    r = correr(repo, publicar=True)
    assert r.fallos == {} and pendientes(estado=repo / "estado") == [Periodo(2026, 10)]
    assert (repo / "estado" / "laminas_png" / "202610.png").exists()
    assert valor(repo, "Z13") is None                                        # Z espera a que Claude lea la lámina


def test_main_future_projects_se_sincroniza_una_vez_con_el_reporte_mas_reciente(repo):
    _con_min(repo, "agosto", "septiembre", "octubre")
    r = correr(repo, publicar=True)
    assert r.fallos == {}
    assert r.cambios_proyectos is not None and sorted(r.cambios_proyectos.bajas) == ["BESS - Gabriela Solar", "BESS Elena Fase I"]
    ws = openpyxl.load_workbook(excel(repo))["Market Share Estimate"]
    nombres = [ws[f"A{r_}"].value for r_ in range(93, 100)]
    assert len(r.cambios_proyectos.filas_nuevas) == 7 and None not in nombres and ws["A100"].value is None
