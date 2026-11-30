import glob
import shutil
from pathlib import Path

import openpyxl
import pytest

from pipeline.excel_xml import LibroXml
from pipeline.fuentes.minenergia import Proyecto, proyectos
from pipeline.modelos import Periodo
from pipeline.proyectos import UMBRAL_MWH, FilaProyecto, actualizar_tabla, leer_tabla, sincronizar
from tests.conftest import RAIZ

ORIGINAL = Path(glob.glob(str(RAIZ / "Informaci*reportes_Mensuales.xlsx"))[0])
OCT = proyectos(RAIZ / "MIN ENERGIA" / "reporte_de_proyectos_-_octubre_2026.pdf")
ETQ = "Min. Energia oct-26"

# La lista tal como estaba antes de la corrida de noviembre (9 filas).
ANTES = [
    FilaProyecto("BESS Elena Fase I", "Grenergy", 430, 3010, "En pruebas", "Se mantiene"),
    FilaProyecto("Sandstone BESS IV (Ex-Patache BESS)", "Copenhagen Infrastructure Partners", 300, 1500, "En construccion (oct-27)", "Se mantiene"),
    FilaProyecto("BESS - Parque Fotovoltaico Cristales", "AES Andes", 340, 1360, "En pruebas", "Se mantiene"),
    FilaProyecto("BESS - Parque Hibrido Pampas", "AES Andes", 340, 1360, "En construccion (sept-26)", "Se mantiene"),
    FilaProyecto("BESS Tarapaca", "FRV", 336, 1344, "En construccion (mar-27)", "Se mantiene"),
    FilaProyecto("BESS DUNE", "Generadora Metropolitana", 306, 1334, "En construccion (mar-27)", "Se mantiene"),
    FilaProyecto("BESS - PFV Algarrobal 200 MW", "Grenergy", 200, 1300, "En construccion (ene-27)", "Se mantiene"),
    FilaProyecto("BESS PFV Malgarida II", "Acciona", 200, 1000, "En construccion (abr-27)", "Se mantiene"),
    FilaProyecto("BESS - Gabriela Solar", "Grenergy", 220, 1100, "En operacion desde ago-2026", "BAJA: entro en operacion (Min. Energia ago-26, Tabla 2)"),
]


def test_umbral():
    assert UMBRAL_MWH == 1000


def test_octubre_da_bajas_cambio_de_etapa_y_siete_filas():
    c = sincronizar(ANTES, OCT, ETQ)
    assert sorted(c.bajas) == ["BESS - Gabriela Solar", "BESS Elena Fase I"]   # Gabriela ya estaba marcada en operación
    assert c.altas == []
    assert [(n, a, b) for n, a, b in c.cambios_etapa] == [("BESS - Parque Hibrido Pampas", "construccion", "pruebas")]
    assert c.sin_aparecer == []
    assert len(c.filas_nuevas) == 7
    assert all(f.mwh >= UMBRAL_MWH for f in c.filas_nuevas)
    assert not any(f.etapa.startswith("En operacion") for f in c.filas_nuevas)
    pampas = next(f for f in c.filas_nuevas if "Pampas" in f.nombre)
    assert pampas.etapa == "En pruebas" and pampas.movimiento == f"Cambia de etapa: construccion -> pruebas ({ETQ})"


def test_alta_solo_con_1000_mwh_o_mas_y_no_en_operacion():
    nuevos = [
        Proyecto("BESS Nuevo Norte", "X SpA", "pruebas", 400, 1600, None),
        Proyecto("BESS Chico", "Y SpA", "construccion", 240, 960, "may-27"),            # 960 < 1.000: no entra
        Proyecto("BESS Ya Operando", "Z SpA", "operacion", 300, 1500, None),            # en operación: no entra
    ]
    c = sincronizar(ANTES, [*OCT, *nuevos], ETQ)
    assert c.altas == ["BESS Nuevo Norte"]
    nuevo = next(f for f in c.filas_nuevas if f.nombre == "BESS Nuevo Norte")
    assert nuevo.movimiento == f"ALTA ({ETQ})" and nuevo.etapa == "En pruebas"
    assert not any(f.nombre in ("BESS Chico", "BESS Ya Operando") for f in c.filas_nuevas)


def test_desaparece_sin_pasar_a_operacion_no_se_borra():
    con_fantasma = [*ANTES, FilaProyecto("BESS Fantasma", "W", 500, 2000, "En construccion (dic-27)", "Se mantiene")]
    c = sincronizar(con_fantasma, OCT, ETQ)
    assert c.sin_aparecer == ["BESS Fantasma"]
    assert any(f.nombre == "BESS Fantasma" for f in c.filas_nuevas)


def test_segunda_sincronizacion_no_cambia_nada():
    c1 = sincronizar(ANTES, OCT, ETQ)
    c2 = sincronizar(c1.filas_nuevas, OCT, ETQ)
    assert (c2.altas, c2.bajas, c2.cambios_etapa, c2.sin_aparecer) == ([], [], [], [])
    assert [(f.nombre, f.etapa) for f in c2.filas_nuevas] == [(f.nombre, f.etapa) for f in c1.filas_nuevas]


def test_actualiza_la_tabla_del_excel(tmp_path):
    copia = tmp_path / "c.xlsx"
    shutil.copyfile(ORIGINAL, copia)
    libro = LibroXml.abrir(copia)
    actual = leer_tabla(libro)
    assert {f.nombre for f in actual} >= {"BESS Elena Fase I", "BESS - Gabriela Solar"}
    c = actualizar_tabla(libro, OCT, Periodo(2026, 10))
    salida = tmp_path / "s.xlsx"
    libro.guardar(salida)
    ws = openpyxl.load_workbook(salida)["Market Share Estimate"]
    nombres = [ws[f"A{r}"].value for r in range(93, 100)]
    assert len(c.filas_nuevas) == 7 and None not in nombres and ws["A100"].value is None
    assert "BESS Elena Fase I" not in nombres and "BESS - Gabriela Solar" not in nombres
    assert "octubre 2026" in ws["A91"].value
    assert libro.verificar(ORIGINAL, salida) == []
