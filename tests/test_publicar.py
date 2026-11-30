import subprocess
from datetime import date
from pathlib import Path

import pytest

from pipeline.modelos import Escritura, Periodo
from pipeline.publicar import publicar
from pipeline.semanal import Resultado


class Ejecutor:
    """Registra los comandos git y devuelve códigos de salida programados por subcomando."""

    def __init__(self, codigos=None):
        self.llamadas = []
        self.codigos = {k: list(v) for k, v in (codigos or {}).items()}

    def __call__(self, cmd, cwd=None):
        self.llamadas.append(cmd)
        sub = cmd[1]
        rc = self.codigos.get(sub, [0]).pop(0) if self.codigos.get(sub) else 0
        return subprocess.CompletedProcess(cmd, rc, "", "rechazado" if rc else "")

    def subcomandos(self):
        return [c[1] for c in self.llamadas]


def _res(con_cambios=True, fallos=None):
    r = Resultado()
    if con_cambios:
        r.escritas.append(("ACERA", Periodo(2026, 10), Escritura("BESS", "E13", valor=3672)))
    r.fallos = fallos or {}
    return r


def test_solo_avisar_no_hace_commit(tmp_path):
    ej = Ejecutor()
    assert publicar(_res(), tmp_path, activo=False, ejecutor=ej) == "solo_aviso"
    assert ej.llamadas == []


def test_activo_con_cambios_hace_commit_y_push(tmp_path):
    ej = Ejecutor({"diff": [1]})                     # diff --cached --quiet con rc 1 = hay cambios
    assert publicar(_res(), tmp_path, activo=True, ejecutor=ej) == "commit"
    assert ej.subcomandos() == ["add", "diff", "commit", "push"]
    mensaje = next(c for c in ej.llamadas if c[1] == "commit")[-1]
    assert "ACERA 2026-10" in mensaje


def test_activo_sin_cambios_no_hace_commit(tmp_path):
    ej = Ejecutor({"diff": [0]})
    assert publicar(_res(con_cambios=False), tmp_path, activo=True, ejecutor=ej) == "nada"
    assert "commit" not in ej.subcomandos()


def test_con_fallos_de_otras_fuentes_igual_publica_lo_bueno(tmp_path):
    ej = Ejecutor({"diff": [1]})
    assert publicar(_res(fallos={"Coordinador x": "bloqueado: HTTP 403"}), tmp_path, activo=True, ejecutor=ej) == "commit"


def test_si_fallo_la_verificacion_del_excel_no_publica(tmp_path):
    ej = Ejecutor({"diff": [1]})
    assert publicar(_res(fallos={"Excel": "cambió una parte"}), tmp_path, activo=True, ejecutor=ej) == "bloqueado"
    assert ej.llamadas == []


def test_push_rechazado_hace_un_solo_pull_rebase_y_reintenta(tmp_path):
    ej = Ejecutor({"diff": [1], "push": [1, 0]})     # el primer push falla (alguien subió algo), el segundo pasa
    assert publicar(_res(), tmp_path, activo=True, ejecutor=ej) == "commit"
    assert ej.subcomandos() == ["add", "diff", "commit", "push", "pull", "push"]


def test_push_que_vuelve_a_fallar_lanza_error_y_no_pierde_el_commit(tmp_path):
    ej = Ejecutor({"diff": [1], "push": [1, 1]})
    with pytest.raises(RuntimeError):
        publicar(_res(), tmp_path, activo=True, ejecutor=ej)
    assert "reset" not in ej.subcomandos()           # el commit local queda: nada se descarta
