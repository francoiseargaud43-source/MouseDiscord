"""Relevé des boutiques (`tools/releve_boutiques.py`) : prix en euros et stock, essayé hors réseau.

Le 2026-12-08, 26 prix sur 70 ne correspondaient plus à la boutique et dix liens ouvraient une couleur
épuisée — dont l'ATK ZERO noire, une des souris les plus recommandées. L'outil relève les deux et, avec
`--appliquer`, corrige les fichiers. Ce qui est verrouillé ici, avec une fausse boutique :

- une couleur épuisée n'est remplacée que par une **autre couleur** de la **même version** (même
  modèle, même taille), **en stock**, **au même prix** et dans la même monnaie — sinon rien ne change ;
- une boutique en dollars n'est **jamais convertie** ;
- une souris épuisée dans toutes ses couleurs n'est plus proposée (`"en_stock": false`), et l'est de
  nouveau dès qu'un relevé la retrouve en stock ;
- relancer l'outil sur des fichiers à jour ne change rien (code 0), et sans réseau il ne touche à rien
  (code 2).
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import releve_boutiques as rb  # noqa: E402  (après l'insertion du chemin)

ATK = "https://www.atk.store/en-fr/products/atk-zero"
PULSAR = "https://eu.pulsar.gg/products/zywoo-gen3"
LAMZU = "https://www.lamzu.com/products/maya-x"
VXE = "https://www.atk.store/en-fr/products/vxe-v3"


def _fiche(titre: str, noms_options: list[str], variantes: list[tuple]) -> tuple[dict, dict]:
    """(réponse `.json`, réponse `.js`) d'une fiche Shopify : variantes = (id, options, prix, devise, dispo)."""
    fiche_json = {"product": {"title": titre, "variants": [
        {"id": ident, "title": " / ".join(options), "price": f"{prix:.2f}", "price_currency": devise}
        for ident, options, prix, devise, _ in variantes]}}
    fiche_js = {"options": [{"name": nom} for nom in noms_options], "variants": [
        {"id": ident, "options": list(options), "available": dispo} for ident, options, _, _, dispo in variantes]}
    return fiche_json, fiche_js


def _boutique(fiches: dict[str, tuple[dict, dict]]):
    """Fausse boutique : répond aux deux formats de chaque fiche, refuse tout le reste."""
    def telecharger(url: str, delai: float = 20.0) -> dict:
        page, _, suite = url.partition("?")
        for base, (fiche_json, fiche_js) in fiches.items():
            if page == f"{base}.json":
                return fiche_json
            if page == f"{base}.js":
                return fiche_js
        raise OSError(f"fiche inconnue : {url}")
    return telecharger


ZERO = _fiche("ATK ZERO", ["Model", "Color"], [
    (1, ("ZERO", "Black"), 56.95, "EUR", False),
    (2, ("ZERO", "White"), 56.95, "EUR", True),
    (3, ("ZERO+", "Black"), 75.95, "EUR", True),
])


def test_une_couleur_epuisee_est_remplacee_par_une_autre_couleur_de_la_meme_version_au_meme_prix():
    """ZERO noire épuisée : la ZERO blanche (même version, même prix) — jamais la ZERO+ noire."""
    r = rb.relever("atk_zero", f"{ATK}?country=FR&ref=aze&variant=1", 48.31, True, _boutique({ATK: ZERO}))
    assert r.probleme == ""
    assert (r.ouverte.ident, r.retenue.ident) == ("1", "2")
    assert r.lien_change and r.prix_change and not r.epuisee
    assert r.nouveau_prix == pytest.approx(56.95)


def test_la_taille_ne_change_jamais_meme_si_la_couleur_existe_dans_une_autre_taille():
    """Pulsar « Yellow / Medium » épuisée : la « Yellow / Mini » en stock n'est PAS la même souris."""
    fiche = _fiche("ZywOo Gen.3", ["Color", "Size"], [
        (10, ("Yellow", "Medium"), 149.99, "EUR", False),
        (11, ("Yellow", "Mini"), 149.99, "EUR", True),
        (12, ("Black", "Medium"), 149.99, "EUR", False),
    ])
    r = rb.relever("zywoo", f"{PULSAR}?variant=10", 149.99, True, _boutique({PULSAR: fiche}))
    assert r.remplacante is None and r.retenue.ident == "10"
    assert r.epuisee and not r.lien_change


@pytest.mark.parametrize("autre", [
    (21, ("Black",), 59.95, "EUR", True),    # autre couleur, mais pas au même prix
    (21, ("Black",), 56.95, "USD", True),    # même nombre, autre monnaie
    (21, ("Black",), 56.95, "EUR", False),   # même prix, mais épuisée aussi
])
def test_sans_autre_couleur_en_stock_au_meme_prix_rien_n_est_remplace(autre):
    fiche = _fiche("Exemple", ["Color"], [(20, ("White",), 56.95, "EUR", False), autre])
    r = rb.relever("exemple", f"{ATK}?variant=20", 56.95, True, _boutique({ATK: fiche}))
    assert r.remplacante is None and r.epuisee


