"""Relevé des boutiques : prix en euros et stock de chaque lien d'achat (réseau requis).

Pourquoi cet outil existe : le 2026-12-08, **26 prix sur 70** ne correspondaient plus à la boutique
(prix relevés pendant une promotion, remontés depuis) et **10 liens** ouvraient une couleur épuisée —
dont l'ATK ZERO noire, alors que l'ATK ZERO sort dans 17 % des résultats. `tools/check_links.py` signale
les écarts de prix ; cet outil relève en plus le **stock**, pour chaque lien du catalogue et de
`data/versions.json`, puis, avec `--appliquer`, met les fichiers à jour selon les règles du propriétaire :

- le prix publié est le prix **en euros affiché par la boutique** (page France) pour la variante que le
  bouton d'achat ouvre. Jamais de conversion : une boutique qui n'affiche que des dollars est signalée
  « hors euros » et son prix reste celui du catalogue (revendeur français, ou prix converti « ≈ ») ;
- Attack Shark : le bouton ouvre attackshark.com (lien affilié), mais le prix en euros se lit sur
  attackshark.fr, la boutique France de la même enseigne (mêmes produits, mêmes variantes) ;
- variante épuisée : le lien passe à une **autre couleur en stock**, toutes les autres options identiques
  (même modèle, même taille), **au même prix** ;
- souris épuisée dans **toutes** ses couleurs : marquée `"en_stock": false` dans `data/mouse_db.json`,
  le bot ne la propose plus (règle du 2026-11-12 : pas de souris épuisée dans les résultats) ; rien
  n'est inventé à sa place, et le relevé suivant qui la trouve de retour en stock retire la marque.
  Dans `data/versions.json`, « dispo » suit le stock relevé.

Usage :
    python tools/releve_boutiques.py                     # rapport seulement : rien n'est écrit
    python tools/releve_boutiques.py --appliquer         # met à jour data/*.json (prix en euros, stock)
    python tools/releve_boutiques.py --csv rapport.csv   # écrit aussi le relevé ligne par ligne

Codes de sortie : 0 rien à changer · 1 au moins un écart (appliqué ou non) · 2 entrée invalide ou
réseau indisponible (aucune fiche n'a pu être ouverte).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import COMMERCIAL_LINKS_PATH, MOUSE_DB_PATH, VERSIONS_PATH  # noqa: E402

AGENT = "AzeMouse-releve-boutiques/1.0"
DELAI_PAR_DEFAUT = 20.0
# Le prix en euros se lit sur la boutique France de la même enseigne (mêmes identifiants de variantes).
HOTE_DU_PRIX = {"attackshark.com": "attackshark.fr", "www.attackshark.com": "attackshark.fr"}
NOM_DE_BOUTIQUE = {
    "www.atk.store": "la page France de la boutique ATK",
    "eu.pulsar.gg": "la boutique Pulsar EU",
    "attackshark.fr": "attackshark.fr (boutique officielle Attack Shark pour la France)",
}


class EntreeInvalide(ValueError):
    """Lien ou fiche inexploitable : on le dit, on ne devine rien."""


COULEUR = re.compile(r"colou?r|couleur|coloris", re.IGNORECASE)


@dataclass(frozen=True)
class Variante:
    ident: str
    titre: str
    prix: float
    devise: str
    dispo: bool
    # Valeurs de toutes les options SAUF la couleur (modèle, taille…) ; None si la fiche ne nomme
    # aucune option « Color » : on ne sait pas alors ce qu'est une « autre couleur », donc on ne remplace rien.
    hors_couleur: tuple[str, ...] | None = None


@dataclass
class Releve:
    """Ce que la boutique montre pour UN lien : la variante ouverte, et ce qu'il faut changer."""

    cle: str                       # identifiant de souris, ou « souris › version »
    lien: str
    hote_prix: str
    page_prix: str
    produit: str = ""
    ouverte: Variante | None = None
    remplacante: Variante | None = None   # autre couleur en stock, autres options identiques, même prix
    prix_publie: float | None = None
    dispo_publiee: bool | None = None
    probleme: str = ""                    # fiche injoignable, variante disparue…
    notes: list[str] = field(default_factory=list)

    @property
    def retenue(self) -> Variante | None:
        """La variante que le bouton ouvrira après mise à jour."""
        if self.ouverte is not None and not self.ouverte.dispo and self.remplacante is not None:
            return self.remplacante
        return self.ouverte

    @property
    def en_euros(self) -> bool:
        return self.retenue is not None and self.retenue.devise == "EUR"

    @property
    def epuisee(self) -> bool:
        return self.retenue is not None and not self.retenue.dispo

    @property
    def nouveau_prix(self) -> float | None:
        return self.retenue.prix if self.en_euros else None

    @property
    def prix_change(self) -> bool:
        return self.nouveau_prix is not None and (
            self.prix_publie is None or abs(self.nouveau_prix - self.prix_publie) >= 0.005)

    @property
    def lien_change(self) -> bool:
        return self.retenue is not None and self.ouverte is not None and self.retenue is not self.ouverte

    @property
    def ecart(self) -> bool:
        """Quelque chose à changer : une souris déjà marquée épuisée et toujours épuisée n'en est pas un."""
        if self.probleme or self.prix_change or self.lien_change:
            return True
        if self.retenue is None:
            return False
        if self.dispo_publiee is None:
            return self.epuisee
        return self.dispo_publiee != self.retenue.dispo


