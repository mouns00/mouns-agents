"""MOUNS AGENTS v1 - equipe d'agents gratuite (GitHub Actions + Gemini palier gratuit).
L'agent Envoi ecrit lui-meme aux entreprises (Gmail, max 5/jour, jamais 2 fois la meme)."""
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

def llm(prompt, web=False):  # Google Gemini, palier gratuit (cle gratuite AI Studio dans le secret GEMINI_API_KEY)
    import time
    k = os.environ["GEMINI_API_KEY"]; base = "https://generativelanguage.googleapis.com/v1beta/"
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    if web: body["tools"] = [{"google_search": {}}]  # recherche Google (palier gratuit)
    noms = [f"models/{CFG['modele']}"]
    try: noms += [m["name"] for m in get(f"{base}models", headers={"x-goog-api-key": k})["models"] if "flash" in m["name"] and not any(x in m["name"] for x in ("tts", "image", "audio", "live", "embedding"))
                  and "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception: pass
    err = None
    for essai in range(6):  # serveur surcharge (503/429) : on attend et on change de modele
        try: return get(f"{base}{noms[essai % len(noms)]}:generateContent", body, {"x-goog-api-key": k})["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e: err = e; time.sleep(20 * (essai + 1))  # surcharge ou delai depasse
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
              "Reponds UNIQUEMENT en JSON : liste de {\"ao\": \"titre court + lien\", \"activite\": \"2-3 mots pour chercher des entreprises (ex: ambulance, transport sanitaire)\", \"departement\": \"code a 2 chiffres du lieu, sinon 84\", \"naf\": \"code NAF officiel des entreprises qui font ce travail, format 81.21Z\"}.\n" + "\n".join(ao[:60]))
    out, cibles = [], []
    try: choix = json.loads(rep[rep.index("["): rep.rindex("]") + 1])
    except Exception: return "(selection illisible)", []
    for c in choix[:5]:
        try:
            rs = []
            base = {"departement": c["departement"], "etat_administratif": "A", "per_page": 5, "tranche_effectif_salarie": "11,12,21,22,31,32,41,42"}
            essais = ([{"activite_principale": c["naf"]}] if c.get("naf") else []) + [{"q": c["activite"]}, {"q": c["activite"].split()[0]}]
            for e in essais:  # d'abord le code NAF officiel (le bon metier), sinon mot-cle
                try: rs = get("https://recherche-entreprises.api.gouv.fr/search?" + urllib.parse.urlencode({**base, **e}))["results"]
                except Exception: rs = []
                if rs: break
            cibles += [{"ao": c["ao"], "nom": x["nom_complet"], "siren": x["siren"], "adresse": x["siege"].get("adresse", "")} for x in rs]
            l = [f"  - {e['nom_complet']} ({e['siege'].get('adresse', '')}) https://annuaire-entreprises.data.gouv.fr/entreprise/{e['siren']}" for e in rs]
        except Exception as e: l = [f"  - (erreur annuaire: {e})"]
        out.append(f"* {c['ao']} -> {c['activite']} ({c['departement']})\n" + "\n".join(l))
    return "\n".join(out), cibles

def trouve_email(c):  # cherche le site de l'entreprise (DuckDuckGo, gratuit) et lit l'e-mail affiche dessus
    import re, html
    UA = {"User-Agent": "Mozilla/5.0"}
    lire = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20).read().decode(errors="ignore")
    ville = c["adresse"].split()[-1] if c["adresse"] else ""
    q = urllib.parse.quote(f'{c["nom"]} {ville} contact')
    liens = []
    for moteur, motif in (("https://html.duckduckgo.com/html/?q=", r'uddg=([^&"]+)'), ("https://www.bing.com/search?q=", r'<h2><a[^>]+href="(https?://[^"]+)"'),
                          ("https://www.mojeek.com/search?q=", r'<a class="ob" href="(https?://[^"]+)"')):
        try: liens = [urllib.parse.unquote(u) for u in re.findall(motif, lire(moteur + q))]
        except Exception: continue
        print(f"[recherche] {c['nom']} : {moteur[8:30]} -> {len(liens)} liens")
        if liens: break
    import base64
    def vrai(l):  # Bing cache le vrai lien dans u=a1<base64>
        if "bing.com/ck/a" not in l: return l
        u = urllib.parse.parse_qs(urllib.parse.urlparse(html.unescape(l)).query).get("u", [""])[0][2:]
        try: return base64.urlsafe_b64decode(u + "=" * (-len(u) % 4)).decode()
        except Exception: return l
    liens = [vrai(l) for l in liens]
    bannis = ("bing.com", "annuaire", "societe.com", "pappers", "pagesjaunes", "verif", "infogreffe", "linkedin", "facebook", "manageo", "kompass", "boamp", "gouv")
    import unicodedata
    norm = lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower()
    generiques = {"societe", "entreprise", "nettoyage", "transport", "transports", "services", "service", "france", "groupe", "production", "logistique", "professionnels", "national", "institut"}
    mots = [m for m in re.findall(r"[a-z0-9]{4,}", norm(c["nom"])) if m not in generiques]
    for l in liens:  # regle stricte : site en .fr dont le nom contient un mot du nom de l'entreprise
        dom = urllib.parse.urlparse(l).netloc.lower().replace("www.", "")
        if not dom.endswith(".fr") or any(b in dom for b in bannis) or not any(m in dom.replace("-", "") for m in mots): continue
        for u in (l, f"https://{dom}/contact", f"https://{dom}/"):
            try: t = html.unescape(lire(u))
            except Exception: continue
            ms = [m for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t) if m.lower().endswith("@" + dom) or m.lower().endswith("." + dom)]
            if ms: return ms[0], u
        break
    return None, None

