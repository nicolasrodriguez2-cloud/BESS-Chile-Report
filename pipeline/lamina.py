"""Lámina de Min. Energía: tarea pendiente para Claude y su resolución validada.

El script deja anotado el PNG de la lámina en `estado/pendientes.json`. Claude (en una sesión de
Claude Code) lee de la imagen solo "declarado en construcción" y el total del semicírculo y llama a
`resolver`, que valida la suma contra los números del texto del mismo informe.
"""
from __future__ import annotations

import json
from pathlib import Path

from .fuentes.minenergia import LecturaMin
from .modelos import ExtraccionError, Periodo

ESTADO = Path(__file__).resolve().parent.parent / "estado"
TOLERANCIA_MW = 2


def _clave(p: Periodo) -> str:
    return f"{p.año}{p.mes:02d}"


def _leer_pendientes(estado: Path) -> list[dict]:
    ruta = estado / "pendientes.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []


def _guardar_pendientes(estado: Path, filas: list[dict]) -> None:
    estado.mkdir(parents=True, exist_ok=True)
    (estado / "pendientes.json").write_text(json.dumps(filas, ensure_ascii=False, indent=2), encoding="utf-8")


def registrar_pendiente(periodo: Periodo, png: Path, lectura: LecturaMin, *, estado: Path = ESTADO) -> None:
    """Anota que falta leer la lámina de `periodo`. Si ya estaba anotada, la reemplaza."""
    filas = [f for f in _leer_pendientes(estado) if f["periodo"] != _clave(periodo)]
    filas.append({
        "periodo": _clave(periodo),
        "png": str(png),
        # la lámina usa los números del texto del informe, no los totales de las tablas
        "operativos": lectura.operativos_mw,
        "pruebas": lectura.pruebas_mw_texto if lectura.pruebas_mw_texto is not None else lectura.pruebas_mw,
        "construccion": lectura.construccion_mw_texto if lectura.construccion_mw_texto is not None else lectura.construccion_mw,
    })
    _guardar_pendientes(estado, filas)


def pendientes(*, estado: Path = ESTADO) -> list[Periodo]:
    return [Periodo(int(f["periodo"][:4]), int(f["periodo"][4:])) for f in _leer_pendientes(estado)]


def resolver(periodo: Periodo, declarado: int, total: int, *, estado: Path = ESTADO) -> dict:
    """Valida los dos números leídos de la imagen y los guarda en `estado/laminas/AAAAMM.json`."""
    filas = _leer_pendientes(estado)
    fila = next((f for f in filas if f["periodo"] == _clave(periodo)), None)
    if fila is None:
        raise ExtraccionError(f"no hay lámina pendiente para {_clave(periodo)}")
    suma = fila["operativos"] + fila["pruebas"] + fila["construccion"] + declarado
    if abs(suma - total) > TOLERANCIA_MW:
        raise ExtraccionError(
            f"lámina {_clave(periodo)}: operativos {fila['operativos']} + pruebas {fila['pruebas']} + construcción "
            f"{fila['construccion']} + declarado {declarado} = {suma}, pero el total leído es {total} (tolerancia ±{TOLERANCIA_MW} MW)"
        )
    anterior = estado / "laminas" / f"{_clave(Periodo(periodo.año - (periodo.mes == 1), 12 if periodo.mes == 1 else periodo.mes - 1))}.json"
    marca = None
    if anterior.exists() and json.loads(anterior.read_text(encoding="utf-8")).get("declarado") == declarado:
        marca = "posible dato desactualizado"
    resultado = {"periodo": _clave(periodo), "construccion": fila["construccion"], "declarado": declarado, "total": total, "marca": marca}
    (estado / "laminas").mkdir(parents=True, exist_ok=True)
    (estado / "laminas" / f"{_clave(periodo)}.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    _guardar_pendientes(estado, [f for f in filas if f is not fila])
    return resultado
