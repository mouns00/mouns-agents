import datetime
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def normaliser_texte(texte):
    """Supprime les accents et met en minuscules pour faciliter la recherche."""
    if not texte:
        return ""
    table = str.maketrans(
        "ÀÁÂÃÄÅàáâãäåÈÉÊËèéêëÌÍÎÏìíîïÒÓÔÕÖØòóôõöøÙÚÛÜùúûüÝýÿÇçÑñ",
        "AAAAAAaaaaaaEEEEeeeeIIIIiiiiOOOOOOooooooUUUUuuuuYyyCcNn",
    )
    return str(texte).translate(table).lower()


def detecter_departement(record_str):
    """Identifie si l'avis concerne le Vaucluse (84) ou les Bouches-du-Rhone (13)."""
    norm = normaliser_texte(record_str)
    dept_13 = bool(
        re.search(
            r"\b13\d{3}\b|\bbouches[- ]du[- ]rhone\b|\bmarseille\b|\baix[- ]en[- ]provence\b|\barles\b|\bistres\b|\bmartigues\b",
            norm,
        )
    )
    dept_84 = bool(
        re.search(
            r"\b84\d{3}\b|\bvaucluse\b|\bavignon\b|\borange\b|\bcarpentras\b|\bcavaillon\b|\bpertuis\b",
            norm,
        )
    )

    if dept_13 and dept_84:
        return "13 / 84"
    elif dept_13:
        return "13 (Bouches-du-Rhône)"
    elif dept_84:
        return "84 (Vaucluse)"
    return None


def detecter_secteur(texte):
    """Verifie si l'intitule ou le texte concerne le transport ou le nettoyage."""
    norm = normaliser_texte(texte)
    est_transport = bool(
        re.search(
            r"\btransport\b|\bvoyageur\b|\bchauffeur\b|\bnavette\b|\bvehicule\b|\bfret\b|\blogistique\b",
            norm,
        )
    )
    est_nettoyage = bool(
        re.search(
            r"\bnettoyage\b|\bproprete\b|\bentretien des locaux\b|\bbalayage\b|\blavage\b|\bvitre\b|\bhygiene\b",
            norm,
        )
    )

    categories = []
    if est_transport:
        categories.append("Transport")
    if est_nettoyage:
        categories.append("Nettoyage")
    return ", ".join(categories) if categories else None


