"""Agent Constructeur : lance seulement apres le OK de Mouns sur le rapport du jour.
Reproduit en mieux la proposition du jour sous forme de script, le teste, et l'ajoute au lanceur quotidien."""
import os, re, json, subprocess
from agents import llm, get, TOK, REPO
issue = json.load(open(os.environ["GITHUB_EVENT_PATH"]))["issue"]
m = re.search(r"```json\s*(\{.*?\})\s*```", issue["body"], re.S)
def dire(t): get(f"https://api.github.com/repos/{REPO}/issues/{issue['number']}/comments", {"body": t}, {"Authorization": f"Bearer {TOK}"})
if not m: dire("Constructeur : pas de proposition JSON dans ce rapport, rien a construire."); raise SystemExit
spec = json.loads(m.group(1)); nom = re.sub(r"[^a-z0-9-]", "", spec["nom"].lower())[:40] or "auto"
ADRESSES_OK = "BOAMP: https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records (where=search(\"mot\"), champs objet, nomacheteur, dateparution, datelimitereponse, idweb, code_departement) ; GitHub: https://api.github.com/search/repositories"
def ecrire(extra=""):
    return llm(f"""Adresses d'API publiques qui marchent (utilise-les en priorite) : {ADRESSES_OK}. {extra}
Ecris un script Python 3 complet, bibliotheque standard uniquement (urllib, json, csv, re, datetime).
Objectif : {spec['objectif']}. Sources publiques : {spec.get('sources')}. Sortie : {spec.get('sortie')}.
Regles strictes : aucune cle API, aucun envoi d'e-mail/message/publication, aucun achat, aucune ecriture hors de son dossier,
respecter robots.txt et les conditions des sites, gerer les erreurs reseau sans planter, finir en moins de 4 minutes,
afficher en francais un resultat court et utile. Reponds UNIQUEMENT avec le code dans un bloc ```python.""")
d = f"automatisations/{nom}"; os.makedirs(d, exist_ok=True); json.dump(spec, open(f"{d}/spec.json", "w"), ensure_ascii=False, indent=1)
extra = ""
for essai in (1, 2):  # 2 essais : au 2e, l'IA voit l'erreur du 1er
    code = re.search(r"```python\s*(.*?)```", ecrire(extra), re.S).group(1); open(f"{d}/run.py", "w").write(code)
    try: r = subprocess.run(["python", f"{d}/run.py"], capture_output=True, text=True, timeout=300); test = (r.stdout + r.stderr)[-2000:]
    except Exception as e: r, test = None, str(e)
    ok = r is not None and r.returncode == 0 and not re.search(r"erreur|error|404|aucune donnee", test, re.I)
    if ok: break
    extra = f"Ta version precedente a echoue avec cette sortie, corrige : {test[-800:]}"
if not ok:
    import shutil; shutil.rmtree(d); dire(f"Constructeur : `{nom}` a echoue au test, non lance.\n```\n{test}\n```"); raise SystemExit
dire(f"Constructeur : `{nom}` construit, teste et lance (tournera chaque matin).\n```\n{test}\n```")
