"""Compteurs anonymes d'usage (`utils/compteurs.py`, 2026-12-08) et commande `!stats_finder`.

L'audit du 2026-12-08 n'a trouvé aucune mesure d'usage : impossible de savoir si le bot sert. Ce qui est
verrouillé ici :

- un test commencé et un résultat affiché ajoutent **1** au total du jour, et la souris en tête **1** ;
  un clic rejoué par Discord n'est pas recompté ;
- le fichier ne contient **aucun** identifiant de membre, aucune mesure, aucune réponse, aucune heure ;
- un fichier abîmé ou impossible à écrire n'empêche jamais un test ;
- `!stats_finder` est réservée à « Gérer le serveur » et ne publie que des totaux.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from discord.ext import commands

from cogs import finder_flow as flow
from cogs.mouse_finder import MouseFinderCog
from tests.test_privacy import choose_budget, run_start, walk_to_budget
from utils import compteurs
from utils.compteurs import COMMENCES, MATCH_IDEAL, RESULTATS, compter, resume, totaux
from utils.models import BudgetMode
from utils.session import SessionStore

JOUR = date(2026, 12, 8)


def test_un_evenement_ajoute_un_au_total_du_jour(tmp_path):
    chemin = tmp_path / "state" / "compteurs.json"
    compter(chemin, COMMENCES, jour=JOUR)
    compter(chemin, COMMENCES, jour=JOUR)
    compter(chemin, RESULTATS, "atk_zero", jour=JOUR)
    compter(chemin, RESULTATS, None, jour=JOUR)               # « aucun match classable » : pas de souris
    assert json.loads(chemin.read_text(encoding="utf-8")) == {
        "2026-12-08": {COMMENCES: 2, RESULTATS: 2, MATCH_IDEAL: {"atk_zero": 1}}}


def test_un_evenement_inconnu_est_refuse(tmp_path):
    with pytest.raises(ValueError):
        compter(tmp_path / "c.json", "clics")


def test_seuls_les_derniers_jours_sont_gardes(tmp_path):
    chemin = tmp_path / "compteurs.json"
    compter(chemin, COMMENCES, jour=JOUR - timedelta(days=compteurs.JOURS_GARDES))
    compter(chemin, COMMENCES, jour=JOUR - timedelta(days=compteurs.JOURS_GARDES - 1))
    compter(chemin, COMMENCES, jour=JOUR)
    assert sorted(json.loads(chemin.read_text(encoding="utf-8"))) == [
        (JOUR - timedelta(days=compteurs.JOURS_GARDES - 1)).isoformat(), JOUR.isoformat()]


@pytest.mark.parametrize("contenu", ["{abîmé", "[1, 2]", '{"pas-une-date": {"commences": 3}}',
                                     '{"2026-12-08": {"commences": true, "resultats": -4}}'])
def test_un_fichier_abime_repart_de_zero_sans_rien_bloquer(tmp_path, contenu):
    chemin = tmp_path / "compteurs.json"
    chemin.write_text(contenu, encoding="utf-8")
    compter(chemin, COMMENCES, jour=JOUR)
    assert json.loads(chemin.read_text(encoding="utf-8"))["2026-12-08"] == {COMMENCES: 1}


def test_un_disque_impossible_a_ecrire_n_empeche_jamais_un_test(tmp_path, caplog):
    dossier = tmp_path / "dossier"
    dossier.mkdir()
    compter(dossier, COMMENCES, jour=JOUR)        # le chemin est un dossier : écriture impossible, aucune erreur
    assert "Compteurs d'usage non enregistrés" in caplog.text
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dossier"], "fichier temporaire laissé derrière"


def test_les_totaux_et_le_resume_ne_comptent_que_la_periode(tmp_path):
    chemin = tmp_path / "compteurs.json"
    for decalage, souris in ((0, "atk_zero"), (1, "atk_zero"), (6, "vxe_r1"), (7, "pulsar_x2_v3_mini")):
        jour = JOUR - timedelta(days=decalage)
        compter(chemin, COMMENCES, jour=jour)
        compter(chemin, COMMENCES, jour=jour)
        compter(chemin, RESULTATS, souris, jour=jour)
    sept = totaux(chemin, 7, JOUR)
    assert (sept[COMMENCES], sept[RESULTATS]) == (6, 3)
    assert sept[MATCH_IDEAL] == {"atk_zero": 2, "vxe_r1": 1}
    texte = resume(chemin, {"atk_zero": "ATK ZERO"}, JOUR)
    assert "**7 derniers jours** : 6 test(s) commencé(s), 3 résultat(s) affiché(s) (50 % vont au bout)" in texte
    assert "**30 derniers jours** : 8 test(s) commencé(s), 4 résultat(s) affiché(s)" in texte
    assert "ATK ZERO (2), pulsar_x2_v3_mini (1), vxe_r1 (1)" in texte


def test_sans_aucun_compteur_le_resume_dit_zero(tmp_path):
    texte = resume(tmp_path / "absent.json", {}, JOUR)
    assert "0 test(s) commencé(s), 0 résultat(s) affiché(s)" in texte and "%" not in texte.split("\n")[1]


# ---------------------------------------------------------------------------
# Dans le parcours : un test = +1 commencé, +1 résultat, rien sur le membre
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_un_parcours_complet_compte_un_test_et_un_resultat_sans_rien_sur_le_membre():
    store = SessionStore(ttl_seconds=600)
    membre = 987654321012345678
    await walk_to_budget(store, membre, length="187", width="93")
    await choose_budget(store, membre, BudgetMode.QUALITE_PRIX)
    contenu = flow.COMPTEURS_PATH.read_text(encoding="utf-8")
    jour = json.loads(contenu)[date.today().isoformat()]
    assert jour[COMMENCES] == 1 and jour[RESULTATS] == 1
    assert sum(jour[MATCH_IDEAL].values()) == 1
    # Aucune donnée du membre : ni son identifiant, ni ses mesures, ni ses choix, ni une heure.
    for interdit in (str(membre), "187", "93", "palm", "moyenne", "qualite"):
        assert interdit not in contenu.lower(), interdit
    assert not re.search(r"\d{1,2}:\d{2}", contenu), "aucune heure"
    assert set(jour) <= {COMMENCES, RESULTATS, MATCH_IDEAL}


@pytest.mark.asyncio
async def test_un_clic_rejoue_apres_le_resultat_n_est_pas_recompte():
    store = SessionStore(ttl_seconds=600)
    await walk_to_budget(store, 7)
    await choose_budget(store, 7, BudgetMode.QUALITE_PRIX)
    await choose_budget(store, 7, BudgetMode.QUALITE_PRIX)     # Discord rejoue le même clic
    jour = json.loads(flow.COMPTEURS_PATH.read_text(encoding="utf-8"))[date.today().isoformat()]
    assert jour[RESULTATS] == 1


@pytest.mark.asyncio
async def test_le_bouton_de_depart_compte_un_test_commence():
    store = SessionStore(ttl_seconds=600)
    await run_start(store, 1)
    await run_start(store, 2)
    jour = json.loads(flow.COMPTEURS_PATH.read_text(encoding="utf-8"))[date.today().isoformat()]
    assert jour == {COMMENCES: 2}


# ---------------------------------------------------------------------------
# !stats_finder
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_stats_finder_publie_les_totaux_avec_les_noms_des_souris(tmp_path):
    chemin = tmp_path / "compteurs.json"
    compter(chemin, COMMENCES)
    compter(chemin, RESULTATS, "atk_zero")
    cog = MouseFinderCog(MagicMock(), state_path=tmp_path / "finder.json", compteurs_path=chemin)
    ctx = MagicMock()
    ctx.send = AsyncMock()
    await cog.stats_finder.callback(cog, ctx)
    texte = ctx.send.call_args.args[0]
    assert "1 test(s) commencé(s), 1 résultat(s) affiché(s) (100 % vont au bout)" in texte
    assert "ATK ZERO (1)" in texte
    assert not re.search(r"\d{15,}", texte), "aucun identifiant Discord dans le message"


def test_stats_finder_est_reservee_a_gerer_le_serveur():
    cog = MouseFinderCog(MagicMock(), state_path=Path("/tmp") / "jamais_ecrit.json")
    verifications = [getattr(check, "__qualname__", "") for check in cog.stats_finder.checks]
    assert any("has_permissions" in nom for nom in verifications)
    assert any("guild_only" in nom for nom in verifications)


@pytest.mark.asyncio
@pytest.mark.parametrize("erreur, attendu", [
    (commands.MissingPermissions(["manage_guild"]), "réservée aux membres ayant la permission"),
    (commands.NoPrivateMessage(), "doit être utilisée sur un serveur"),
    (commands.CommandError("panne"), "Erreur inattendue en lisant les compteurs"),
])
async def test_chaque_erreur_de_stats_finder_a_son_message(erreur, attendu):
    cog = MouseFinderCog(MagicMock(), state_path=Path("/tmp") / "jamais_ecrit.json")
    ctx = MagicMock()
    ctx.send = AsyncMock()
    await cog.stats_finder_error(ctx, erreur)
    assert attendu in ctx.send.call_args.args[0]
