"""Orquestador semanal: detectar -> descargar -> extraer -> validar -> escribir en una copia del Excel -> verificar.

Cada reporte se procesa aislado: si uno falla, los demás siguen. Nunca se sobrescribe una celda con dato:
si el Excel ya tiene el mismo valor, el reporte se da por reflejado; si tiene otro, se avisa y no se escribe nada de ese reporte.
Con `publicar=False` (modo "solo avisar") no cambia nada del repo: el Excel propuesto queda en estado/excel_propuesto.xlsx.
"""
from __future__ import annotations

import glob
import hashlib
import json
import shutil
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import openpyxl

from . import lamina as lam
from .descarga import UA, Descarga, _robots_ok
from .descarga import descargar as descargar_real
from .descubrimiento import Hallazgo, descubrir
from .excel_xml import LibroXml, comparar_con_libreoffice
from .fuentes import acera, coordinador, generadoras, minenergia
from .manifiesto import Manifiesto
from .mapeo import (LETRAS_MES, aplicar, aplicar_energy_matrix, escrituras_acera, escrituras_coordinador,
                    escrituras_generadoras, escrituras_min, fila_bess)
from .modelos import Escritura, ExtraccionError, FormatoAnterior, Periodo
from .proyectos import Cambios, actualizar_tabla
from .validaciones import Veredicto, calibrar_rangos, horas, suma_categorias, variacion

EXTRACTORES = {"ACERA": acera, "Generadoras": generadoras, "Coordinador": coordinador, "Ministerio_Energia": minenergia}


@dataclass
class Resultado:
    escritas: list[tuple[str, Periodo, Escritura]] = field(default_factory=list)
    fallos: dict[str, str] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    reflejados: list[str] = field(default_factory=list)
    omitidos: list[str] = field(default_factory=list)  # informes de meses sin fila/columna en el Excel o de formato anterior
    excel_propuesto: Path | None = None
    cambios_proyectos: Cambios | None = None
    resumen: str = ""


def _abrir_http(url: str) -> str | None:
    if not _robots_ok(url, None):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def _existe_http(url: str) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            return r.read(4) == b"%PDF"
    except Exception:  # noqa: BLE001
        return False


def _excel_oficial(raiz: Path) -> Path:
    return Path(glob.glob(str(raiz / "Informaci*reportes_Mensuales.xlsx"))[0])


def _nuevo_valor(e: Escritura) -> float:
    return e.cache if e.formula is not None else e.valor


def _igual(actual, e: Escritura) -> bool:
    tolerancia = 0.1 if e.formula is not None else 0.0
    return isinstance(actual, (int, float)) and abs(actual - _nuevo_valor(e)) <= tolerancia


def _exigir(veredicto: Veredicto, mensaje: str, res: Resultado) -> None:
    if veredicto == Veredicto.BLOQUEO:
        raise ExtraccionError(mensaje)
    if veredicto == Veredicto.ANOMALIA:
        res.avisos.append(f"anomalía: {mensaje}")


def _validar_variacion(esc: list[Escritura], valores, rangos: dict[str, float]) -> None:
    """El cambio contra el último mes con dato debe caer dentro del rango calibrado con el histórico."""
    ws = valores["BESS"]
    for e in esc:
        col = "".join(c for c in e.ref if c.isalpha())
        fila = int("".join(c for c in e.ref if c.isdigit()))
        if col not in rangos:
            continue
        previo = next((ws[f"{col}{r}"].value for r in range(fila - 1, 3, -1) if isinstance(ws[f"{col}{r}"].value, (int, float))), None)
        if variacion(previo, _nuevo_valor(e), rangos[col]) == Veredicto.BLOQUEO:
            raise ExtraccionError(f"BESS!{e.ref}: pasa de {previo} a {_nuevo_valor(e)}, fuera del rango habitual (±{rangos[col]:.0%})")


def _estado_columna(valores, c: str, l: coordinador.LecturaCoordinador) -> str:
    """'libre', 'reflejada' (mismos valores) o 'conflicto' para la columna del mes en Energy Matrix."""
    ws = valores["Energy Matrix"]
    actuales = [ws[f"{c}{3 + k}"].value for k in range(10)]
    if all(a is None for a in actuales):
        return "libre"
    esperados = [l.categorias[n] for n in coordinador.CATEGORIAS]
    return "reflejada" if all(isinstance(a, (int, float)) and abs(a - b) <= 1e-6 for a, b in zip(actuales, esperados)) else "conflicto"