def telecharger_json(url: str, delai: float = DELAI_PAR_DEFAUT) -> dict:
    """Ouvre une fiche boutique (JSON public Shopify) ; rien n'est écrit, rien n'est modifié."""
    requete = Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    with urlopen(requete, timeout=delai) as reponse:  # noqa: S310 (URL construite à partir du dépôt)
        return json.loads(reponse.read().decode("utf-8"))


def decouper(lien: str) -> tuple[str, str, str, str | None]:
    """(hôte, préfixe de langue, handle, variante figée) d'une fiche produit Shopify."""
    parties = urlsplit(lien)
    if not parties.scheme.startswith("http") or not parties.netloc or "/products/" not in parties.path:
        raise EntreeInvalide(f"lien sans fiche produit « /products/ » : {lien!r}")
    avant, handle = parties.path.split("/products/", 1)
    handle = handle.strip("/")
    if not handle:
        raise EntreeInvalide(f"lien sans identifiant de produit : {lien!r}")
    return parties.netloc, avant.rstrip("/"), handle, parse_qs(parties.query).get("variant", [None])[0]


def avec_variante(lien: str, variante: str) -> str:
    """Le même lien, octet pour octet (affiliation et pays gardés), avec une autre variante."""
    if re.search(r"[?&]variant=\d+", lien):
        return re.sub(r"([?&])variant=\d+", rf"\g<1>variant={variante}", lien, count=1)
    return f"{lien}{'&' if urlsplit(lien).query else '?'}variant={variante}"


def lire_variantes(fiche_json: dict, fiche_js: dict) -> tuple[str, tuple[Variante, ...]]:
    """Prix et monnaie (fiche .json) croisés avec le stock et les options (fiche .js), variante par variante.

    Une « autre couleur » est une variante dont TOUTES les autres options sont identiques : la taille
    (Pulsar « Mini » / « Medium ») ou le modèle (ATK « ZERO » / « ZERO+ ») ne changent jamais.
    """
    produit = fiche_json.get("product")
    if not isinstance(produit, dict) or not isinstance(fiche_js, dict):
        raise EntreeInvalide("réponse sans produit (fiche changée de format ?)")
    noms = [o.get("name", "") if isinstance(o, dict) else str(o) for o in fiche_js.get("options") or []]
    couleur = next((i for i, nom in enumerate(noms) if COULEUR.search(nom or "")), None)
    details = {}
    for v in fiche_js.get("variants") or []:
        if not isinstance(v, dict):
            continue
        options = tuple(str(o) for o in v.get("options") or [])
        hors = None if couleur is None else tuple(o for i, o in enumerate(options) if i != couleur)
        details[str(v.get("id"))] = (bool(v.get("available")), hors)
    variantes = tuple(
        Variante(ident=str(v["id"]), titre=str(v.get("title", "?")), prix=float(v["price"]),
                 devise=str(v.get("price_currency") or "?"),
                 dispo=details.get(str(v["id"]), (False, None))[0],
                 hors_couleur=details.get(str(v["id"]), (False, None))[1])
        for v in produit.get("variants") or [] if isinstance(v, dict) and "id" in v and "price" in v
    )
    if not variantes:
        raise EntreeInvalide("fiche sans variante : dépubliée ?")
    return str(produit.get("title", "?")), variantes


