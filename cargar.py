"""Carga backlog.json en GitHub (issues con sub-issues) y en un Project. Reanudable.

    python cargar.py dry            valida sin escribir nada
    python cargar.py run [MODULO]   ejecuta (todo, o solo un módulo)
    python cargar.py check          compara lo cargado con backlog.json
Cada issue lleva un marcador oculto; al reanudar se buscan los marcadores para no duplicar.
"""
import argparse, json, subprocess, sys, time, re, hashlib
from pathlib import Path

ITEMS, S, CFG = [], {}, {}
OWNER = REPO = MARCA = PREFIJO = ""
PNUM, STATE, SOLO = 0, Path("estado.json"), None

def cargar_config(config, backlog, solo=None):
    global OWNER, REPO, PNUM, MARCA, PREFIJO, STATE, SOLO
    CFG.clear(); CFG.update(json.loads(Path(config).read_text(encoding="utf-8")))
    OWNER, REPO, PNUM = CFG["owner"], CFG["repo"], int(CFG["project"])
    MARCA, PREFIJO, SOLO = CFG["etiqueta"], CFG["marcador"], solo
    ruta = Path(backlog).resolve()
    ITEMS[:] = json.loads(ruta.read_text(encoding="utf-8"))
    STATE = ruta.with_name(f"{OWNER}-{REPO}-{PNUM}.estado.json")   # uno por destino
    S.clear()
    if STATE.exists(): S.update(json.loads(STATE.read_text(encoding="utf-8")))

def marca(key): return f"\n\n<!-- {PREFIJO}:{key} -->"

def clave(body):
    m = re.search(rf"<!-- {re.escape(PREFIJO)}:(\S+) -->", body)
    return m and m.group(1)

def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}})
    for intento in range(12):
        p = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=body, capture_output=True, text=True, encoding="utf-8")
        try: r = json.loads(p.stdout)
        except Exception: r = None
        if p.returncode == 0 and r and not r.get("errors"): return r["data"]
        e = (p.stderr + p.stdout).lower()
        if any(x in e for x in ("rate limit", "secondary", "abuse", "too quickly", "502", "503", "timeout", "eof", "reset", "dial tcp", "connection", "something went wrong")):
            w = min(900, 60 * (intento + 1)); print(f"  espera {w}s (límite o red)", flush=True); time.sleep(w)
            if "createissue" in query.lower(): raise Reintentar()
            continue
        raise RuntimeError(e[:600])
    raise RuntimeError("reintentos agotados")

class Reintentar(Exception): pass

def huella(it): return hashlib.sha1((it["title"] + "\0" + it["body"]).encode()).hexdigest()

def datos(it): return [it["inicio"], it["fin"], it["sprint"], it["modulo"]]

def guardar():
    tmp = STATE.with_suffix(".tmp"); tmp.write_text(json.dumps(S, indent=1), encoding="utf-8"); tmp.replace(STATE)

def existentes():
    """marcador -> (id, número) de lo ya creado, leyendo GitHub."""
    out, cur = {}, None
    while True:
        d = gql("""query($o:String!,$r:String!,$c:String){repository(owner:$o,name:$r){issues(first:100,after:$c,labels:["%s"],states:[OPEN,CLOSED]){
                 pageInfo{hasNextPage endCursor} nodes{id number body}}}}""" % MARCA, {"o": OWNER, "r": REPO, "c": cur})["repository"]["issues"]
        for n in d["nodes"]:
            k = clave(n["body"])
            if k: out[k] = (n["id"], n["number"])
        if not d["pageInfo"]["hasNextPage"]: return out
        cur = d["pageInfo"]["endCursor"]

def preparar():
    d = gql("""query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){id labels(first:100){nodes{id name}}}
              repositoryOwner(login:$o){... on ProjectV2Owner{projectV2(number:$n){id fields(first:40){nodes{... on ProjectV2FieldCommon{id name} ... on ProjectV2SingleSelectField{options{id name}}}}}}}}""",
            {"o": OWNER, "r": REPO, "n": PNUM})
    repo, prj = d["repository"], d["repositoryOwner"]["projectV2"]
    nombres = [MARCA, "nivel:modulo", "nivel:issue", "nivel:subissue"] + sorted({"mod:" + i["modulo"] for i in ITEMS})
    hay = {l["name"] for l in repo["labels"]["nodes"]}
    for n in nombres:
        if n not in hay:
            p = subprocess.run(["gh", "label", "create", n, "-R", f"{OWNER}/{REPO}", "--color", "5319e7", "--force"], capture_output=True, text=True)
            if p.returncode: raise RuntimeError(p.stderr)
    etiquetas = {}
    for n in nombres:
        r = gql("query($o:String!,$r:String!,$n:String!){repository(owner:$o,name:$r){label(name:$n){id}}}", {"o": OWNER, "r": REPO, "n": n})
        etiquetas[n] = r["repository"]["label"]["id"]
    campos = {f["name"]: f for f in prj["fields"]["nodes"] if f}
    def crear(nombre, tipo, opciones=None):
        if nombre in campos: return
        args = ["gh", "project", "field-create", str(PNUM), "--owner", OWNER, "--name", nombre, "--data-type", tipo, "--format", "json"]
        if opciones: args += ["--single-select-options", ",".join(opciones)]
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
        if p.returncode: raise RuntimeError(p.stderr)
    usa_sprint = any(i["sprint"] for i in ITEMS)
    requeridos = [("Start date", "DATE", None), ("Target date", "DATE", None), ("Módulo", "TEXT", None)]
    if usa_sprint: requeridos.append(("Sprint", "SINGLE_SELECT", CFG["sprints"]))
    # Todo se valida antes de crear campos o issues
    estado = CFG.get("estado_inicial")
    if estado and estado not in {o["name"] for o in campos.get("Status", {}).get("options", [])}:
        raise SystemExit(f"El project no tiene el estado '{estado}' en el campo Status.")
    if usa_sprint:
        opciones = {o["name"] for o in campos["Sprint"].get("options", [])} if "Sprint" in campos else set(CFG["sprints"])
        faltan = sorted({i["sprint"] for i in ITEMS if i["sprint"]} - opciones)
        if faltan: raise SystemExit(f"Faltan opciones de Sprint: {', '.join(faltan)}")
    nuevos = [r for r in requeridos if r[0] not in campos]
    for nombre, tipo, opciones in nuevos: crear(nombre, tipo, opciones)
    if nuevos: return preparar()
    return repo["id"], prj["id"], etiquetas, campos