def recuperer_avis():
    """Interroge l'API data.economie.gouv.fr pour extraire les avis recents."""
    base_url = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"

    # Recherche sur les termes transport et nettoyage, triee par parution recente
    params = {
        "limit": 100,
        "order_by": "dateparution desc",
        "where": 'search("transport") OR search("nettoyage") OR search("propreté")',
    }

    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    headers = {
        "User-Agent": "VeilleMarchesPublics/1.0 (Extraction Leads Transport-Nettoyage; +https://www.boamp.fr)",
        "Accept": "application/json",
    }

    req = urllib.request.Request(url, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status == 200:
                donnees = json.loads(response.read().decode("utf-8"))
                return donnees.get("results", [])
            else:
                print(f"[!] Erreur HTTP {response.status} lors de l'appel API.")
                return []
    except urllib.error.HTTPError as e:
        # Repli si la clause 'where' est rejetee par l'API
        try:
            url_fallback = f"{base_url}?limit=100&order_by=dateparution%20desc"
            req_fb = urllib.request.Request(url_fallback, headers=headers)
            with urllib.request.urlopen(req_fb, timeout=30) as fb_resp:
                donnees = json.loads(fb_resp.read().decode("utf-8"))
                return donnees.get("results", [])
        except Exception:
            print(f"[!] Erreur de requete HTTP : {e}")
            return []
    except urllib.error.URLError as e:
        print(f"[!] Erreur reseau : {e.reason}")
        return []
    except Exception as e:
        print(f"[!] Erreur inattendue : {e}")
        return []


def formater_champ(valeur, defaut="Non renseigne"):
    """Nettoie et raccourcit une chaine si necessaire."""
    if not valeur:
        return defaut
    texte = re.sub(r"\s+", " ", str(valeur)).strip()
    return texte if texte else defaut


def main():
    date_jour = datetime.date.today()
    # Periode de veille : aujourd'hui et les 2 jours precedents pour securiser les parutions
    date_limite = date_jour - datetime.timedelta(days=2)

    print("=" * 80)
    print(
        f"VEILLE MARCHES PUBLICS - VAUCLUSE (84) & BOUCHES-DU-RHONE (13)"
    )
    print(f"Date de session : {date_jour.strftime('%d/%m/%Y')}")
    print("Secteurs cibles : Transport / Nettoyage")
    print("=" * 80)

    resultats_bruts = recuperer_avis()
    if not resultats_bruts:
        print("Aucune donnee recue ou service temporairement indisponible.")
        return

    opportunites = []

    for item in resultats_bruts:
        # Extraction brute en chaine pour analyse transversale
        item_str = json.dumps(item, ensure_ascii=False)

        # 1. Filtre geographique strict (13 et 84)
        departement = detecter_departement(item_str)
        if not departement:
            continue

        # 2. Extraction des champs metadonnees
        date_parution_raw = (
            item.get("dateparution") or item.get("date_parution") or ""
        )
        date_parution_str = str(date_parution_raw)[:10]

        # Filtrage temporel : on verifie si la parution est recente
        try:
            parution_date = datetime.datetime.strptime(
                date_parution_str, "%Y-%m-%d"
            ).date()
            if parution_date < date_limite:
                continue
        except ValueError:
            # Si le format de date differe, on conserve pour eviter un faux negatif
            parution_date = date_jour

        # 3. Extraction intitule et acheteur
        objet = item.get("objet") or item.get("intitule") or ""
        donnees = item.get("donnees") or {}

        if not objet and isinstance(donnees, dict):
            objet = (
                donnees.get("objet")
                or donnees.get("description", {}).get("libelle")
                or ""
            )

        acheteur = item.get("nomacheteur") or ""
        if not acheteur and isinstance(donnees, dict):
            acheteur = (
                donnees.get("identite", {}).get("denomination")
                or donnees.get("acheteur", {}).get("nom")
                or ""
            )

        # 4. Filtre sectoriel (Transport / Nettoyage)
        texte_complet = f"{objet} {item_str}"
        secteur = detecter_secteur(texte_complet)
        if not secteur:
            continue

        # 5. Lien direct BOAMP
        idweb = item.get("idweb") or ""
        if not idweb and isinstance(donnees, dict):
            idweb = donnees.get("idweb") or ""

        if idweb:
            lien_boamp = f"https://www.boamp.fr/pages/avis/?q=idweb:{idweb}"
        else:
            url_ext = item.get("url_avis") or item.get("url")
            lien_boamp = (
                url_ext
                if url_ext
                else "Lien indisponible (consulter boamp.fr)"
            )

        opportunites.append(
            {
                "date": date_parution_str
                if date_parution_str
                else str(date_jour),
                "acheteur": formater_champ(acheteur, "Acheteur non precise"),
                "intitule": formater_champ(objet, "Objet non precise"),
                "departement": departement,
                "secteur": secteur,
                "lien": lien_boamp,
            }
        )

    # Affichage et restitution
    if not opportunites:
        print(
            "\nAucun appel d'offres detecte pour ces criteres sur les 48-72h ecoulees."
        )
        return

    print(
        f"\n{len(opportunites)} opportunite(s) detectee(s) (derniers avis publies) :\n"
    )

    contenu_fichier = []
    contenu_fichier.append(
        f"LEADS BOAMP - TRANSPORT & NETTOYAGE (13 & 84) - {date_jour}\n"
    )
    contenu_fichier.append("-" * 80 + "\n")

    for i, opp in enumerate(opportunites, 1):
        bloc = (
            f"[{i}] Date : {opp['date']} | Dept : {opp['departement']} | Secteur : {opp['secteur']}\n"
            f"    Acheteur : {opp['acheteur']}\n"
            f"    Marche   : {opp['intitule']}\n"
            f"    Lien     : {opp['lien']}\n"
        )
        print(bloc)
        contenu_fichier.append(bloc + "\n")

    # Sauvegarde locale dans le repertoire courant uniquement
    nom_fichier = f"leads_boamp_{date_jour.strftime('%Y%m%d')}.txt"
    try:
        with open(nom_fichier, "w", encoding="utf-8") as f:
            f.writelines(contenu_fichier)
        print(f"[OK] Rapport enregistre localement dans : ./{nom_fichier}")
    except OSError as e:
        print(f"[!] Erreur lors de l'ecriture du rapport local : {e}")


if __name__ == "__main__":
    main()
