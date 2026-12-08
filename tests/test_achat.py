"""Ligne d'achat sous chaque souris du résultat, et codes promo (`utils/achat.py`, 2026-12-08).

L'audit du 2026-12-08 a trouvé les boutons d'achat en bas du message, sous cinq grandes illustrations,
et les codes promo affichés nulle part. Ce qui est verrouillé ici :

- la ligne d'achat porte **le lien du bouton, octet pour octet** (affiliation, pays, variante) ;
- sans lien fourni, pas de ligne (jamais de lien inventé) ; un lien sans paramètre d'affiliation, ou qui
  casserait le texte Discord, n'est pas écrit ;
- un code n'est affiché que pour **sa** boutique, et seulement avec une remise réelle relevée ;
- dans le message, chaque souris écrite a sa ligne d'achat, et les boutons du bas sont exactement les
  souris écrites.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import recommendation_stats as rs  # noqa: E402  (outil du dépôt : la grille des profils)
from cogs import finder_flow as flow  # noqa: E402
from config import CODES_PROMO_PATH, COMMERCIAL_LINKS_PATH  # noqa: E402
from utils.achat import CodePromo, boutique, ligne_achat, load_codes, texte_visible  # noqa: E402
from utils.catalog import load_commercial_links  # noqa: E402
from utils.slots import result_slots  # noqa: E402

LIENS = load_commercial_links(COMMERCIAL_LINKS_PATH)
CODES = load_codes(CODES_PROMO_PATH)
BRUT = json.loads(Path(CODES_PROMO_PATH).read_text(encoding="utf-8"))


def test_les_codes_du_depot_sont_ceux_essayes_dans_un_panier_le_2026_12_08():
    """Trois codes avec une remise réelle ; Scyrox et LAMZU (0 %), Waizowl (refusé) ne s'affichent pas."""
    assert CODES == {
        "www.atk.store": CodePromo("AZE", "−5 %"),
        "shop.g-wolves.com": CodePromo("AZE", "−10 $"),
        "www.mchose.store": CodePromo("AZE", "−3 %"),
    }
    for hote in CODES:
        assert BRUT[hote]["verifie_le"] == "2026-12-08"
        assert "panier" in BRUT[hote]["source"] and "propriétaire" in BRUT[hote]["source"], hote
    for absent in ("scyrox.com", "lamzu.com", "waizowl.com", "attackshark.com", "eu.pulsar.gg"):
        assert absent not in CODES and absent in BRUT["_non_affiches"], absent


def test_chaque_code_vise_une_boutique_ou_le_bot_envoie_vraiment():
    hotes_des_liens = {lien.split("/")[2] for lien in LIENS.values()}
    assert set(CODES) <= hotes_des_liens


@pytest.mark.parametrize("entree", [
    {"code": "AZE", "remise": {"type": "pourcentage", "valeur": 0}},      # 0 % : rien à gagner, pas affiché
    {"code": "AZE"},                                                      # remise jamais relevée
    {"code": "AZE", "remise": {"type": "pourcentage", "valeur": 100}},    # remise absurde
    {"code": "AZE", "remise": {"type": "montant", "valeur": 10}},         # montant sans monnaie
    {"code": "AZE", "remise": {"type": "montant", "valeur": 10, "devise": "GBP"}},
    {"code": "A**Z", "remise": {"type": "pourcentage", "valeur": 5}},     # casserait le texte Discord
    {"code": "", "remise": {"type": "pourcentage", "valeur": 5}},
    "AZE",
])
def test_un_code_incomplet_ou_sans_remise_n_est_pas_affiche(tmp_path, entree):
    chemin = tmp_path / "codes.json"
    chemin.write_text(json.dumps({"www.atk.store": entree}), encoding="utf-8")
    assert load_codes(chemin) == {}