def ejecutar(raiz: Path, publicar: bool, *, hoy: date | None = None, abrir=None, existe=None, descargar_fn=None,
             verificar_lo: bool = True) -> Resultado:
    raiz = Path(raiz)
    hoy = hoy or date.today()
    abrir, existe, descargar_fn = abrir or _abrir_http, existe or _existe_http, descargar_fn or descargar_real
    manifiesto = Manifiesto.cargar(raiz / "estado" / "manifiesto.json")
    oficial = _excel_oficial(raiz)
    res = Resultado()
    valores = openpyxl.load_workbook(oficial, data_only=True)
    rangos = calibrar_rangos(oficial)
    hallazgos = descubrir(manifiesto, raiz, hoy, abrir, existe)

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        trabajo = tmp / "trabajo.xlsx"
        shutil.copyfile(oficial, trabajo)
        libro = LibroXml.abrir(trabajo)
        cola_min: list[tuple[Periodo, Path]] = []
        aceptadas = _leer_aceptadas(raiz)
        for i, h in enumerate(hallazgos):
            clave = f"{h.fuente} {h.url or h.ruta.name}"
            try:
                _procesar(h, i, tmp, raiz, libro, valores, rangos, manifiesto, res, descargar_fn, cola_min)
            except FormatoAnterior as e:
                res.omitidos.append(str(e))
            except Exception as e:  # noqa: BLE001 - un reporte que falla no frena a los demás
                mensaje = str(e) if isinstance(e, ExtraccionError) or type(e).__name__ in ("FueraDeRango", "CeldaOcupada", "_Fallo") else f"error inesperado: {e!r}"
                motivo = _aceptada(aceptadas, clave)
                if motivo:
                    res.avisos.append(f"{clave}: diferencia aceptada ({motivo}); detalle: {mensaje}")
                    continue
                res.fallos[clave] = mensaje
        if cola_min:  # la lista de proyectos se sincroniza una sola vez, con el reporte más reciente de esta corrida
            p_max, pdf_max = max(cola_min, key=lambda x: x[0])
            if not any(r["fuente"] == "Ministerio_Energia" and r["periodo"] > f"{p_max.año}-{p_max.mes:02d}" for r in manifiesto.reportes):
                try:
                    res.cambios_proyectos = actualizar_tabla(libro, minenergia.proyectos(pdf_max), p_max)
                except Exception as e:  # noqa: BLE001
                    res.fallos["Main Future Projects"] = str(e)
        _completar_z(raiz, libro, valores, manifiesto, res)

        if res.escritas or (res.cambios_proyectos and (res.cambios_proyectos.altas or res.cambios_proyectos.bajas or res.cambios_proyectos.cambios_etapa)):
            libro.guardar(trabajo)
            problemas = libro.verificar(oficial, trabajo) + (comparar_con_libreoffice(trabajo) if verificar_lo else [])
            if problemas:
                res.fallos["Excel"] = "; ".join(problemas[:5])
            else:
                propuesto = raiz / "estado" / "excel_propuesto.xlsx"
                propuesto.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(trabajo, propuesto)
                res.excel_propuesto = propuesto
                if publicar:
                    shutil.copyfile(trabajo, oficial)
        if publicar and "Excel" not in res.fallos:
            manifiesto.guardar()
    res.resumen = _resumen(res, publicar, hoy, raiz)
    return res


def _leer_aceptadas(raiz: Path) -> list[dict]:
    """estado/aceptadas.json: [{"coincide": "<texto de la clave del reporte>", "motivo": "..."}]. Diferencias que Nicolás ya revisó."""
    ruta = raiz / "estado" / "aceptadas.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []


def _aceptada(aceptadas: list[dict], clave: str) -> str | None:
    return next((a["motivo"] for a in aceptadas if a["coincide"] in clave), None)


class _Fallo(Exception):
    pass


