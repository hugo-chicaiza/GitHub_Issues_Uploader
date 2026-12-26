"""Simula GitHub en memoria: comprueba que repetir la carga no duplica ni pisa el estado."""
import json, shutil, tempfile, unittest
from pathlib import Path
import cargar

AQUI = Path(__file__).resolve().parent
ESTADOS = [{"id": "st1", "name": "Backlog"}]
CAMPOS = [{"id": "f1", "name": "Status", "options": ESTADOS}, {"id": "f2", "name": "Start date"},
          {"id": "f3", "name": "Target date"}, {"id": "f4", "name": "Módulo"},
          {"id": "f5", "name": "Sprint", "options": [{"id": "s1", "name": "S1"}, {"id": "s2", "name": "S2"}]}]


class Falso:
    def __init__(self):
        self.issues, self.estados_puestos = [], 0

    def gql(self, q, v=None):
        if "repositoryOwner" in q:
            return {"repository": {"id": "R", "labels": {"nodes": []}},
                    "repositoryOwner": {"projectV2": {"id": "P", "fields": {"nodes": CAMPOS}}}}
        if "label(name" in q:
            return {"repository": {"label": {"id": v["n"]}}}
        if "issues(first" in q:
            return {"repository": {"issues": {"pageInfo": {"hasNextPage": False}, "nodes": self.issues}}}
        if "createIssue" in q:
            n = len(self.issues) + 1
            self.issues.append({"id": f"I{n}", "number": n, "body": v["i"]["body"]})
            return {"createIssue": {"issue": self.issues[-1]}}
        if "projectItems" in q:
            return {"node": {"projectItems": {"nodes": []}}}
        if "addProjectV2ItemById" in q:
            return {"addProjectV2ItemById": {"item": {"id": "it" + v["c"]}}}
        if "updateProjectV2ItemFieldValue" in q:
            self.estados_puestos += any(x == {"singleSelectOptionId": "st1"} for x in v.values())
        return {}


class Carga(unittest.TestCase):
    def test_repetir_no_duplica_ni_pisa_estado(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        for n in ("config", "backlog"):
            shutil.copy(AQUI / f"{n}.example.json", d / f"{n}.json")
        falso = Falso()
        cargar.gql, cargar.time.sleep = falso.gql, lambda s: None
        cargar.subprocess.run = lambda *a, **k: type("P", (), {"returncode": 0, "stderr": ""})()

        def correr():
            cargar.cargar_config(d / "config.json", d / "backlog.json")
            cargar.validar()
            cargar.correr()

        correr()
        self.assertEqual((len(falso.issues), falso.estados_puestos), (3, 3))
        correr()
        self.assertEqual((len(falso.issues), falso.estados_puestos), (3, 3))
        (d / "tu-usuario-u-organizacion-tu-repositorio-1.estado.json").unlink()      # clon nuevo, sin archivo de estado
        correr()
        self.assertEqual((len(falso.issues), falso.estados_puestos), (3, 3))
        config = json.loads((d / "config.json").read_text(encoding="utf-8"))
        config["repo"] = "otro-repositorio"      # otro destino: no hereda el avance del anterior
        (d / "config.json").write_text(json.dumps(config), encoding="utf-8")
        falso = Falso()
        cargar.gql = falso.gql
        correr()
        self.assertEqual(len(falso.issues), 3)


if __name__ == "__main__":
    unittest.main()