@pytest.mark.parametrize("contenu", [None, "{pas du json", "[1, 2]"])
def test_un_fichier_de_codes_absent_ou_illisible_ne_bloque_jamais_le_resultat(tmp_path, contenu):
    chemin = tmp_path / "codes.json"
    if contenu is not None:
        chemin.write_text(contenu, encoding="utf-8")
    assert load_codes(chemin) == {}


def test_la_ligne_d_achat_porte_le_lien_du_bouton_octet_pour_octet():
    for mouse_id, lien in LIENS.items():
        ligne = ligne_achat(lien, CODES)
        assert ligne.startswith(f"🛒 [Acheter sur {boutique(lien)}]({lien})"), mouse_id
        assert texte_visible(ligne).startswith(f"🛒 Acheter sur {boutique(lien)}"), mouse_id
        assert "http" not in texte_visible(ligne), mouse_id


def test_le_code_ne_s_affiche_que_pour_sa_boutique():
    assert ligne_achat(LIENS["atk_zero"], CODES).endswith(" · 🏷️ code promo **AZE** (−5 %)")
    assert ligne_achat(LIENS["vxe_r1"], CODES).endswith(" · 🏷️ code promo **AZE** (−5 %)")   # VXE : boutique ATK
    assert ligne_achat(LIENS["gwolves_vuk_medium"], CODES).endswith("(−10 $)")
    assert ligne_achat(LIENS["mchose_k7_ultra"], CODES).endswith("(−3 %)")
    for sans_code in ("pulsar_x2_v3_mini", "scyrox_v8", "lamzu_paro_aurora", "waizowl_cloud_3950",
                      "attackshark_x8_ultra"):
        assert "code promo" not in ligne_achat(LIENS[sans_code], CODES), sans_code


@pytest.mark.parametrize("lien", [
    None,
    "",
    "https://www.atk.store/en-fr/products/exemple?country=FR",              # boutique partenaire sans ?ref=
    "https://www.atk.store/en-fr/products/exemple(1)?country=FR&ref=aze",   # « ) » fermerait le lien masqué
    "https://www.atk.store/en-fr/products/exemple ?ref=aze",                # une espace n'est pas une URL
])
def test_sans_lien_utilisable_pas_de_ligne_d_achat(lien):
    assert ligne_achat(lien, CODES) == ""


def _sessions():
    """Une poignée de profils réels, dont le mode « Peu importe le prix » (deux lignes par souris)."""
    for grip, thenar, length, width, mode, budget in list(rs.profiles(fast=True))[::7]:
        yield rs.make_session(grip, thenar, length, width, mode, budget)


def test_chaque_souris_ecrite_a_sa_ligne_d_achat_et_les_boutons_suivent_le_texte():
    profils = 0
    for session in _sessions():
        selection = flow.compute_selection(session)
        principal = flow.results_embeds(session, selection, links=LIENS, codes=CODES)[0]
        texte = "\n".join(champ.value for champ in principal.fields)
        ecrites = [score for score in result_slots(selection) if score is not None]
        ecrites += flow._equal_block(selection, session.budget_mode, LIENS, CODES)[0]
        for score in ecrites:
            attendu = ligne_achat(LIENS.get(score.mouse.id), CODES)
            assert attendu and attendu in texte, score.mouse.id
        # Les boutons du bas : exactement les souris écrites, avec les mêmes adresses.
        vue = flow.ResultsView(ecrites, LIENS)
        assert [bouton.url for bouton in vue.children] == [LIENS[s.mouse.id] for s in ecrites]
        assert texte.count("🛒 [Acheter sur ") == len(ecrites)
        profils += 1
    assert profils >= 50


def test_sans_liens_le_resultat_reste_celui_d_avant():
    """Appelé sans liens (outils, anciens tests), le message ne contient aucune ligne d'achat inventée."""
    session = next(iter(_sessions()))
    selection = flow.compute_selection(session)
    assert "🛒" not in str(flow.results_embeds(session, selection)[0].to_dict())