def _procesar(h: Hallazgo, i: int, tmp: Path, raiz: Path, libro: LibroXml, valores, rangos, manifiesto: Manifiesto, res: Resultado, descargar_fn, cola_min: list) -> None:
    if h.ruta is not None:
        pdf = h.ruta
    else:
        d: Descarga = descargar_fn(h.url, h.fuente, tmp / "pdf" / str(i))
        if d.estado != "guardado":
            raise _Fallo(f"{d.estado}: {d.detalle}")
        pdf = d.ruta
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    l = EXTRACTORES[h.fuente].extraer(pdf)
    p: Periodo = l.periodo
    if h.periodo is not None and h.periodo != p:
        raise ExtraccionError(f"el contenido dice {p.año}-{p.mes:02d} y se esperaba {h.periodo.año}-{h.periodo.mes:02d}")
    if p.año < 2026:  # la hoja BESS y Energy Matrix empiezan en enero de 2026
        res.omitidos.append(f"{h.fuente} {p.año}-{p.mes:02d}: anterior a 2026, el Excel no tiene fila para ese mes")
        return
    if not manifiesto.es_nuevo(h.fuente, p, sha):
        return
    if manifiesto.tiene_periodo(h.fuente, p):
        manifiesto.registrar(h.fuente, p, h.url, sha, {"nota": "republicado con otro contenido; no se aplicó"}, origen=h.origen)
        raise ExtraccionError(f"el reporte de {p.año}-{p.mes:02d} se republicó con contenido distinto al ya procesado; no se pisan celdas")

    extra: dict = {}
    if h.fuente == "ACERA":
        for par in (l.operacion, l.pruebas, l.construccion):
            _exigir(horas(*par), f"ACERA {p.año}-{p.mes:02d}: {par[1]} MWh / {par[0]} MW fuera de 2-8 horas", res)
        esc = escrituras_acera(l)
    elif h.fuente == "Generadoras":
        for par in (l.operacion, l.pruebas, l.construccion):
            _exigir(horas(*par), f"Generadoras {p.año}-{p.mes:02d}: {par[1]} MWh / {par[0]} MW fuera de 2-8 horas", res)
        esc = escrituras_generadoras(l)
    elif h.fuente == "Coordinador":
        _exigir(suma_categorias(l.total_reportado, l.categorias),
                f"Coordinador {p.año}-{p.mes:02d}: las categorías suman {sum(l.categorias.values()):.2f} MW y el informe dice {l.total_reportado:.2f}", res)
        esc = escrituras_coordinador(l)
        col = LETRAS_MES[p.mes - 1]
        estado_col = _estado_columna(valores, col, l)
        if estado_col == "conflicto":
            raise ExtraccionError(f"Energy Matrix columna {col} ya tiene otros valores que los del informe de {p.año}-{p.mes:02d}")
    else:  # Ministerio_Energia
        estado_dir = raiz / "estado"
        json_lamina = estado_dir / "laminas" / f"{p.año}{p.mes:02d}.json"
        z_vacio = valores["BESS"][f"Z{fila_bess(p)}"].value in (None, "")
        if not json_lamina.exists() and z_vacio:  # si Z ya tiene dato no hay nada que leer de la lámina
            png = estado_dir / "laminas_png" / f"{p.año}{p.mes:02d}.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            minenergia.renderizar_lamina(pdf, png)
            lam.registrar_pendiente(p, png, l, estado=estado_dir)
        esc = escrituras_min(l, json.loads(json_lamina.read_text(encoding="utf-8")) if json_lamina.exists() else None)
        extra = {"construccion_mw": l.construccion_mw}

    _validar_variacion(esc, valores, rangos)
    libres, conflictos = [], []
    for e in esc:
        actual = valores[e.hoja][e.ref].value
        if actual in (None, ""):
            libres.append(e)
        elif not _igual(actual, e):
            conflictos.append(f"{e.hoja}!{e.ref}: el Excel tiene {actual} y el reporte dice {_nuevo_valor(e)}")
    if conflictos:
        raise ExtraccionError("; ".join(conflictos))
    aplicar(libro, libres)
    if h.fuente == "Coordinador" and estado_col == "libre":
        aplicar_energy_matrix(libro, l)
        res.escritas.append((h.fuente, p, Escritura("Energy Matrix", f"{col}3:{col}13", valor=None)))
    for e in libres:
        res.escritas.append((h.fuente, p, e))
    if not libres and not (h.fuente == "Coordinador" and estado_col == "libre"):
        res.reflejados.append(f"{h.fuente} {p.año}-{p.mes:02d}")
    if h.fuente == "Ministerio_Energia":
        cola_min.append((p, pdf))
    manifiesto.registrar(h.fuente, p, h.url, sha, {e.ref: _nuevo_valor(e) for e in esc} | extra, origen=h.origen)