def agregar(prj, contenido):
    """Añade al project; si GitHub ya lo añadió (automatización de sub-issues), usa ese elemento."""
    for intento in range(6):
        d = gql("query($c:ID!){node(id:$c){... on Issue{projectItems(first:20){nodes{id project{id}}}}}}", {"c": contenido})
        for n in d["node"]["projectItems"]["nodes"]:
            if n["project"]["id"] == prj: return n["id"]
        try:
            return gql("mutation($p:ID!,$c:ID!){addProjectV2ItemById(input:{projectId:$p,contentId:$c}){item{id}}}",
                       {"p": prj, "c": contenido})["addProjectV2ItemById"]["item"]["id"]
        except RuntimeError as err:
            if "already exists" not in str(err): raise
            time.sleep(5 * (intento + 1))
    raise RuntimeError("no se pudo añadir al project")

def campos_item(prj, item, it, campos, nuevo=True):
    vals = [("Start date", {"date": it["inicio"]}), ("Target date", {"date": it["fin"]}), ("Módulo", {"text": it["modulo"]})]
    estado = CFG.get("estado_inicial")
    if nuevo and estado:   # solo issues recién creados: nunca se pisa el estado de uno existente
        op = {o["name"]: o["id"] for o in campos["Status"]["options"]}
        vals.append(("Status", {"singleSelectOptionId": op[estado]}))
    if it["sprint"]:
        sp = {o["name"]: o["id"] for o in campos["Sprint"]["options"]}
        vals.append(("Sprint", {"singleSelectOptionId": sp[it["sprint"]]}))
    q = ",".join(f"$v{k}:ProjectV2FieldValue!" for k in range(len(vals)))
    m = " ".join(f'f{k}: updateProjectV2ItemFieldValue(input:{{projectId:$p,itemId:$i,fieldId:"{campos[n]["id"]}",value:$v{k}}}){{clientMutationId}}' for k, (n, _) in enumerate(vals))
    gql(f"mutation($p:ID!,$i:ID!,{q}){{{m}}}", {"p": prj, "i": item, **{f"v{k}": v for k, (_, v) in enumerate(vals)}})

def correr():
    repo, prj, et, campos = preparar()
    ya = existentes()
    for k, (i, n) in ya.items():
        S.setdefault(k, {}).update(id=i, num=n)
    guardar()
    lote = [it for it in ITEMS if not SOLO or it["modulo"] == SOLO]
    for pos, it in enumerate(lote, 1):
        e = S.setdefault(it["key"], {})
        while "id" not in e:
            padre = S[it["padre"]]["id"] if it["padre"] else None
            inp = {"repositoryId": repo, "title": it["title"], "body": it["body"] + marca(it["key"]),
                   "labelIds": [et[MARCA], et["nivel:" + it["nivel"]], et["mod:" + it["modulo"]]]}
            if padre: inp["parentIssueId"] = padre
            try:
                n = gql("mutation($i:CreateIssueInput!){createIssue(input:$i){issue{id number}}}", {"i": inp})["createIssue"]["issue"]
                e.update(id=n["id"], num=n["number"], h=huella(it), pa=it["padre"], md=it["modulo"], nuevo=True)
            except Reintentar:
                hallado = existentes().get(it["key"])
                if hallado: e.update(id=hallado[0], num=hallado[1], nuevo=True)
            guardar()
        if e.get("h") != huella(it):
            gql("mutation($i:UpdateIssueInput!){updateIssue(input:$i){issue{number}}}",
                {"i": {"id": e["id"], "title": it["title"], "body": it["body"] + marca(it["key"])}})
            e["h"] = huella(it); guardar(); time.sleep(1.5)
        if it["padre"] and e.get("pa", it["padre"]) != it["padre"]:     # cambió de padre
            gql("mutation($p:ID!,$s:ID!){addSubIssue(input:{issueId:$p,subIssueId:$s,replaceParent:true}){issue{number}}}",
                {"p": S[it["padre"]]["id"], "s": e["id"]})
            e["pa"] = it["padre"]; guardar(); time.sleep(1.5)
        if e.get("md", it["modulo"]) != it["modulo"]:                   # cambió de módulo: etiquetas
            gql("mutation($i:UpdateIssueInput!){updateIssue(input:$i){issue{number}}}",
                {"i": {"id": e["id"], "labelIds": [et[MARCA], et["nivel:" + it["nivel"]], et["mod:" + it["modulo"]]]}})
            e["md"] = it["modulo"]; guardar(); time.sleep(1.5)
        if "item" not in e:
            e["item"] = agregar(prj, e["id"])
            guardar()
        if not e.get("ok"):
            campos_item(prj, e["item"], it, campos, nuevo=e.get("nuevo", False)); e.update(ok=True, f=datos(it)); guardar()
            time.sleep(7)     # ~500 creaciones por hora es el tope de GitHub
        elif e.get("f", datos(it)) != datos(it):                        # cambiaron fechas, sprint o módulo
            campos_item(prj, e["item"], it, campos, nuevo=False); e["f"] = datos(it); guardar(); time.sleep(1.5)
        if pos % 25 == 0: print(f"{pos}/{len(lote)} {it['key']} #{e['num']}", flush=True)
    print("terminado", len(lote))

