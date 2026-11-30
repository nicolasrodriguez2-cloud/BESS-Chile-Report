"""Ministerio de Energía — Reporte de proyectos (PDF que sube Nicolás a MIN ENERGIA/).

- Resumen: MW operativos (texto), MW en pruebas y en construcción (tabla y texto; la tabla manda).
- Lámina "Sistemas de Almacenamiento en ejecución" (imagen): se renderiza para que la lea Claude.
- Proyectos: filas de las tablas de sistemas de almacenamiento por etapa.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..modelos import ExtraccionError, FormatoAnterior, Periodo
from ..pdf import entero, texto
from ..periodos import de_corte_min

ULTIMO_MES_FORMATO_ANTERIOR = Periodo(2026, 3)  # enero-marzo no traen el resumen 'con X MW ya operativos'
_TITULO_LAMINA = "Estado de avance sistemas de almacenamiento"
_TABLA = re.compile(r"Tabla (\d+)\.\s+Sistemas de almacenamiento en (operaci[oó]n|pruebas|construcci[oó]n)")
_DATOS = re.compile(
    r"\b(?:SEN|SEA|SEM)\s+(BESS[^\d]*?)\s+(\d[\d\.]*)\*?(?:\s+(\d[\d\.]*)\*?)?(?:\s+(\d[\d\.]*)\*?)?(?:\s+([a-zñ]+-\d{2}))?\s*$"
)
_TOTAL = re.compile(r"Total \w+ 20\d\d\s+(.*)$")


@dataclass(frozen=True)
class LecturaMin:
    periodo: Periodo
    operativos_mw: int
    pruebas_mw: int  # total de la tabla de pruebas (vale sobre el texto)
    pruebas_mw_texto: int | None
    construccion_mw: int  # total de la tabla de construcción
    construccion_mw_texto: int | None


@dataclass(frozen=True)
class Proyecto:
    nombre: str
    titular: str
    etapa: str  # "operacion" | "pruebas" | "construccion"
    mw: int
    mwh: int
    fecha_estimada: str | None


def _etapa(s: str) -> str:
    s = s.lower()
    return "operacion" if s.startswith("operaci") else "construccion" if s.startswith("construcci") else "pruebas"


def _tablas(t: str) -> dict[tuple[int, str], dict]:
    """Tablas de sistemas de almacenamiento: {(n.º de tabla, etapa rotulada): {'lineas': [...], 'total': [...]}}.
    Las dos mitades '(1/2)' y '(2/2)' de una tabla se juntan."""
    tablas: dict[tuple[int, str], dict] = {}
    cur = None
    for linea in t.replace("\f", "\n").splitlines():
        s = linea.strip()
        if s.startswith("Tabla "):
            m = _TABLA.match(s)
            cur = (int(m.group(1)), _etapa(m.group(2))) if m else None
            if cur:
                tablas.setdefault(cur, {"lineas": [], "total": None})
            continue
        if cur is None:
            continue
        mt = _TOTAL.search(s)
        if mt:
            tablas[cur]["total"] = [entero(x.rstrip("*")) for x in re.findall(r"\d[\d\.]*\*?", mt.group(1))]
            continue
        tablas[cur]["lineas"].append(linea)
    return tablas


def _etapas_reales(tablas: dict) -> dict[tuple[int, str], str]:
    """El informe de agosto rotula 'en pruebas' a su Tabla 2, que lista los sistemas que entraron en operación.
    Si hay varias tablas rotuladas 'pruebas', solo la última (la de mayor número) es de pruebas; las anteriores son de operación."""
    pruebas = sorted(n for (n, e) in tablas if e == "pruebas")
    real = {}
    for (n, e) in tablas:
        real[(n, e)] = "operacion" if e == "pruebas" and n != pruebas[-1] else e
    return real


def _numero_texto(patron: str, t: str) -> list[int] | None:
    m = re.search(patron, re.sub(r"\s+", " ", t))
    return [entero(g) for g in m.groups()] if m else None


def extraer(pdf: Path) -> LecturaMin:
    t = texto(pdf)
    try:
        periodo = de_corte_min(t)
    except ExtraccionError as e:
        raise ExtraccionError(f"{pdf.name}: {e}") from None
    operativos = _numero_texto(r"con ([\d\.]+) MW ya operativos", t)
    texto_pc = _numero_texto(r"existen ([\d\.]+) MW en proceso de pruebas y ([\d\.]+) MW en construcci", t)
    if not operativos and periodo <= ULTIMO_MES_FORMATO_ANTERIOR:
        raise FormatoAnterior(f"{pdf.name}: informe de {periodo.año}-{periodo.mes:02d} con el formato anterior (sin el resumen 'con X MW ya operativos'); ese mes ya está cargado")
    if not operativos:
        raise ExtraccionError(f"{pdf.name}: no está el resumen 'con X MW ya operativos'")

    tablas = _tablas(t)
    reales = _etapas_reales(tablas)
    totales = {reales[k]: v["total"] for k, v in tablas.items() if v["total"]}
    pruebas = totales.get("pruebas")
    construccion = totales.get("construccion")
    if not pruebas or not construccion or len(construccion) < 2:
        raise ExtraccionError(f"{pdf.name}: faltan los totales de las tablas de pruebas o construcción")
    return LecturaMin(
        periodo=periodo,
        operativos_mw=operativos[0],
        pruebas_mw=pruebas[0],
        pruebas_mw_texto=texto_pc[0] if texto_pc else None,
        construccion_mw=construccion[1],  # (inversión USD, MW, MWh)
        construccion_mw_texto=texto_pc[1] if texto_pc else None,
    )


def renderizar_lamina(pdf: Path, destino: Path) -> int:
    """Escribe en `destino` (PNG) la página de la lámina 'Estado de avance sistemas de almacenamiento'. Devuelve su n.º de página."""
    t = texto(pdf)
    for i, pagina in enumerate(t.split("\f"), start=1):
        if _TITULO_LAMINA in pagina:
            r = subprocess.run(
                ["pdftoppm", "-f", str(i), "-l", str(i), "-r", "110", "-png", "-singlefile", str(pdf), str(destino.with_suffix(""))],
                capture_output=True, text=True,
            )
            if r.returncode != 0 or not destino.exists():
                raise ExtraccionError(f"{pdf.name}: pdftoppm no generó la lámina: {r.stderr.strip()[:100]}")
            return i
    raise ExtraccionError(f"{pdf.name}: no está la lámina '{_TITULO_LAMINA}'")


def proyectos(pdf: Path) -> list[Proyecto]:
    t = texto(pdf)
    tablas = _tablas(t)
    reales = _etapas_reales(tablas)
    salida: list[Proyecto] = []
    for clave, datos in tablas.items():
        etapa = reales[clave]
        anterior: list[str] = []
        for linea in datos["lineas"]:
            m = _DATOS.search(linea)
            campos = re.split(r"\s{2,}", linea.strip())
            if not m:
                if linea.strip():
                    anterior = campos
                continue
            n = [x for x in m.group(2, 3, 4) if x is not None]
            valores = [entero(x) for x in n]
            if etapa == "construccion" and len(valores) >= 3:
                mw, mwh = valores[1], valores[2]
            elif len(valores) >= 2:
                mw, mwh = valores[0], valores[1]
            else:
                continue
            tiene_indice = campos[0].isdigit()
            nombre = campos[1] if tiene_indice and len(campos) > 1 else campos[0]
            titular = campos[2] if tiene_indice and len(campos) > 2 else (campos[1] if len(campos) > 1 else "")
            if not tiene_indice and len(anterior) > 1 and anterior[0].isdigit():
                titular = f"{anterior[1]} {titular}".strip()  # titular partido en dos líneas
            salida.append(Proyecto(nombre.strip(), titular.strip(), etapa, mw, mwh, m.group(5) if etapa == "construccion" else None))
            anterior = []
    return salida