def test_une_fiche_sans_option_couleur_ne_fait_rien_remplacer():
    """Sans option « Color », personne ne sait ce qu'est « une autre couleur » : on ne devine pas."""
    fiche = _fiche("Exemple", ["Edition"], [(30, ("A",), 50.0, "EUR", False), (31, ("B",), 50.0, "EUR", True)])
    r = rb.relever("exemple", f"{ATK}?variant=30", 50.0, True, _boutique({ATK: fiche}))
    assert r.remplacante is None and r.epuisee


def test_un_lien_sans_variante_publie_la_moins_chere_en_stock():
    """Règle « à partir de » : la variante à 13,95 € est épuisée, le prix publié devient 15,95 €."""
    fiche = _fiche("VXE V3", ["Model", "Color"], [
        (40, ("V3", "Black"), 13.95, "EUR", False),
        (41, ("V3", "White"), 17.95, "EUR", True),
        (42, ("V3 SE", "Black"), 15.95, "EUR", True),
    ])
    r = rb.relever("vxe_v3", VXE, 13.95, True, _boutique({VXE: fiche}))
    assert r.ouverte.ident == "42" and r.nouveau_prix == pytest.approx(15.95)
    assert not r.lien_change, "un lien sans variante figée n'est jamais réécrit"


def test_une_boutique_en_dollars_n_est_jamais_convertie():
    fiche = _fiche("Maya X", ["Color"], [(50, ("Arctic-Blue",), 119.99, "USD", True)])
    r = rb.relever("lamzu", f"{LAMZU}?variant=50", 134.90, True, _boutique({LAMZU: fiche}))
    assert not r.en_euros and r.nouveau_prix is None and not r.prix_change and not r.ecart


def test_le_lien_reecrit_garde_l_affiliation_et_le_pays_octet_pour_octet():
    lien = f"{ATK}?country=FR&ref=aze&variant=1"
    assert rb.avec_variante(lien, "2") == f"{ATK}?country=FR&ref=aze&variant=2"
    assert rb.avec_variante(f"{ATK}?ref=aze", "7") == f"{ATK}?ref=aze&variant=7"
    assert rb.avec_variante(ATK, "7") == f"{ATK}?variant=7"