def _completar_z(raiz: Path, libro: LibroXml, valores, manifiesto: Manifiesto, res: Resultado) -> None:
    """Cuando Claude resuelve una lámina después de procesado el reporte, aquí se escribe la celda Z que quedó pendiente."""
    for ruta in sorted((raiz / "estado" / "laminas").glob("*.json")):
        clave = ruta.stem
        p = Periodo(int(clave[:4]), int(clave[4:]))
        if p.año != 2026:
            continue
        reg = next((r for r in manifiesto.reportes if r["fuente"] == "Ministerio_Energia" and r["periodo"] == f"{p.año}-{p.mes:02d}"), None)
        if reg is None or "construccion_mw" not in reg["valores"] or valores["BESS"][f"Z{fila_bess(p)}"].value not in (None, ""):
            continue
        if any(f == "Ministerio_Energia" and q == p for f, q, _ in res.escritas):
            continue
        lamina = json.loads(ruta.read_text(encoding="utf-8"))
        e = Escritura("BESS", f"Z{fila_bess(p)}", formula=f"+({reg['valores']['construccion_mw']}+{lamina['declarado']})",
                      cache=reg["valores"]["construccion_mw"] + lamina["declarado"])
        aplicar(libro, [e])
        res.escritas.append(("Ministerio_Energia", p, e))


def _resumen(res: Resultado, publicar: bool, hoy: date, raiz: Path) -> str:
    modo = "publicación activa" if publicar else "solo avisar (no se cambia nada en el repo)"
    t = [f"## Corrida semanal {hoy.isoformat()} — {modo}", ""]
    pend = lam.pendientes(estado=raiz / "estado")
    if not (res.escritas or res.fallos or res.avisos or res.omitidos or res.cambios_proyectos or pend):
        t.append("Sin novedades." + (f" Ya reflejados: {', '.join(res.reflejados)}." if res.reflejados else ""))
        return "\n".join(t)
    if res.escritas:
        t.append("### Celdas " + ("escritas" if publicar else "que se escribirían"))
        for f, p, e in res.escritas:
            dato = e.formula and f"={e.formula}" or e.valor
            t.append(f"- {f} {p.año}-{p.mes:02d}: {e.hoja}!{e.ref}" + (f" = {dato}" if e.valor is not None or e.formula else " (columna nueva)"))
    if res.reflejados:
        t.append(f"\nYa estaban reflejados en el Excel: {', '.join(res.reflejados)}.")
    if res.cambios_proyectos:
        c = res.cambios_proyectos
        t.append(f"\n### Main Future Projects\n- altas: {c.altas or 'ninguna'} · bajas: {c.bajas or 'ninguna'} · cambios de etapa: {[(n, a, b) for n, a, b in c.cambios_etapa] or 'ninguno'}")
        if c.sin_aparecer:
            t.append(f"- aviso: no aparecen en el reporte y se conservan: {c.sin_aparecer}")
    if res.omitidos:
        t.append("\n### Omitidos (sin celda donde escribir o ya cargados)")
        t.extend(f"- {o}" for o in res.omitidos)
    if res.avisos:
        t.append("\n### Avisos")
        t.extend(f"- {a}" for a in res.avisos)
    if pend:
        t.append("\n### Láminas de Min. Energía pendientes de lectura\n" + ", ".join(f"{p.año}-{p.mes:02d}" for p in pend))
    if res.fallos:
        t.append("\n### Fallos")
        t.extend(f"- {k}: {v}" for k, v in res.fallos.items())
    return "\n".join(t)


def main() -> int:
    """Punto de entrada: `python -m pipeline.semanal`. PUBLICAR=true activa el commit directo; sin eso, solo avisa."""
    import os

    from .alertas import crear_issue, sincronizar_issue
    from .publicar import publicar

    raiz = Path(__file__).resolve().parent.parent
    activo = os.environ.get("PUBLICAR", "").strip().lower() == "true"
    res = ejecutar(raiz, activo)
    (raiz / "resumen.md").write_text(res.resumen, encoding="utf-8")
    accion = publicar(res, raiz, activo)
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        if activo:
            sincronizar_issue("Alerta del pipeline BESS", res.fallos, repo, "alerta-pipeline")  # solo ante fallos
        else:
            crear_issue(f"Resumen semanal {date.today().isoformat()} (solo avisar)", res.resumen, repo, "resumen-semanal")
    print(res.resumen)
    print(f"\npublicación: {accion}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