def relever(cle: str, lien: str, prix_publie: float | None, dispo_publiee: bool | None,
            telecharger=telecharger_json, delai: float = DELAI_PAR_DEFAUT,
            cache: dict | None = None) -> Releve:
    hote, prefixe, handle, figee = decouper(lien)
    hote_prix = HOTE_DU_PRIX.get(hote, hote)
    page = f"https://{hote_prix}{prefixe}/products/{handle}"
    releve = Releve(cle=cle, lien=lien, hote_prix=hote_prix, page_prix=page,
                    prix_publie=prix_publie, dispo_publiee=dispo_publiee)
    cache = {} if cache is None else cache
    try:
        if page not in cache:
            cache[page] = lire_variantes(telecharger(f"{page}.json?country=FR", delai),
                                         telecharger(f"{page}.js?country=FR", delai))
        releve.produit, variantes = cache[page]
    except EntreeInvalide as exc:
        releve.probleme = str(exc)
        return releve
    except (URLError, HTTPError, OSError, ValueError, KeyError) as exc:
        releve.probleme = f"fiche inaccessible ({exc.__class__.__name__})"
        return releve
    if figee is not None:
        ouverte = next((v for v in variantes if v.ident == str(figee)), None)
        if ouverte is None:
            releve.probleme = f"variante {figee} absente de la fiche"
            return releve
    else:
        # Lien sans variante : la règle « à partir de » publie la moins chère EN STOCK.
        en_stock = [v for v in variantes if v.dispo] or list(variantes)
        ouverte = min(en_stock, key=lambda v: v.prix)
    releve.ouverte = ouverte
    if figee is not None and not ouverte.dispo:
        if ouverte.hors_couleur is not None:
            releve.remplacante = next((v for v in variantes if v.dispo and v.hors_couleur == ouverte.hors_couleur
                                       and abs(v.prix - ouverte.prix) < 0.005 and v.devise == ouverte.devise),
                                      None)
    return releve


def _euros(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.2f}".replace(".", ",") + " €"


def _chemins() -> tuple[Path, Path, Path]:
    """Les trois fichiers relevés, lus au moment de l'appel (un test peut les rediriger)."""
    return MOUSE_DB_PATH, COMMERCIAL_LINKS_PATH, VERSIONS_PATH


def releve_complet(telecharger=telecharger_json, delai: float = DELAI_PAR_DEFAUT,
                   chemins: tuple[Path, Path, Path] | None = None
                   ) -> tuple[list[Releve], list[Releve], dict, dict, list]:
    """Relève tous les liens : (catalogue, versions, liens, versions brutes, catalogue brut)."""
    chemin_db, chemin_liens, chemin_versions = chemins or _chemins()
    catalogue = json.loads(Path(chemin_db).read_text(encoding="utf-8"))
    liens = json.loads(Path(chemin_liens).read_text(encoding="utf-8"))
    versions = json.loads(Path(chemin_versions).read_text(encoding="utf-8"))
    prix = {m["id"]: m.get("price_eur") for m in catalogue}
    # « Disponible » publié d'une souris = sa marque « en_stock » (absente : proposée, donc en stock).
    stock = {m["id"]: m.get("en_stock", True) for m in catalogue}
    cache: dict = {}
    souris = [relever(k, v, prix.get(k), stock.get(k), telecharger, delai, cache)
              for k, v in sorted(liens.items()) if not k.startswith("_")]
    lignes_versions = []
    for ident, gamme in sorted(versions.items()):
        if ident.startswith("_"):
            continue
        for version in gamme.get("versions", []):
            lignes_versions.append(relever(f"{ident} › {version['nom']}", version["lien"],
                                           version.get("prix_eur"), version.get("dispo"),
                                           telecharger, delai, cache))
    return souris, lignes_versions, liens, versions, catalogue


def _note_de_prix(releve: Releve, ancienne_note: str, jour: str) -> str:
    variante = releve.retenue
    assert variante is not None
    boutique = NOM_DE_BOUTIQUE.get(releve.hote_prix, releve.hote_prix)
    if "variant=" in releve.lien:
        quelle = f"variante « {variante.titre} », celle que le bouton d'achat ouvre"
    else:
        # Lien sans variante figée : ne jamais prétendre savoir ce que la page ouvre (test du 2026-10-13).
        quelle = f"prix « à partir de » : variante la moins chère en stock, « {variante.titre} »"
    debut = (f"Prix EUR affiché le {jour} sur {boutique} : {_euros(variante.prix)} ({quelle}). "
             f"Relevé précédent : {_euros(releve.prix_publie)}.")
    if releve.lien_change:
        debut += (f" La couleur ouverte auparavant (« {releve.ouverte.titre} ») est épuisée : le bouton ouvre "
                  f"désormais une couleur en stock de la même version, au même prix.")
    return f"{debut} Historique des relevés : {ancienne_note}".strip()