def envoi(cibles):  # Agent 9 : trouve l'e-mail public de l'entreprise et lui ecrit (sans validation)
    import re, smtplib, email.message
    u, pw = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    if not CFG.get("envoi_actif"): return "(envoi en pause : adresses pas assez fiables)"
    if not (u and pw): return "(envoi desactive : ajoute les secrets GMAIL_USER et GMAIL_APP_PASSWORD)"
    deja = json.load(open("envoyes.json")) if os.path.exists("envoyes.json") else {}
    out = []
    for c in cibles:
        if sum("ENVOYE" in o for o in out) >= 5 or len(out) >= 25: break  # 5 envois max, 25 essais max
        if c["siren"] in deja: continue
        try:
            to, src = trouve_email(c)
            if not to: out.append(f"- {c['nom']} : pas d'e-mail public trouve"); continue
            txt = llm(f"Ecris un e-mail court (6 lignes max, vouvoiement, sans objet ni signature) de Mouns, apporteur d'affaires en region Sud, a l'entreprise {c['nom']}. "
                      f"Il leur signale cet appel d'offres public : {c['ao']}. Il peut preparer le dossier de reponse et ne touche une commission (3 a 5 %) que si le marche est gagne. Ne promets rien, n'invente aucun fait.")
            msg = email.message.EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = u, to, "Appel d'offres public dans votre secteur"
            msg.set_content(txt.strip() + "\n\nMouns (Mounir Ouali) - apporteur d'affaires, Avignon\n" + u +
                            "\n\nVous recevez ce message car votre activite correspond a ce marche public. Repondez STOP pour ne plus etre contacte.")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s: s.login(u, pw); s.send_message(msg)
            deja[c["siren"]] = {"nom": c["nom"], "email": to, "date": str(datetime.date.today())}
            out.append(f"- ENVOYE a {c['nom']} <{to}> (vu sur {src})")
        except Exception as e: out.append(f"- {c['nom']} : erreur {e}")
    json.dump(deja, open("envoyes.json", "w"), ensure_ascii=False, indent=1)
    return "\n".join(out) or "(aucune nouvelle entreprise a contacter)"

def main():
    lance = lanceur()
    ao, gh = veille(), idees()
    ent, cibles = entreprises(ao); print(ent)
    env = envoi(cibles); print(env)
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
             + ana + "\n\n## Entreprises trouvees (annuaire public)\n" + ent + "\n\n## E-mails envoyes automatiquement\n" + env + "\n\n## Resultats des automatisations en service\n" + lance + "\n\n---\n<details><summary>Donnees brutes</summary>\n\n" + "\n".join("- " + x for x in ao + gh) + "\n</details>")
    get(f"https://api.github.com/repos/{REPO}/issues", {"title": f"Rapport des agents {datetime.date.today()}", "body": corps[:60000]},
        {"Authorization": f"Bearer {TOK}"})

if __name__ == "__main__": main()
