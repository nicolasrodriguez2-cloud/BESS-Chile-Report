"""Detecta reportes nuevos por fuente.

ACERA por patrón de URL; Generadoras y Coordinador por sus listados (HTML estático, comprobado desde GitHub Actions);
Min. Energía solo en la carpeta MIN ENERGIA/ (nunca se consulta su sitio: siempre responde 403).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from .manifiesto import Manifiesto
from .modelos import Periodo

URL_ACERA = "https://cdn.acera.cl/wp-content/uploads/{año}/{mes:02d}/{ad}-{md:02d}-Boletin-Estadisticas-ACERA.pdf"
LISTADO_GENERADORAS = "https://generadoras.cl/category/boletines-mensuales/"
LISTADO_COORDINADOR = "https://www.coordinador.cl/reportes/documentos/informe-mensual-coordinador-electrico-nacional/{año}-informe-mensual-coordinador-electrico-nacional"


@dataclass(frozen=True)
class Hallazgo:
    fuente: str                 # nombre en fuentes.yml
    url: str | None             # PDF remoto
    ruta: Path | None           # PDF ya en una carpeta del repo (Min. Energía)
    periodo: Periodo | None     # si se conoce de antemano (ACERA); si no, sale del contenido
    origen: str | None = None   # página desde la que se llegó al PDF


def url_acera(p: Periodo, extra: int = 0) -> str:
    """El mes de publicación es el mes del dato + 1 (+ `extra`); cruza el año si hace falta."""
    n = p.año * 12 + (p.mes - 1) + 1 + extra
    return URL_ACERA.format(año=n // 12, mes=n % 12 + 1, ad=p.año, md=p.mes)


def candidatos_acera(hoy: date) -> list[Periodo]:
    """Los tres últimos meses cerrados, del más reciente al más antiguo."""
    n = hoy.year * 12 + (hoy.month - 1)
    return [Periodo((n - k) // 12, (n - k) % 12 + 1) for k in (1, 2, 3)]


def enlaces_acera(html: str) -> list[str]:
    return sorted(set(re.findall(r"https://cdn\.acera\.cl/[^\"'\s<>)]*Boletin-Estadisticas-ACERA\.pdf", html)))


def enlaces_generadoras(html: str, año: int) -> list[str]:
    """Páginas de boletines del año. El slug puede no calzar con el mes (p. ej. 'mayo-2026-2' es junio)."""
    return sorted({u for u in re.findall(r"https://generadoras\.cl/boletin-[a-z0-9\-]+/", html) if str(año) in u})


def pdf_de_post(html: str) -> str | None:
    m = re.search(r"https://generadoras\.cl/wp-content/uploads/[^\"'\s<>)]+\.pdf", html)
    return m.group(0) if m else None


def enlaces_coordinador(html: str) -> list[str]:
    return sorted(set(re.findall(r"https://www\.coordinador\.cl/wp-content/uploads/[^\"'\s<>)]*CEN_Informe_Mensual_SEN_[^\"'\s<>)]*\.pdf", html)))


def nuevos_en_carpeta(raiz: Path, manifiesto: Manifiesto) -> list[Hallazgo]:
    """PDFs de MIN ENERGIA/ que el manifiesto no conoce. Los archivos sin extensión (origen desconocido) se ignoran."""
    salida = []
    for pdf in sorted((raiz / "MIN ENERGIA").glob("*.pdf")):
        if not manifiesto.conocido_sha(hashlib.sha256(pdf.read_bytes()).hexdigest()):
            salida.append(Hallazgo("Ministerio_Energia", None, pdf, None))
    return salida


def descubrir(manifiesto: Manifiesto, raiz: Path, hoy: date,
              abrir: Callable[[str], str | None], existe: Callable[[str], bool]) -> list[Hallazgo]:
    """`abrir(url)` devuelve el HTML (o None si falla); `existe(url)` dice si el PDF responde. Ambos los inyecta el llamador."""
    h: list[Hallazgo] = []
    for k, p in enumerate(candidatos_acera(hoy)):
        if k > 0 and manifiesto.tiene_periodo("ACERA", p):
            continue  # el mes más reciente se revisa siempre: su URL no cambia si ACERA republica el boletín
        for extra in (0, 1):  # si el mes de publicación da 404, se prueba el siguiente
            if existe(url_acera(p, extra)):
                h.append(Hallazgo("ACERA", url_acera(p, extra), None, p))
                break
    listado = abrir(LISTADO_GENERADORAS)
    for post in enlaces_generadoras(listado or "", hoy.year):
        if manifiesto.conocida_url(post):
            continue
        pdf = pdf_de_post(abrir(post) or "")
        if pdf and not manifiesto.conocida_url(pdf):
            h.append(Hallazgo("Generadoras", pdf, None, None, origen=post))
    for url in enlaces_coordinador(abrir(LISTADO_COORDINADOR.format(año=hoy.year)) or ""):
        if not manifiesto.conocida_url(url):
            h.append(Hallazgo("Coordinador", url, None, None))
    h.extend(nuevos_en_carpeta(raiz, manifiesto))
    return h