def appliquer(souris: list[Releve], lignes_versions: list[Releve], liens: dict, versions: dict,
              catalogue: list, jour: str) -> list[str]:
    """Écrit les changements dans les structures (prix en euros, variantes en stock, « dispo »)."""
    journal: list[str] = []
    par_id = {m["id"]: m for m in catalogue}
    for r in souris:
        if r.probleme or r.retenue is None:
            continue
        mouse = par_id.get(r.cle)
        if r.lien_change:
            liens[r.cle] = avec_variante(r.lien, r.retenue.ident)
            journal.append(f"{r.cle} : lien vers « {r.retenue.titre} » (« {r.ouverte.titre} » épuisée)")
        if mouse is None:
            continue
        nom = f"{mouse.get('brand', '')} {mouse.get('model', '')}".strip()
        if r.prix_change or (r.lien_change and r.en_euros):
            # Le prix publié est celui que la boutique affiche pour la variante que le bouton ouvre — même
            # épuisée : si la souris revient, son prix est déjà celui de la boutique.
            page = f"{r.page_prix}?variant={r.retenue.ident}"
            mouse["price_note"] = _note_de_prix(r, mouse.get("price_note", ""), jour)
            mouse["price_eur"] = round(r.retenue.prix, 2)
            mouse["price_status"] = "verified"
            sources = mouse.setdefault("sources", [])
            existante = next((s for s in sources if s.get("url") == page and "price_eur" in s.get("fields", [])),
                             None)
            if existante is not None:
                existante["date_checked"] = jour
            else:
                sources.append({"label": f"Relevé des boutiques du {jour} — {nom} — {r.retenue.titre}",
                                "url": page, "fields": ["price_eur"], "date_checked": jour})
            journal.append(f"{r.cle} : {_euros(r.prix_publie)} -> {_euros(r.retenue.prix)}")
        elif r.lien_change:
            # Boutique hors euros : le prix publié ne change pas (revendeur français ou prix converti « ≈ »),
            # mais la variante ouverte par le bouton change : la note le dit, une source datée la nomme.
            mouse["price_note"] = (f"Le {jour}, la couleur ouverte par le bouton d'achat passe de « {r.ouverte.titre} » "
                                   f"(épuisée) à « {r.retenue.titre} » (en stock, même prix sur la boutique) ; le "
                                   f"prix publié ne change pas. {mouse.get('price_note', '')}").strip()
            mouse.setdefault("sources", []).append({
                "label": (f"Relevé des boutiques du {jour} — {nom} — {r.retenue.titre} "
                          f"(couleur en stock ouverte par le bouton d'achat)"),
                "url": f"{r.page_prix}?variant={r.retenue.ident}", "fields": ["price_note"], "date_checked": jour})
        if mouse.get("en_stock", True) == r.epuisee:
            # Épuisée dans toutes ses couleurs : plus proposée ; de retour en stock : proposée de nouveau.
            if r.epuisee:
                mouse["en_stock"] = False
                mouse["price_note"] = (f"Épuisée sur la boutique officielle le {jour} (« {r.retenue.titre} » et "
                                       f"toutes ses autres couleurs) : la souris n'est plus proposée tant qu'elle "
                                       f"n'est pas de retour en stock. {mouse.get('price_note', '')}").strip()
                journal.append(f"{r.cle} : épuisée, plus proposée")
            else:
                mouse.pop("en_stock", None)
                mouse["price_note"] = (f"De retour en stock le {jour} (« {r.retenue.titre} ») : de nouveau "
                                       f"proposée. {mouse.get('price_note', '')}").strip()
                journal.append(f"{r.cle} : de retour en stock, proposée de nouveau")
    par_cle = {r.cle: r for r in lignes_versions}
    for ident, gamme in versions.items():
        if ident.startswith("_"):
            continue
        change = False
        for version in gamme.get("versions", []):
            r = par_cle.get(f"{ident} › {version['nom']}")
            if r is None or r.probleme or r.retenue is None:
                continue
            if r.lien_change:
                version["lien"] = avec_variante(version["lien"], r.retenue.ident)
                change = True
            if r.en_euros and r.prix_change:
                version["prix_eur"] = round(r.retenue.prix, 2)
                change = True
            if version.get("dispo") != r.retenue.dispo:
                version["dispo"] = r.retenue.dispo
                change = True
        if change:
            gamme["releve"] = jour
            journal.append(f"{ident} : versions relevées le {jour}")
    return journal