def comprobar():
    vivos, cur = {}, None
    while True:
        d = gql("""query($o:String!,$n:Int!,$c:String){repositoryOwner(login:$o){... on ProjectV2Owner{projectV2(number:$n){items(first:100,after:$c){pageInfo{hasNextPage endCursor}
          nodes{content{... on Issue{number title body parent{number}}}
          s:fieldValueByName(name:"Start date"){... on ProjectV2ItemFieldDateValue{date}}
          t:fieldValueByName(name:"Target date"){... on ProjectV2ItemFieldDateValue{date}}
          p:fieldValueByName(name:"Sprint"){... on ProjectV2ItemFieldSingleSelectValue{name}}
          u:fieldValueByName(name:"Módulo"){... on ProjectV2ItemFieldTextValue{text}}}}}}}}""", {"o": OWNER, "n": PNUM, "c": cur})["repositoryOwner"]["projectV2"]["items"]
        for x in d["nodes"]:
            k = clave((x["content"] or {}).get("body", ""))
            if k:
                if k in vivos: print("duplicado:", k)
                vivos[k] = x
        if not d["pageInfo"]["hasNextPage"]: break
        cur = d["pageInfo"]["endCursor"]
    mal = []
    for it in ITEMS:
        v = vivos.get(it["key"])
        if not v: mal.append(f"{it['key']}: falta"); continue
        if (v["s"] or {}).get("date") != it["inicio"] or (v["t"] or {}).get("date") != it["fin"]: mal.append(f"{it['key']}: fechas")
        p = (v["content"]["parent"] or {}).get("number")
        if it["padre"] and p != S.get(it["padre"], {}).get("num"): mal.append(f"{it['key']}: padre")
        if v["content"]["title"] != it["title"]: mal.append(f"{it['key']}: título")
        if ((v["p"] or {}).get("name") or "") != it["sprint"] or (v["u"] or {}).get("text") != it["modulo"]: mal.append(f"{it['key']}: sprint o módulo")
        if v["content"]["body"].replace("\r", "").split(f"\n\n<!-- {PREFIJO}:")[0].strip() != it["body"].strip(): mal.append(f"{it['key']}: cuerpo")
    print("en project", len(vivos), "de", len(ITEMS), "| diferencias", len(mal)); print("\n".join(mal[:40]))

def validar():
    keys = set()
    for it in ITEMS:
        faltan = {"key", "nivel", "padre", "modulo", "title", "body", "inicio", "fin", "sprint"} - it.keys()
        if faltan: raise SystemExit(f"{it.get('key', '?')}: faltan {', '.join(sorted(faltan))}")
        if it["key"] in keys: raise SystemExit(f"{it['key']}: repetido")
        if it["nivel"] not in ("modulo", "issue", "subissue"): raise SystemExit(f"{it['key']}: nivel no válido")
        if it["padre"] and it["padre"] not in keys: raise SystemExit(f"{it['key']}: el padre debe ir antes")
        keys.add(it["key"])

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description="Carga un backlog en GitHub Issues y Projects.")
    a.add_argument("modo", choices=["dry", "run", "check"])
    a.add_argument("modulo", nargs="?")
    a.add_argument("--config", default="config.json")
    a.add_argument("--backlog", default="backlog.json")
    o = a.parse_args()
    cargar_config(o.config, o.backlog, o.modulo)
    validar()
    if o.modo == "run": correr()
    elif o.modo == "check": comprobar()
    else: print("dry:", len(ITEMS), "elementos válidos; repo", f"{OWNER}/{REPO}", "project", PNUM)

if __name__ == "__main__":
    main()