# ---------------------------------------------------------------------------
# De bout en bout : trois fichiers temporaires, `main` avec et sans --appliquer
# ---------------------------------------------------------------------------
def _depot(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    catalogue = [
        {"id": "atk_zero", "brand": "ATK", "model": "ZERO", "price_eur": 48.31, "price_note": "Ancienne note.",
         "sources": []},
        {"id": "pulsar_zywoo", "brand": "Pulsar", "model": "ZywOo", "price_eur": 149.99, "price_note": "",
         "sources": []},
        {"id": "lamzu_maya", "brand": "LAMZU", "model": "Maya X", "price_eur": 134.90,
         "price_note": "Prix Maxesport : LAMZU ne vend qu'en dollars.", "sources": []},
    ]
    liens = {"_doc": "clés _ : documentation", "atk_zero": f"{ATK}?country=FR&ref=aze&variant=1",
             "pulsar_zywoo": f"{PULSAR}?ref=AZE&variant=10", "lamzu_maya": f"{LAMZU}?bg_ref=x&variant=50"}
    versions = {"_doc": "documentation", "atk_zero": {"versions": [
        {"nom": "ZERO", "lien": f"{ATK}?country=FR&ref=aze&variant=1", "prix_eur": 48.31, "dispo": True},
        {"nom": "ZERO+", "lien": f"{ATK}?country=FR&ref=aze&variant=3", "prix_eur": 61.49, "dispo": True},
    ]}}
    chemins = (tmp_path / "mouse_db.json", tmp_path / "commercial_links.json", tmp_path / "versions.json")
    for chemin, donnees in zip(chemins, (catalogue, liens, versions)):
        rb.ecrire_json(chemin, donnees)
    monkeypatch.setattr(rb, "MOUSE_DB_PATH", chemins[0])
    monkeypatch.setattr(rb, "COMMERCIAL_LINKS_PATH", chemins[1])
    monkeypatch.setattr(rb, "VERSIONS_PATH", chemins[2])
    return chemins


def _fiches(zywoo_en_stock: bool = False) -> dict:
    return {
        ATK: ZERO,
        PULSAR: _fiche("ZywOo Gen.3", ["Color", "Size"], [
            (10, ("Yellow", "Medium"), 149.99, "EUR", zywoo_en_stock),
            (11, ("Yellow", "Mini"), 149.99, "EUR", True)]),
        LAMZU: _fiche("Maya X", ["Color"], [
            (50, ("Arctic-Blue",), 119.99, "USD", False), (51, ("Charcoal Black",), 119.99, "USD", True)]),
    }


def _lire(chemins) -> list:
    return [json.loads(c.read_text(encoding="utf-8")) for c in chemins]


def test_sans_appliquer_rien_n_est_ecrit(tmp_path, monkeypatch, capsys):
    chemins = _depot(tmp_path, monkeypatch)
    avant = [c.read_bytes() for c in chemins]
    assert rb.main([], telecharger=_boutique(_fiches())) == 1
    assert [c.read_bytes() for c in chemins] == avant
    assert "Souris épuisées : pulsar_zywoo" in capsys.readouterr().out


def test_appliquer_corrige_prix_couleurs_et_stock_puis_ne_change_plus_rien(tmp_path, monkeypatch):
    chemins = _depot(tmp_path, monkeypatch)
    jour = date.today().isoformat()
    assert rb.main(["--appliquer"], telecharger=_boutique(_fiches())) == 1
    catalogue, liens, versions = _lire(chemins)
    souris = {m["id"]: m for m in catalogue}

    # ZERO : couleur en stock au même prix, prix de la boutique, note datée, source qui nomme la variante.
    assert liens["atk_zero"] == f"{ATK}?country=FR&ref=aze&variant=2"
    zero = souris["atk_zero"]
    assert zero["price_eur"] == pytest.approx(56.95) and zero["price_status"] == "verified"
    assert zero["price_note"].startswith(f"Prix EUR affiché le {jour}") and "Ancienne note." in zero["price_note"]
    assert zero["sources"] == [{"label": f"Relevé des boutiques du {jour} — ATK ZERO — ZERO / White",
                                "url": f"{ATK}?variant=2", "fields": ["price_eur"], "date_checked": jour}]
    assert "en_stock" not in zero

    # ZywOo : épuisée dans sa taille, la Mini n'est pas une remplaçante → plus proposée, lien inchangé.
    assert liens["pulsar_zywoo"] == f"{PULSAR}?ref=AZE&variant=10"
    assert souris["pulsar_zywoo"]["en_stock"] is False
    assert souris["pulsar_zywoo"]["price_note"].startswith(f"Épuisée sur la boutique officielle le {jour}")

    # LAMZU : boutique en dollars → couleur en stock, mais le prix publié (revendeur FR) ne bouge pas.
    assert liens["lamzu_maya"] == f"{LAMZU}?bg_ref=x&variant=51"
    assert souris["lamzu_maya"]["price_eur"] == pytest.approx(134.90)
    assert "le prix publié ne change pas" in souris["lamzu_maya"]["price_note"]
    assert souris["lamzu_maya"]["sources"][0]["fields"] == ["price_note"]

    # Versions : lien, prix en euros et disponibilité de chaque version.
    zero_v, zero_plus = versions["atk_zero"]["versions"]
    assert zero_v["lien"].endswith("variant=2") and zero_v["prix_eur"] == pytest.approx(56.95) and zero_v["dispo"]
    assert zero_plus["prix_eur"] == pytest.approx(75.95) and versions["atk_zero"]["releve"] == jour
    assert liens["_doc"] == "clés _ : documentation" and versions["_doc"] == "documentation"

    # Relancé sur des fichiers à jour : plus aucun écart (la souris déjà marquée épuisée n'en est pas un).
    apres = [c.read_bytes() for c in chemins]
    assert rb.main(["--appliquer"], telecharger=_boutique(_fiches())) == 0
    assert [c.read_bytes() for c in chemins] == apres


def test_une_souris_de_retour_en_stock_est_proposee_de_nouveau(tmp_path, monkeypatch):
    chemins = _depot(tmp_path, monkeypatch)
    rb.main(["--appliquer"], telecharger=_boutique(_fiches(zywoo_en_stock=False)))
    assert rb.main(["--appliquer"], telecharger=_boutique(_fiches(zywoo_en_stock=True))) == 1
    zywoo = {m["id"]: m for m in _lire(chemins)[0]}["pulsar_zywoo"]
    assert "en_stock" not in zywoo
    assert zywoo["price_note"].startswith(f"De retour en stock le {date.today().isoformat()}")


def test_sans_reseau_le_releve_n_a_pas_lieu_et_rien_n_est_ecrit(tmp_path, monkeypatch, capsys):
    chemins = _depot(tmp_path, monkeypatch)
    avant = [c.read_bytes() for c in chemins]

    def bloque(url: str, delai: float = 20.0) -> dict:
        raise OSError("réseau injoignable")

    assert rb.main(["--appliquer"], telecharger=bloque) == 2
    assert [c.read_bytes() for c in chemins] == avant
    assert "le relevé n'a pas eu lieu" in capsys.readouterr().err


def test_le_csv_nomme_la_variante_ouverte_et_celle_que_le_bouton_ouvrira(tmp_path, monkeypatch):
    _depot(tmp_path, monkeypatch)
    sortie = tmp_path / "releve.csv"
    rb.main(["--csv", str(sortie)], telecharger=_boutique(_fiches()))
    lignes = sortie.read_text(encoding="utf-8").splitlines()
    assert lignes[0].startswith("date;cle;produit;variante_ouverte;dispo;prix_boutique;devise")
    zero = next(ligne for ligne in lignes if ";atk_zero;" in ligne)
    assert ";ZERO / Black;non;56.95;EUR;48.31;ZERO / White;" in zero
