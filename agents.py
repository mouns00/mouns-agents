"""MOUNS AGENTS v1 - equipe d'agents gratuite (GitHub Actions + Gemini palier gratuit).
Rien n'est envoye a des tiers : tout finit dans un rapport (issue GitHub) que Mouns valide."""
import os, json, datetime, urllib.request, urllib.parse, urllib.error
TOK = os.environ["GITHUB_TOKEN"]; REPO = os.environ["GITHUB_REPOSITORY"]
CFG = json.load(open("config.json"))

def get(url, data=None, headers={}):
    r = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                               headers={"Content-Type": "application/json", **headers})
    try: t = urllib.request.urlopen(r, timeout=120).read().decode()
    except urllib.error.HTTPError as e: raise RuntimeError(f"{url} -> {e.code} {e.read().decode()[:300]}")
    try: return json.loads(t)
    except Exception: raise RuntimeError(f"{url} -> reponse non JSON: {t[:300]!r}")

def llm(prompt):  # Google Gemini, palier gratuit (cle gratuite AI Studio dans le secret GEMINI_API_KEY)
    import time
    k = os.environ["GEMINI_API_KEY"]; base = "https://generativelanguage.googleapis.com/v1beta/"
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    noms = [f"models/{CFG['modele']}"]
    try: noms += [m["name"] for m in get(f"{base}models?key={k}")["models"] if "flash" in m["name"] and not any(x in m["name"] for x in ("tts", "image", "audio", "live", "embedding"))
                  and "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception: pass
    err = None
    for essai in range(6):  # serveur surcharge (503/429) : on attend et on change de modele
        try: return get(f"{base}{noms[essai % len(noms)]}:generateContent?key={k}", body)["candidates"][0]["content"]["parts"][0]["text"]
        except RuntimeError as e: err = e; time.sleep(20 * (essai + 1))
    raise err

def veille():  # Agent 1 : appels d'offres France (BOAMP) + Europe (TED)
    out, hier = [], (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
    for mot in CFG["mots_cles"]:
        try:
            q = urllib.parse.urlencode({"where": f'search("{mot}") and dateparution>="{hier}"', "limit": 20})
            for r in get("https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records?" + q)["results"]:
                out.append(f"[FR] {r.get('objet')} | acheteur: {r.get('nomacheteur')} | limite: {r.get('datelimitereponse')} | https://www.boamp.fr/pages/avis/?q=idweb:{r.get('idweb')}")
        except Exception as e: out.append(f"(erreur BOAMP '{mot}': {e})")
    try:
        r = get("https://api.ted.europa.eu/v3/notices/search", {"query": CFG["requete_ted"], "fields": ["notice-title", "buyer-name", "deadline-receipt-tender-date-lot"], "limit": 20})
        for n in r.get("notices", []):
            t = n.get("notice-title", {}); t = t.get("fra") or t.get("eng") or next(iter(t.values()), "") if isinstance(t, dict) else t
            out.append(f"[EU] {t} | https://ted.europa.eu/fr/notice/-/detail/{n.get('publication-number')}")
    except Exception as e: out.append(f"(erreur TED: {e})")
    return list(dict.fromkeys(out))

def idees():  # Agent 5 : automatisations qui marchent deja (depots GitHub qui montent)
    d = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()
    q = urllib.parse.quote(f"automation OR bot OR agent created:>{d} stars:>50")
    r = get(f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=15", headers={"Authorization": f"Bearer {TOK}"})
    return [f"{x['full_name']} ({x['stargazers_count']}*) : {x['description']} {x['html_url']}" for x in r["items"]]

def lanceur():  # Agent 7 : fait tourner chaque automatisation deja construite et autorisee
    import glob, subprocess
    out = []
    for f in sorted(glob.glob("automatisations/*/run.py")):
        try: r = subprocess.run(["python", f], capture_output=True, text=True, timeout=300); txt = (r.stdout + r.stderr)[-2500:]
        except Exception as e: txt = f"erreur: {e}"
        out.append(f"### {f.split('/')[1]}\n```\n{txt}\n```")
    return "\n".join(out) or "(aucune automatisation construite pour l'instant)"

def entreprises(ao):  # Agent 8 : pour chaque opportunite, 3 entreprises capables (annuaire public SIRENE, sans cle)
    rep = llm("Parmi ces appels d'offres, choisis les 5 meilleurs pour un apporteur d'affaires (marche accessible a une PME). "
              "Reponds UNIQUEMENT en JSON : liste de {\"ao\": \"titre court + lien\", \"activite\": \"2-3 mots pour chercher des entreprises (ex: ambulance, transport sanitaire)\", \"departement\": \"code a 2 chiffres du lieu, sinon 84\"}.\n" + "\n".join(ao[:60]))
    out = []
    try: choix = json.loads(rep[rep.index("["): rep.rindex("]") + 1])
    except Exception: return "(selection illisible)"
    for c in choix[:5]:
        try:
            rs = []
            for mot in (c["activite"], c["activite"].split()[0]):  # si rien : mot plus large
                q = urllib.parse.urlencode({"q": mot, "departement": c["departement"], "etat_administratif": "A", "per_page": 3})
                rs = get("https://recherche-entreprises.api.gouv.fr/search?" + q)["results"]
                if rs: break
            l = [f"  - {e['nom_complet']} ({e['siege'].get('adresse', '')}) https://annuaire-entreprises.data.gouv.fr/entreprise/{e['siren']}" for e in rs]
        except Exception as e: l = [f"  - (erreur annuaire: {e})"]
        out.append(f"* {c['ao']} -> {c['activite']} ({c['departement']})\n" + "\n".join(l))
    return "\n".join(out)

def main():
    lance = lanceur()
    ao, gh = veille(), idees()
    ent = entreprises(ao); print(ent)
    p = CFG["profil"]
    ana = llm(f"""Tu es l'equipe d'agents de Mouns ({p}). En francais simple, sans inventer de faits.
1) AGENT CORRESPONDANCE : voici les 5 meilleurs appels d'offres et des entreprises reelles trouvees dans l'annuaire public ; pour chacun, laquelle contacter en premier et pourquoi. N'utilise QUE les entreprises de la liste (jamais de nom invente) et recopie leur lien annuaire ; si la liste est vide ou en erreur, ecris-le.
2) AGENT REDACTION : pour chacun, un message court (5 lignes) pret a copier, adresse a cette entreprise par son nom : Mouns leur apporte ce marche, prepare le dossier si besoin, et ne touche une commission (3 a 5 %) que si le marche est gagne.
OPPORTUNITES + ENTREPRISES :\n""" + ent + """
3) AGENT IDEES : parmi ces projets GitHub, les 3 dont on peut s'inspirer pour gagner de l'argent ; pour chacun : ce qu'il fait, comment l'ameliorer, comment le monetiser, difficulte (1-5), risques legaux.
4) AGENT CONTROLE : 3 lignes de bilan honnete.
5) PROPOSITION DU JOUR : choisis UNE idee (parmi le 3) realisable en un seul script Python sans cle API, avec seulement des donnees publiques gratuites, qui produit chaque jour un resultat utile pour gagner de l'argent (liste d'opportunites, analyse...). Termine OBLIGATOIREMENT par un bloc ```json {{"nom": "nom-court-sans-espace", "objectif": "...", "sources": ["url publique"], "sortie": "ce que le script affiche"}} ```.
APPELS D'OFFRES :\n""" + "\n".join(ao[:60]) + "\nPROJETS GITHUB :\n" + "\n".join(gh))
    corps = ("**Reponds `OK` en commentaire pour tout autoriser** : l'agent Constructeur fabrique la proposition du jour, la teste et l'ajoute aux automatisations qui tournent chaque matin.\n\n"
             + ana + "\n\n## Entreprises trouvees (annuaire public)\n" + ent + "\n\n## Resultats des automatisations en service\n" + lance + "\n\n---\n<details><summary>Donnees brutes</summary>\n\n" + "\n".join("- " + x for x in ao + gh) + "\n</details>")
    get(f"https://api.github.com/repos/{REPO}/issues", {"title": f"Rapport des agents {datetime.date.today()}", "body": corps[:60000]},
        {"Authorization": f"Bearer {TOK}"})

if __name__ == "__main__": main()