def ecrire_json(chemin: Path, donnees) -> None:
    Path(chemin).write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ecrire_csv(chemin: Path, lignes: list[Releve], jour: str) -> None:
    with Path(chemin).open("w", encoding="utf-8", newline="") as fichier:
        sortie = csv.writer(fichier, delimiter=";")
        sortie.writerow(["date", "cle", "produit", "variante_ouverte", "dispo", "prix_boutique", "devise",
                         "prix_publie_avant", "variante_retenue", "probleme"])
        for r in lignes:
            o, v = r.ouverte, r.retenue
            sortie.writerow([jour, r.cle, r.produit, o.titre if o else "", "" if o is None else ("oui" if o.dispo else "non"),
                             "" if o is None else f"{o.prix:.2f}", o.devise if o else "",
                             "" if r.prix_publie is None else f"{r.prix_publie:.2f}",
                             v.titre if (v and v is not o) else "", r.probleme])


def rapporter(lignes: list[Releve]) -> None:
    largeur = max((len(r.cle) for r in lignes), default=8)
    for r in lignes:
        if not r.ecart:
            continue
        if r.probleme:
            etat = f"❌ {r.probleme}"
        else:
            o, v = r.ouverte, r.retenue
            morceaux = []
            if r.prix_change:
                morceaux.append(f"prix {_euros(r.prix_publie)} -> {_euros(v.prix)}")
            elif not r.en_euros:
                morceaux.append(f"hors euros ({v.prix:.2f} {v.devise})")
            if r.lien_change:
                morceaux.append(f"« {o.titre} » épuisée -> « {v.titre} »")
            elif r.epuisee:
                morceaux.append(f"ÉPUISÉE (« {v.titre} », aucune autre couleur en stock au même prix)")
            if r.dispo_publiee is not None and r.dispo_publiee != v.dispo:
                morceaux.append(f"dispo {r.dispo_publiee} -> {v.dispo}")
            etat = " · ".join(morceaux) or "écart"
        print(f"{r.cle:<{largeur}}  {etat}")


def main(argv: list[str] | None = None, telecharger=telecharger_json) -> int:
    analyseur = argparse.ArgumentParser(
        description="Relève le prix en euros et le stock de chaque lien d'achat (réseau requis).")
    analyseur.add_argument("--appliquer", action="store_true",
                           help="écrit les prix en euros, les variantes en stock et « dispo » dans data/")
    analyseur.add_argument("--csv", type=Path, default=None, help="écrit aussi le relevé dans ce fichier CSV")
    analyseur.add_argument("--delai", type=float, default=DELAI_PAR_DEFAUT, help="délai réseau en secondes")
    options = analyseur.parse_args(argv)
    if options.csv is not None and not options.csv.parent.is_dir():
        analyseur.error(f"dossier de destination introuvable : {options.csv.parent}")

    jour = date.today().isoformat()
    try:
        souris, lignes_versions, liens, versions, catalogue = releve_complet(telecharger, options.delai)
    except (OSError, ValueError, KeyError) as exc:
        analyseur.error(f"catalogue, liens ou versions illisibles : {exc}")
    tout = souris + lignes_versions
    if tout and all(r.probleme.startswith("fiche inaccessible") for r in tout):
        print("Aucune fiche n'a pu être ouverte : le relevé n'a pas eu lieu (réseau ou boutiques "
              "indisponibles).", file=sys.stderr)
        return 2
    rapporter(tout)
    ecarts = [r for r in tout if r.ecart]
    epuisees = sorted(r.cle for r in souris if r.epuisee)
    print(f"\n{len(souris)} lien(s) du catalogue et {len(lignes_versions)} version(s) relevés · "
          f"{len(ecarts)} écart(s)." + (f" Souris épuisées : {', '.join(epuisees)}." if epuisees else ""))
    if options.csv is not None:
        ecrire_csv(options.csv, tout, jour)
        print(f"Relevé écrit : {options.csv}")
    if options.appliquer:
        journal = appliquer(souris, lignes_versions, liens, versions, catalogue, jour)
        chemin_db, chemin_liens, chemin_versions = _chemins()
        ecrire_json(chemin_db, catalogue)
        ecrire_json(chemin_liens, liens)
        ecrire_json(chemin_versions, versions)
        print(f"{len(journal)} mise(s) à jour écrite(s) dans data/ :")
        for ligne in journal:
            print(f"  · {ligne}")
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main())
