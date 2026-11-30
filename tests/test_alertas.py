from pipeline.alertas import crear_issue, sincronizar_issue


class GitHubFalso:
    """Issues en memoria: imita las llamadas `gh api` que usa el módulo."""

    def __init__(self):
        self.issues = []
        self.n = 0

    def __call__(self, metodo, ruta, campos=None):
        campos = campos or {}
        if metodo == "GET":
            etiqueta = ruta.split("labels=")[1].split("&")[0]
            return [i for i in self.issues if i["estado"] == "open" and etiqueta in i["etiquetas"]]
        if metodo == "POST":
            self.n += 1
            self.issues.append({"number": self.n, "title": campos["title"], "body": campos["body"], "estado": "open", "etiquetas": campos.get("labels[]", "")})
            return self.issues[-1]
        n = int(ruta.rsplit("/", 1)[1])
        i = next(x for x in self.issues if x["number"] == n)
        if "body" in campos:
            i["body"] = campos["body"]
        if "state" in campos:
            i["estado"] = campos["state"]
        return i


REPO = "dueño/repo"
FALLOS = {"Coordinador x": "bloqueado: HTTP 403"}


def test_abre_un_issue_cuando_hay_fallos():
    gh = GitHubFalso()
    assert sincronizar_issue("Alerta del pipeline BESS", FALLOS, REPO, "alerta-pipeline", gh=gh) == "creado"
    assert len(gh.issues) == 1 and "Coordinador x" in gh.issues[0]["body"]


def test_no_abre_issue_si_no_hay_fallos():
    gh = GitHubFalso()
    assert sincronizar_issue("Alerta del pipeline BESS", {}, REPO, "alerta-pipeline", gh=gh) == "sin_cambios"
    assert gh.issues == []


def test_actualiza_el_mismo_issue_si_los_fallos_cambian_y_no_duplica():
    gh = GitHubFalso()
    sincronizar_issue("Alerta del pipeline BESS", FALLOS, REPO, "alerta-pipeline", gh=gh)
    assert sincronizar_issue("Alerta del pipeline BESS", FALLOS, REPO, "alerta-pipeline", gh=gh) == "sin_cambios"   # mismo texto
    assert sincronizar_issue("Alerta del pipeline BESS", {"ACERA y": "tecnico"}, REPO, "alerta-pipeline", gh=gh) == "actualizado"
    assert len(gh.issues) == 1 and "ACERA y" in gh.issues[0]["body"]


def test_cierra_el_issue_cuando_los_fallos_desaparecen():
    gh = GitHubFalso()
    sincronizar_issue("Alerta del pipeline BESS", FALLOS, REPO, "alerta-pipeline", gh=gh)
    assert sincronizar_issue("Alerta del pipeline BESS", {}, REPO, "alerta-pipeline", gh=gh) == "cerrado"
    assert gh.issues[0]["estado"] == "closed"


def test_resumen_semanal_crea_un_issue_nuevo_aunque_no_haya_fallos():
    gh = GitHubFalso()
    crear_issue("Resumen semanal 2026-11-27 (solo avisar)", "Sin novedades.", REPO, "resumen-semanal", gh=gh)
    crear_issue("Resumen semanal 2026-12-04 (solo avisar)", "Sin novedades.", REPO, "resumen-semanal", gh=gh)
    assert len(gh.issues) == 2
