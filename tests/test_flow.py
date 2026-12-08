"""Simulation du flux Discord (interactions factices) : étapes, erreurs de saisie, édition de message,
isolation des parcours et confidentialité (aucune publication dans le salon).
"""
from __future__ import annotations

import dataclasses

import logging
import re

import discord

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from cogs import finder_flow as flow
from utils import selection
from utils.models import THENAR_LABELS, BudgetMode, ClawVariant, Grip, Thenar
from utils.session import SessionStore
from utils.slots import PISTE_TITLE

ROOT = Path(__file__).resolve().parents[1]


def make_interaction(user_id: int = 99, store: SessionStore | None = None, has_message: bool = True):
    response = SimpleNamespace(
        send_message=AsyncMock(),
        edit_message=AsyncMock(),
        send_modal=AsyncMock(),
        is_done=MagicMock(return_value=False),
    )
    followup = SimpleNamespace(send=AsyncMock())
    client = SimpleNamespace(sessions=store if store is not None else SessionStore(ttl_seconds=600))
    message = SimpleNamespace(id=1) if has_message else None
    return SimpleNamespace(
        user=SimpleNamespace(id=user_id),
        response=response,
        followup=followup,
        client=client,
        message=message,
    )


def select_values(select, *values):
    select._values = list(values)  # discord.py lit _values en repli


def modal_with(modal, length=None, width=None):
    modal.length._value = length
    modal.width._value = width
    return modal


def modal_budget(value):
    modal = flow.BudgetModal()
    modal.price._value = value
    return modal


def fields_of(embed):
    return {f.name: f.value for f in embed.fields}


def embeds_of(inter):
    """Embeds envoyés/édités par une interaction (le résultat en compte deux)."""
    return inter.response.edit_message.call_args.kwargs["embeds"]


def main_embed_of(inter):
    return embeds_of(inter)[0]


def start_for(store: SessionStore, user_id: int = 99, grip=None, length=None, width=None,
              thenar=None, variant=None):
    s = store.start(user_id)
    s.grip, s.hand_length_mm, s.hand_width_mm, s.thenar = grip, length, width, thenar
    s.claw_variant = variant
    return s


# ---------------------------------------------------------------------------
# Accueil et étape 1
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_start_button_sends_ephemeral_step1_with_grip_select():
    inter = make_interaction()
    await flow.StartView().start.callback(inter)
    kwargs = inter.response.send_message.call_args.kwargs
    assert kwargs["ephemeral"] is True
    assert isinstance(kwargs["view"], flow.GripView)
    # Le dénominateur dépend de la prise choisie (3 étapes en Fingertip, 4 sinon) : « Étape 1 » sans total.
    assert kwargs["embed"].title.startswith("Étape 1")
    assert "prise" in kwargs["embed"].title.lower()
    session, status = inter.client.sessions.current(99)
    assert status == "ok" and session is not None and session.grip is None


@pytest.mark.asyncio
async def test_un_fichier_d_images_illisible_ne_bloque_pas_la_premiere_etape(monkeypatch, tmp_path):
    """C55 (2026-10-13) : `images.json` en octets non UTF-8 cassait le parcours dès le PREMIER message.

    Le chargeur d'images est appelé par chaque étape (bannière, illustrations) et ne prévoyait que le
    JSON invalide : `UnicodeDecodeError` remontait jusqu'au flux, le membre lisait « une erreur
    inattendue » et **ne pouvait pas démarrer le test**. Désormais : pas d'image, étape affichée.
    """
    images = tmp_path / "images.json"
    images.write_bytes(b'{"banner": "https://x.test/\xff\xfe.png"}')
    monkeypatch.setattr(flow, "IMAGES_CONFIG_PATH", images)
    inter = make_interaction()
    await flow.StartView().start.callback(inter)
    kwargs = inter.response.send_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.GripView)
    assert kwargs["embed"].title.startswith("Étape 1")


@pytest.mark.asyncio
async def test_grip_selection_edits_message_to_thenar_step():
    """En Palm : prise → thénar (étape 2/4). En Claw, la variante s'intercale (voir test dédié)."""
    store = SessionStore(ttl_seconds=600)
    s = store.start(99)
    inter = make_interaction(store=store)
    view = flow.GripView()
    select_values(view.children[0], "palm")
    await view.children[0].callback(inter)
    inter.response.edit_message.assert_awaited_once()
    assert store.get(s.session_id, 99).grip is Grip.PALM
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.ThenarView)
    assert "Étape 2/4" in kwargs["embed"].title


@pytest.mark.asyncio
async def test_claw_selection_asks_the_variant_before_the_thenar_step():
    """Claw : étape 2/5 = type de griffe (aucun effet sur le score), puis thénar 3/5."""
    store = SessionStore(ttl_seconds=600)
    s = store.start(99)
    inter = make_interaction(store=store)
    view = flow.GripView()
    select_values(view.children[0], "claw")
    await view.children[0].callback(inter)
    assert store.get(s.session_id, 99).grip is Grip.CLAW
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.ClawVariantView)
    assert "Étape 2/5" in kwargs["embed"].title
    options = [(o.label, o.value) for o in kwargs["view"].children[0].options]
    # Les libellés du menu sont ceux des pastilles de l'illustration, dans le même ordre (T16).
    assert options == [("Griffe relâchée", "relachee"), ("Griffe agressive", "aggressive"),
                       ("Griffe pince", "pincee")]

    suite = make_interaction(store=store)
    select = kwargs["view"].children[0]
    select_values(select, "relachee")
    await select.callback(suite)
    assert store.get(s.session_id, 99).claw_variant is ClawVariant.RELACHEE
    suivant = suite.response.edit_message.call_args.kwargs
    assert isinstance(suivant["view"], flow.ThenarView)
    assert "Étape 3/5" in suivant["embed"].title

    # Le récapitulatif des étapes suivantes porte le type de griffe, tel qu'il est écrit sur la photo.
    fin = make_interaction(store=store)
    select_thenar = suivant["view"].children[0]
    select_values(select_thenar, "moyenne")
    await select_thenar.callback(fin)
    assert "✋ **Griffe relâchée**" in fin.response.edit_message.call_args.kwargs["embed"].description


@pytest.mark.asyncio
async def test_thenar_selection_stores_value_and_moves_to_measures():
    """Parcours 4 étapes : le thénar est stocké puis l'étape mesures s'affiche."""
    store = SessionStore(ttl_seconds=600)
    s = start_for(store, grip=Grip.CLAW, variant=ClawVariant.RELACHEE)
    inter = make_interaction(store=store)
    view = flow.ThenarView()
    select_values(view.children[0], "moyenne")
    await view.children[0].callback(inter)
    assert store.get(s.session_id, 99).thenar is Thenar.MOYENNE
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.MeasureView)
    assert "Étape 4/5" in kwargs["embed"].title       # Claw : type de griffe (2/5) puis thénar (3/5)
    assert "Éminence thénar **moyenne**" in kwargs["embed"].description


@pytest.mark.asyncio
async def test_full_claw_walkthrough_follows_the_five_steps():
    """Claw : prise (1/5) → type de griffe (2/5) → thénar (3/5) → mesures (4/5) → budget (5/5) → résultat."""
    store = SessionStore(ttl_seconds=600)
    s = store.start(99)

    prise = make_interaction(store=store)
    view = flow.GripView()
    select_values(view.children[0], "claw")
    await view.children[0].callback(prise)
    assert "Étape 1" not in prise.response.edit_message.call_args.kwargs["embed"].title  # déjà passé

    variante = make_interaction(store=store)
    variante_view = flow.ClawVariantView()
    select_values(variante_view.children[0], "pincee")
    await variante_view.children[0].callback(variante)
    assert "Étape 2/5" in flow.claw_variant_step_embed().title
    assert "Étape 3/5" in variante.response.edit_message.call_args.kwargs["embed"].title

    thenar = make_interaction(store=store)
    thenar_view = flow.ThenarView()
    select_values(thenar_view.children[0], "petite")
    await thenar_view.children[0].callback(thenar)
    assert "Étape 4/5" in thenar.response.edit_message.call_args.kwargs["embed"].title

    mesures = make_interaction(store=store)
    await modal_with(flow.MeasureModal(), "180", "100").on_submit(mesures)
    assert "Étape 5/5" in mesures.response.edit_message.call_args.kwargs["embed"].title

    resultat = make_interaction(store=store)
    budget_view = flow.BudgetView()
    select_values(budget_view.children[0], BudgetMode.QUALITE_PRIX.value)
    await budget_view.children[0].callback(resultat)
    embeds = resultat.response.edit_message.call_args.kwargs["embeds"]
    # 2026-11-12 : les versions de la souris conseillée (data/versions.json) suivent la recommandation.
    assert [e.title for e in embeds] == [
        "🎯 Votre recommandation", "🧩 Plusieurs versions de la même souris", "🧭 Pourquoi ce choix ?",
        "📐 Vos repères de taille", "🖐️ Un arrière étroit pour votre thénar", "🦾 Griffe pince", "⛰️ La bosse et la forme",
        "🖱️ La hauteur des boutons",
    ]
    assert "✋ **Griffe pince**" in embeds[0].description            # le type de griffe apparaît en haut
    # La photo du type de griffe déclaré (bloc 6), puis la bosse qu'il appelle (bloc 7).
    assert "Griffe pince → bosse arrière, flancs peu bombés" in embeds[6].description
    # Parcours terminé : conservé quelques minutes pour un clic rejoué, plus jamais sur disque.
    assert store.get(s.session_id, 99).finished is True


def test_thenar_select_only_proposes_the_three_valid_sizes():
    view = flow.ThenarView()
    select = view.children[0]
    assert [(o.label, o.value) for o in select.options] == [
        ("Petite", "petite"), ("Moyenne", "moyenne"), ("Grande", "grande"),
    ]


def test_thenar_labels_are_french_and_mapped():
    assert [THENAR_LABELS[t] for t in Thenar] == ["Petite", "Moyenne", "Grande"]


@pytest.mark.asyncio
async def test_fingertip_skips_the_thenar_step_and_shortens_the_path():
    """Fingertip : l'arrière de la souris n'est pas utilisé → pas d'étape thénar (parcours 1 → 3 étapes)."""
    store = SessionStore(ttl_seconds=600)
    s = store.start(99)
    inter = make_interaction(store=store)
    view = flow.GripView()
    select_values(view.children[0], "fingertip")
    await view.children[0].callback(inter)
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.MeasureView), "on va directement à l'étape des mesures"
    assert "Étape 2/3" in kwargs["embed"].title
    session = store.get(s.session_id, 99)
    assert session.grip is Grip.FINGERTIP and session.thenar is None

    measures = make_interaction(store=store)
    await modal_with(flow.MeasureModal(), "190", "95").on_submit(measures)
    budget_title = measures.response.edit_message.call_args.kwargs["embed"].title
    assert "Étape 3/3" in budget_title


@pytest.mark.asyncio
async def test_fingertip_result_has_no_thenar_note_nor_rear_illustration(monkeypatch):
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.FINGERTIP, length=190.0, width=95.0)
    session.budget_mode = BudgetMode.ECONOMIQUE
    selection = flow.compute_selection(session)
    ideal, _, _ = flow.result_slots(selection)
    embeds = flow.results_embeds(session, selection)
    # Fingertip : ni thénar, ni arrière étroit, ni conseil de bosse (elle n'y travaille pas).
    assert [e.title for e in embeds] == ["🎯 Votre recommandation", "🧭 Pourquoi ce choix ?",
                                         "📐 Vos repères de taille", "🖱️ La hauteur des boutons"]
    assert not any("thénar" in (embed.to_dict().get("description") or "").lower() for embed in embeds)
    assert not any("Thénar" in field.name for embed in embeds for field in embed.fields)
    assert all("arriere_etroit" not in (embed.image.url or "") for embed in embeds)
    # Bosse ignorée en Fingertip → la seule illustration de conseil est celle des BOUTONS. Elle montre
    # toujours un niveau CONSEILLÉ pour la prise (« moyens à bas ») : celui de la souris retenue quand il
    # en fait partie, sinon le premier (« Boutons moyens »). Toutes les classes sont vérifiées : la souris
    # du scénario peut changer quand le catalogue gagne une valeur mesurée — c'est la règle d'affichage
    # qui est testée ici.
    attendues = {"High": "T03_boutons_moyens", "Low": "T02_boutons_bas", "Mid": "T03_boutons_moyens",
                 "Inconnu": "T03_boutons_moyens"}
    illustration = attendues.get(ideal.mouse.button_height)
    assert illustration is not None, f"{ideal.mouse.label} : classe {ideal.mouse.button_height!r} inattendue"
    # L'illustration est dans le message UNE seule fois, dans le bloc « La hauteur des boutons », sous
    # le texte qui l'explique : la recommandation, en tête, ne porte plus d'image (2026-11-11).
    images = [embed.image.url for embed in embeds if embed.image and embed.image.url]
    assert sum(illustration in url for url in images) == 1
    assert len(images) == len(set(images))
    assert embeds[0].image.url is None and embeds[1].image.url is None
    assert illustration in embeds[-1].image.url


def test_steps_total_follows_the_grip():
    """Palm 4 étapes, Claw 5 (la variante s'ajoute), Fingertip 3 (le thénar est sauté)."""
    assert flow._steps_total(Grip.PALM) == 4
    assert flow._steps_total(Grip.CLAW) == 5
    assert flow._steps_total(Grip.FINGERTIP) == 3


def test_une_etape_qui_n_existe_pas_pour_la_prise_le_dit():
    """Le thénar n'existe pas en Fingertip, la variante de Claw n'existe qu'en Claw.

    Un appel fautif doit lever une erreur **lisible** qui nomme la prise et l'étape : un ``KeyError``
    ne disait ni l'une ni l'autre (relevé le 2026-10-13 en relisant le code d'affichage).
    """
    assert flow._step_number("thenar", Grip.PALM) == 2
    assert flow._step_number("measure", Grip.FINGERTIP) == 2
    assert flow._step_number("claw_variant", Grip.CLAW) == 2
    with pytest.raises(ValueError, match="thenar.*Fingertip"):
        flow.thenar_step_embed(Grip.FINGERTIP)
    with pytest.raises(ValueError, match="claw_variant.*Palm"):
        flow._step_number("claw_variant", Grip.PALM)
    with pytest.raises(ValueError, match="inexistante"):
        flow._step_number("thenar", None)          # parcours sans prise : rien à numéroter


def etats_du_questionnaire(store: SessionStore) -> list:
    """Les huit états où le questionnaire affiche une étape : un par étape et par prise.

    Chacun est numéroté en commentaire (position / total de sa prise) : ces huit états servent à
    vérifier que la table des numéros, les titres affichés et les légendes d'aperçu disent la même
    chose (C41 et C43).
    """
    return [
        start_for(store, user_id=1, grip=Grip.PALM),                                  # thénar (2/4)
        start_for(store, user_id=2, grip=Grip.PALM, thenar=Thenar.MOYENNE),           # mesures (3/4)
        start_for(store, user_id=3, grip=Grip.PALM, thenar=Thenar.MOYENNE,
                  length=180.0, width=90.0),                                          # budget (4/4)
        start_for(store, user_id=4, grip=Grip.CLAW),                                  # variante (2/5)
        start_for(store, user_id=5, grip=Grip.CLAW, variant=ClawVariant.RELACHEE),    # thénar (3/5)
        start_for(store, user_id=6, grip=Grip.CLAW, variant=ClawVariant.RELACHEE,
                  thenar=Thenar.MOYENNE, length=180.0, width=90.0),                   # budget (5/5)
        start_for(store, user_id=7, grip=Grip.FINGERTIP),                             # mesures (2/3)
        start_for(store, user_id=8, grip=Grip.FINGERTIP, length=180.0, width=90.0),   # budget (3/3)
    ]


def test_chaque_etape_affichee_porte_le_numero_de_la_table():
    """Trouvé le 2026-10-13 en parcourant tous les états du parcours.

    ``step_kind()`` renvoyait « claw_variant » là où la table des numéros disait « variant » : toute
    numérotation de l'étape de variante levait donc un ``ValueError`` (personne ne l'appelait : le
    titre écrivait son numéro **en dur**, deuxième source de vérité). Ici, chaque état possible est
    traversé et les deux doivent dire la même chose : le numéro de la table existe, et il se retrouve
    dans le titre réellement affiché par ``step_for``.
    """
    store = SessionStore(ttl_seconds=600)
    for etat in etats_du_questionnaire(store):
        kind = flow.step_kind(etat)
        assert kind in flow.STEP_NUMBERS[etat.grip], f"{kind} n'a pas de numéro : la table a divergé"
        numero = flow._step_number(kind, etat)
        titre = flow.step_for(etat)[0].title
        assert f"Étape {numero}/{flow._steps_total(etat)}" in titre, f"{kind} : {titre!r}"


def test_le_total_des_etapes_se_lit_dans_la_meme_table_que_les_numeros(monkeypatch):
    """Trouvé le 2026-10-13 en relisant l'affichage des étapes (même famille que C41).

    Le total (« Étape n/N ») était écrit en clair — 3 en Fingertip, 5 en Claw, 4 sinon — à côté de la
    table des numéros : deux sources de vérité pour le même nombre, et la seconde était **silencieuse**
    (un total faux reste plausible : rien ne signale qu'une étape a été ajoutée ou retirée). Preuve par
    mutation : on ajoute une étape à la table, le total ET le titre réellement affiché suivent.
    """
    for grip, numeros in flow.STEP_NUMBERS.items():
        assert flow._steps_total(grip) == max(numeros.values()), grip
        assert numeros["grip"] == flow.GRIP_STEP_NUMBER, grip     # toutes les prises commencent en 1
    assert "Étape 1 — Votre prise" == flow.grip_step_embed().title  # étape 1 : pas de dénominateur

    monkeypatch.setitem(flow.STEP_NUMBERS[Grip.PALM], "etape_en_plus", 5)
    assert flow._steps_total(Grip.PALM) == 5                                  # le total suit la table…
    assert "Étape 2/5" in flow.thenar_step_embed(Grip.PALM).title              # …et le titre affiché aussi
    with pytest.raises(ValueError, match="aucune étape déclarée"):
        flow._steps_total(None)                        # au lieu d'un « /4 » inventé de toutes pièces


def test_les_legendes_d_apercu_suivent_le_titre_des_embeds():
    """Trouvé le 2026-10-13 dans l'aperçu livré ``docs/apercu_prix_libre.png`` : sa légende annonçait
    « Étape 5/5 — budget » au-dessus d'un embed titré « Étape 4/4 » (parcours Palm, budget en 4).

    Les légendes de ce fichier d'aperçu sont désormais dérivées de la même table que les titres :
    voici la garantie, sur les huit états du questionnaire.
    """
    from tools import render_preview                # import paresseux : cet outil a besoin de Pillow

    def numero(texte: str) -> str:
        """Numéro d'étape lu dans un titre ou une légende : « Étape 4/4 — … » → « Étape 4 »."""
        return texte.split("Étape ", 1)[1].split("/", 1)[0].split(" —", 1)[0].strip()

    store = SessionStore(ttl_seconds=600)
    claw = start_for(store, user_id=20, grip=Grip.CLAW, variant=ClawVariant.RELACHEE,
                     thenar=Thenar.MOYENNE, length=200.0, width=110.0)   # parcours complet : 5 étapes
    palm = start_for(store, user_id=21, grip=Grip.PALM, thenar=Thenar.MOYENNE,
                     length=180.0, width=90.0)                            # parcours Palm : 4 étapes
    palm.budget_mode = BudgetMode.PEU_IMPORTE_PRIX
    cartes_prix_libre = render_preview.etapes_du_prix_libre(palm, flow.compute_selection(palm))
    cartes = render_preview.etapes_du_parcours(claw) + cartes_prix_libre
    verifiees = 0
    for legende, embed, _, _ in cartes:
        if not embed.title.startswith("Étape "):        # cartes « Accueil » et « Résultat »
            continue
        verifiees += 1
        assert numero(legende) == numero(embed.title), f"{legende!r} vs {embed.title!r}"
    # 5 cartes d'étape pour le parcours Claw + 1 pour l'aperçu « prix libre » (Palm).
    assert verifiees == 6
    # Le cas exact du défaut : l'étape budget d'un parcours Palm est la 4/4, jamais la 5/5.
    assert f"Étape {flow._step_number('budget', palm)}/{flow._steps_total(palm)} — " == "Étape 4/4 — "
    legende_palm = cartes_prix_libre[0][0]
    assert legende_palm.startswith("Étape 4/4 — budget : 5 options"), legende_palm


def test_importer_l_outil_d_apercu_ne_change_rien_au_bot(monkeypatch):
    """Trouvé le 2026-10-13 en écrivant le test ci-dessus : importer ``tools/render_preview.py``
    branchait ses faux domaines d'images sur le module du bot. Le test « sans URL d'images » échouait
    alors selon l'ordre d'exécution — un outil qui se contente d'être importé ne doit rien changer.
    Le détournement est maintenant demandé explicitement (``images_locales()``, appelé par ``main``).
    """
    from tools import render_preview

    monkeypatch.setattr("config.IMAGES_BASE_URL", "")
    avant = flow.load_image_urls
    assert callable(render_preview.images_locales)         # l'outil expose la bascule...
    assert flow.load_image_urls is avant                   # ...mais l'import n'a rien rebranché
    assert flow.grip_step_embed().image.url is None        # et le bot reste sans image


@pytest.mark.asyncio
async def test_measure_button_opens_modal_without_new_message():
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, thenar=Thenar.MOYENNE)   # le parcours est à l'étape des mesures
    inter = make_interaction(store=store)
    await flow.MeasureView().open_measures.callback(inter)
    inter.response.send_modal.assert_awaited_once()
    inter.response.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_valid_measures_move_to_budget_step():
    store = SessionStore(ttl_seconds=600)
    s = start_for(store, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    await modal_with(flow.MeasureModal(), "180", "90").on_submit(inter)
    s = store.get(s.session_id, 99)
    assert (s.hand_length_mm, s.hand_width_mm) == (180.0, 90.0)
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.BudgetView)
    assert "Étape 4/4" in kwargs["embed"].title


@pytest.mark.asyncio
async def test_invalid_measures_show_error_and_keep_step():
    store = SessionStore(ttl_seconds=600)
    s = start_for(store, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    await modal_with(flow.MeasureModal(), "abc", "900").on_submit(inter)
    inter.response.edit_message.assert_not_awaited()
    inter.response.send_message.assert_awaited_once()
    msg = inter.response.send_message.call_args.args[0]
    assert "Saisie invalide" in msg and "Longueur" in msg and "Largeur" in msg
    assert inter.response.send_message.call_args.kwargs["ephemeral"] is True
    assert store.get(s.session_id, 99).hand_length_mm is None


# ---------------------------------------------------------------------------
# Résultats
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_standard_budget_shows_results_with_percentage_wording():
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.QUALITE_PRIX.value)
    await view.children[0].callback(inter)
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.ResultsView)
    # Aucun bouton interactif : seuls des liens d'achat, ou le rappel désactivé « Liens à venir ».
    assert all(getattr(c, "url", None) or getattr(c, "disabled", False) for c in kwargs["view"].children)
    # La recommandation (courte) puis les blocs d'explication, plus bas : ici Palm **thénar moyen**, donc
    # cinq blocs — pourquoi ce choix, repères, arrière étroit (le conseil de la référence pour Petite ET
    # Moyenne, depuis la décision du 2026-10-14), bosse et hauteur des boutons. Depuis le 2026-11-12, le
    # bloc des versions s'y ajoute juste sous la recommandation : le Phantom et la Pulsar JV-X (arrivée
    # le 2026-11-12, à égalité avec lui) n'ont qu'une version, mais la troisième place en a deux : la
    # Z1 V2 jusqu'au 2026-12-08, l'A9 Mini depuis le relevé des boutiques (Z1 V2 passée de 52,71 à 75,95 €).
    assert len(kwargs["embeds"]) == 7
    main, versions, guide = kwargs["embeds"][0], kwargs["embeds"][1], kwargs["embeds"][2]
    assert versions.title == "🧩 Plusieurs versions de la même souris"
    assert [f.name for f in versions.fields] == ["ATK A9 Mini"]
    fields = fields_of(main)
    ideal = next(v for k, v in fields.items() if "match idéal" in k)
    alt = next(v for k, v in fields.items() if "alternative" in k)
    # 18e passe (2026-10-12) : la prise publiée par ATK pour le Phantom Ultimate a été relevée sur la
    # fiche officielle, il n'est donc plus « en attente » et passe en tête du profil Palm 180 × 90 en
    # Qualité/Prix (35/40, 88 %, 91,95 €) ; l'alternative est une AUTRE coque trouvée dans
    # l'élargissement de la fenêtre. Depuis le 2026-11-12 c'est la Pulsar JV-X (35/40, 88 %, 149,99 €),
    # autre coque à égalité de points ; en troisième place (75 %), l'ATK A9 Mini depuis le 2026-12-08.
    assert "ATK Phantom Ultimate" in ideal
    assert "93,95 €" in ideal and "**88 %**" in ideal   # nom · poids · prix · pourcentage · forme (prix du 2026-12-08)
    assert "Score" not in ideal and "Confiance" not in ideal and "pts" not in ideal
    assert "**88 %**" in alt                            # l'alternative porte aussi son pourcentage
    assert "Pulsar JV-X" in alt
    assert guide.title == "🧭 Pourquoi ce choix ?"
    guide_text = (guide.description or "") + " ".join(f.value for f in guide.fields)
    assert "35/40" in guide_text and "maximum théorique" in guide_text   # le score s'explique ici
    # La donnée manquante est annoncée en clair, dans le bloc bas (jamais en haut du message).
    assert "Hauteur des boutons non documentée" in guide_text
    assert "Le rôle de votre gamme" in " ".join(f.name for f in guide.fields)
    # La souris choisie est décrite en clair dans le même bloc.
    assert any(f.name.startswith("🔎 ATK Phantom Ultimate") and "en clair" in f.name for f in guide.fields)
    assert "Confiance" not in " ".join(str(e.to_dict()) for e in kwargs["embeds"])
    assert "ni une probabilité" in kwargs["embeds"][-1].footer.text


@pytest.mark.asyncio
async def test_un_fichier_de_liens_casse_ne_prive_pas_le_membre_de_son_resultat(monkeypatch, tmp_path):
    """C54 (2026-10-13) : un `commercial_links.json` tronqué faisait échouer le résultat ENTIER.

    Le chargeur lève alors `JSONDecodeError`, et il est appelé APRÈS le calcul, hors de la garde
    « catalogue illisible » : le membre lisait « une erreur inattendue », et « refaites l'action » ne
    pouvait pas aboutir tant que le fichier restait cassé. Désormais une lecture impossible est traitée
    comme un fichier absent : les souris s'affichent, les boutons d'achat cèdent la place au rappel
    « Liens à venir ».
    """
    liens = tmp_path / "commercial_links.json"
    liens.write_text('{"atk_a9_ultimate": "https://www.atk.store/x"', encoding="utf-8")
    monkeypatch.setattr(flow, "COMMERCIAL_LINKS_PATH", liens)
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.QUALITE_PRIX.value)
    await view.children[0].callback(inter)
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.ResultsView)
    assert len(kwargs["embeds"]) == 7                       # le résultat, entier (thénar moyen, versions comprises)
    ideal = next(v for k, v in fields_of(kwargs["embeds"][0]).items() if "match idéal" in k)
    assert "ATK Phantom Ultimate" in ideal                  # la recommandation est bien là
    placeholders = [c for c in kwargs["view"].children if getattr(c, "disabled", False)]
    assert len(placeholders) == 1 and placeholders[0].label == "Liens à venir"
    assert not any(getattr(c, "url", None) for c in kwargs["view"].children)


@pytest.mark.asyncio
async def test_result_never_mentions_the_excluded_mice():
    """Demande du propriétaire (2026-10-11) : l'utilisateur ne voit plus les souris écartées."""
    store = SessionStore(ttl_seconds=600)
    s = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    s.budget_mode = BudgetMode.HAUT_DE_GAMME
    text = " ".join(str(e.to_dict()) for e in flow.results_embeds(s, flow.compute_selection(s)))
    assert "écart" not in text and "Non classées" not in text
    assert "matrice_profils" not in text and "docs/" not in text
    assert "Confiance" not in text and "confiance" not in text
    # Les écartées du profil sont testées nommément (le Phantom, écarté jusqu'au 2026-10-12 faute de
    # prise publiée, est désormais le gagnant : il ne peut plus servir de sentinelle).
    assert "Scyrox V8" not in text and "F1 V3 Ultimate+" not in text and "Xlite v4 Large" not in text



def test_result_sections_follow_the_reference_tool_order():
    """Recommandation, pourquoi ce choix, puis repères de taille, arrière étroit, bosse et boutons.

    Les blocs de conseil suivent l'ordre de la référence : le bloc « arrière étroit » vient juste après
    les repères, comme la section « Rear Design » de l'outil d'origine (qui la place entre la taille et
    la bosse) ; pour le thénar moyen de ce scénario il est là depuis la décision du 2026-10-14.
    Le bloc « Pourquoi ce choix ? » est le deuxième depuis le 2026-11-11 : il ne parle que de la souris
    retenue et ne porte aucune image, ce qui laisse le dessin des repères juste sous les deux cotes.
    """
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    assert [e.title for e in embeds] == [
        "🎯 Votre recommandation",
        "🧭 Pourquoi ce choix ?",
        "📐 Vos repères de taille",
        "🖐️ Un arrière étroit pour votre thénar",
        "⛰️ La bosse et la forme",
        "🖱️ La hauteur des boutons",
    ]
    assert all("Score" not in f.value and "Confiance" not in f.value for f in embeds[0].fields)
    guide = embeds[1]
    assert "/40" in (guide.description or "")
    names = [f.name for f in guide.fields]
    assert names[0].startswith("🔎 ") and names[0].endswith(" en clair")
    assert names[1] == "🎚️ Le rôle de votre gamme"
    # Le bloc des repères ne porte plus que les deux cotes : son dessin les suit directement.
    assert embeds[2].fields == [] and "/40" not in embeds[2].description



def test_result_guides_describe_the_grip_and_show_the_matching_illustrations(monkeypatch):
    """Chaque bloc de conseil porte l'illustration de SA consigne, et le texte emploie le mot du dessin."""
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")
    titles = lambda embeds: [e.title for e in embeds]
    image = lambda embed: embed.image.url.split("/")[-1].removesuffix(".png")

    def embeds_for(grip, thenar=None, variant=None):
        """Résultat pour une prise donnée (le type de griffe peut être précisé)."""
        store = SessionStore(ttl_seconds=600)
        session = start_for(store, grip=grip, length=180.0, width=90.0, thenar=thenar)
        session.claw_variant = variant
        session.budget_mode = BudgetMode.QUALITE_PRIX
        selection = flow.compute_selection(session)
        return flow.results_embeds(session, selection)

    palm = embeds_for(Grip.PALM, thenar=Thenar.PETITE)
    assert palm[0].image.url is None and palm[1].image.url is None   # la recommandation et son « pourquoi »
    assert "T12_souris_longueur_largeur" in image(palm[2])  # le dessin des cotes, juste sous les cotes
    assert "T13_arriere_etroit" in image(palm[3])          # arrière étroit, juste après les repères
    assert "T14_bosse_centrale" in image(palm[4])          # une bosse conseillée en paume
    assert "T01_boutons_hauts" in image(palm[5])           # les boutons conseillés en paume
    assert "Paume → bosse centrale ou avant" in palm[4].description
    assert "Paume → boutons hauts" in palm[5].description
    assert "**Forme**" in palm[4].description              # la forme de coque est conseillée ici aussi

    # Griffe avec un type déclaré : sa photo d'abord, puis la bosse QU'IL APPELLE (dessin compris).
    claw = embeds_for(Grip.CLAW, variant=ClawVariant.AGGRESSIVE)
    assert titles(claw) == ["🎯 Votre recommandation", "🧭 Pourquoi ce choix ?", "📐 Vos repères de taille",
                            "🦾 Griffe agressive", "⛰️ La bosse et la forme",
                            "🖱️ La hauteur des boutons"]
    assert "T05_griffe_agressive" in image(claw[3])        # la photo du type de griffe déclaré
    assert "T14_bosse_centrale" in image(claw[4])          # « bosse centrale » : le dessin dit le même mot
    assert "T02_boutons_bas" in image(claw[5])
    assert "Griffe agressive → bosse centrale marquée" in claw[4].description
    # Le type de griffe ne change pas le score : le bloc rappelle le conseil que le score retient.
    assert ("Ce conseil précise celui de la prise en griffe (bosse centrale ou arrière), "
            "le seul qui compte dans le score.") in claw[4].description
    assert "Griffe → boutons bas" in claw[5].description
    for variant, libelle in ((ClawVariant.RELACHEE, "Griffe relâchée"), (ClawVariant.PINCEE, "Griffe pince")):
        blocs = embeds_for(Grip.CLAW, variant=variant)
        assert blocs[3].title == f"🦾 {libelle}"
        assert f"{libelle} → bosse arrière" in blocs[4].description
        assert "T07_bosse_arriere" in image(blocs[4])

    # Sans type de griffe (parcours ouvert avant l'ajout de l'étape) : le conseil général, puis les
    # trois types sur UNE image, celle de l'étape (T16), dans l'ordre des trois lignes.
    legacy = embeds_for(Grip.CLAW)
    assert titles(legacy)[3:5] == ["⛰️ La bosse et la forme", "🦾 Les trois types de griffe"]
    assert "Griffe → bosse centrale ou arrière" in legacy[3].description
    assert "le seul qui compte dans le score" not in legacy[3].description   # rien à préciser sans type
    assert "T16_griffe_relachee_agressive_pince" in image(legacy[4])
    lignes = legacy[4].description
    assert lignes.index("Griffe relâchée") < lignes.index("Griffe agressive") < lignes.index("Griffe pince")

    fingertip = embeds_for(Grip.FINGERTIP)
    assert titles(fingertip) == ["🎯 Votre recommandation", "🧭 Pourquoi ce choix ?",
                                 "📐 Vos repères de taille", "🖱️ La hauteur des boutons"]
    assert image(fingertip[3]) in ("T03_boutons_moyens", "T02_boutons_bas")   # un niveau conseillé
    assert "Bout des doigts → boutons moyens à bas" in fingertip[3].description


@pytest.mark.asyncio
async def test_results_discard_session_after_display():
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.ECONOMIQUE.value)
    await view.children[0].callback(inter)
    # Minimisation : parcours terminé → ses réponses quittent le fichier d'état tout de suite.
    assert store.get(session.session_id, 99).finished is True


@pytest.mark.asyncio
async def test_custom_budget_opens_modal_from_select():
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.CUSTOM.value)
    await view.children[0].callback(inter)
    inter.response.send_modal.assert_awaited_once()
    inter.response.edit_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_custom_budget_invalid_then_valid():
    store = SessionStore(ttl_seconds=600)
    s = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)

    bad = make_interaction(store=store)
    await modal_budget("trois").on_submit(bad)
    bad.response.edit_message.assert_not_awaited()
    assert "Saisie invalide" in bad.response.send_message.call_args.args[0]

    good = make_interaction(store=store)
    await modal_budget("50").on_submit(good)
    embeds = good.response.edit_message.call_args.kwargs["embeds"]
    # Le mode choisit la tête de son classement ; on vérifie la mise en forme, pas une marque figée.
    assert "**" in fields_of(embeds[0])["🥇 Le match idéal"]
    assert "Confiance" not in " ".join(str(e.to_dict()) for e in embeds)
    assert store.get(s.session_id, 99).finished is True   # parcours terminé après résultat


# ---------------------------------------------------------------------------
# Confidentialité et isolation des parcours
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_old_message_never_breaks_a_running_parcours():
    """Panne corrigée le 2026-10-12 : un ancien message ne casse plus le parcours en cours.

    Avant, un clic dans le message d'une relance précédente répondait « ce parcours n'est plus
    actif » et le membre devait tout recommencer à zéro. Maintenant, l'action porte sur le parcours
    vivant du membre : le questionnaire se réaffiche au bon endroit, sans rien casser.
    """
    store = SessionStore(ttl_seconds=600)
    store.start(99)                    # premier envoi (son message reste affiché chez le membre)
    running = store.start(99)          # relance : c'est ce parcours qui est vivant
    inter = make_interaction(store=store)
    stale = flow.GripView()            # identifiant de composant identique dans les deux messages
    select_values(stale.children[0], "claw")
    await stale.children[0].callback(inter)
    assert store.get(running.session_id, 99).grip is Grip.CLAW     # le parcours vivant avance
    assert inter.response.send_message.call_args is None           # aucun message d'échec
    kwargs = inter.response.edit_message.call_args.kwargs
    assert isinstance(kwargs["view"], flow.ClawVariantView)        # étape cohérente : la variante


@pytest.mark.asyncio
async def test_intruder_acts_only_on_his_own_parcours():
    """Aucun composant ne peut atteindre le parcours d'un autre membre.

    Le rattachement se fait par l'identifiant Discord de celui qui clique : l'intrus n'a pas de
    parcours, il reçoit le message de reprise, et le parcours de la victime reste intact.
    """
    store = SessionStore(ttl_seconds=600)
    victim = start_for(store, user_id=1, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    intruder = make_interaction(user_id=2, store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.HAUT_DE_GAMME.value)
    await view.children[0].callback(intruder)
    intruder.response.edit_message.assert_not_awaited()
    msg = intruder.response.send_message.call_args.args[0]
    assert "a expiré" in msg
    assert isinstance(intruder.response.send_message.call_args.kwargs["view"], flow.StartView)
    assert store.get(victim.session_id, 1).budget_mode is None      # parcours de la victime intact
    assert store.get(victim.session_id, 1).finished is False


@pytest.mark.asyncio
async def test_intruder_cannot_open_the_measures_of_someone_else():
    store = SessionStore(ttl_seconds=600)
    victim = start_for(store, user_id=1, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    intruder = make_interaction(user_id=2, store=store)
    await flow.MeasureView().open_measures.callback(intruder)
    intruder.response.send_modal.assert_not_awaited()

    intruder2 = make_interaction(user_id=2, store=store)
    await modal_with(flow.MeasureModal(), "180", "90").on_submit(intruder2)
    intruder2.response.edit_message.assert_not_awaited()
    assert store.get(victim.session_id, 1).hand_length_mm is None


def test_result_view_has_no_interactive_button_only_purchase_links():
    """Le résultat ne porte plus « Fermer » / « Refaire » / « Détails » (retirés le 2026-10-11).

    Restent les liens d'achat — des composants gérés par Discord, qui fonctionnent même si le bot
    redémarre — ou, faute de lien, le rappel désactivé « Liens à venir ». Aucun bouton du résultat
    ne peut donc rester muet.
    """
    from config import MOUSE_DB_PATH
    from utils.catalog import load_catalog

    mouse = load_catalog(MOUSE_DB_PATH)[0]
    linked = flow.ResultsView([SimpleNamespace(mouse=mouse)], {mouse.id: "https://shop.test/x"})
    assert [c.label for c in linked.children] == [f"Acheter {mouse.label}"[:80]]
    assert all(getattr(c, "url", None) for c in linked.children)
    assert linked.timeout is None

    empty = flow.ResultsView([SimpleNamespace(mouse=mouse)], {})
    assert [c.label for c in empty.children] == ["Liens à venir"]
    assert empty.children[0].disabled is True
    assert all(getattr(c, "custom_id", None) is None or c.disabled for c in empty.children)


@pytest.mark.asyncio
async def test_expired_session_informs_user_privately():
    inter = make_interaction(store=SessionStore(ttl_seconds=600))
    view = flow.GripView()
    select_values(view.children[0], "palm")
    await view.children[0].callback(inter)
    inter.response.edit_message.assert_not_awaited()
    assert "expiré" in inter.response.send_message.call_args.args[0]
    assert inter.response.send_message.call_args.kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_show_private_falls_back_to_ephemeral_without_message():
    """Modal non lié à un composant (message absent) : repli sur un envoi éphémère, jamais public."""
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store, has_message=False)
    await modal_with(flow.MeasureModal(), "180", "90").on_submit(inter)
    inter.response.edit_message.assert_not_awaited()
    kwargs = inter.response.send_message.call_args.kwargs
    assert kwargs["ephemeral"] is True
    assert isinstance(kwargs["view"], flow.BudgetView)


@pytest.mark.asyncio
async def test_error_message_is_ephemeral_when_response_already_done():
    inter = make_interaction()
    inter.response.is_done.return_value = True
    await flow._send_ephemeral(inter, "x")
    inter.followup.send.assert_awaited_once()
    assert inter.followup.send.call_args.kwargs["ephemeral"] is True


# Contrôle statique de confidentialité : voir tests/test_privacy_scan.py (remplace l'ancien test textuel).


def test_every_step_component_is_persistent_and_unique():
    """Les composants des étapes doivent survivre à un redémarrage du bot (panne du 2026-10-12).

    Un composant durable n'a aucun délai et porte un identifiant FIXE, enregistré au démarrage par
    ``bot.add_view`` : c'est ce qui permet à un clic de fonctionner après un redémarrage. Deux
    composants ne peuvent pas partager le même couple (type, identifiant), sinon Discord enverrait
    le clic au mauvais menu.
    """
    import inspect

    views = flow.persistent_views()
    assert len(views) == 8
    assert isinstance(views[0], flow.StartView)
    seen = set()
    for view in views:
        assert view.timeout is None, type(view).__name__
        assert view.is_persistent(), type(view).__name__
        for item in view.walk_children():
            if not item.is_dispatchable():
                continue
            assert item.custom_id, type(item).__name__
            key = (type(item).__name__, item.custom_id)
            assert key not in seen, key
            seen.add(key)
    # Aucune vue d'étape ne dépend d'une donnée inscrite dans le message : elle se rattache au
    # membre qui clique (c'est ce qui rend la relance du bot transparente).
    for cls in (flow.GripView, flow.ClawVariantView, flow.ThenarView, flow.MeasureView,
                flow.BudgetView, flow.MeasureModal, flow.BudgetModal):
        assert list(inspect.signature(cls.__init__).parameters) == ["self"], cls.__name__


def test_missing_commercial_link_shows_disabled_placeholder_button():
    """Sans URL d'achat : un seul bouton désactivé « Liens à venir », jamais d'erreur ni de lien inventé."""
    from config import MOUSE_DB_PATH
    from utils.catalog import load_catalog

    mouse = load_catalog(MOUSE_DB_PATH)[0]
    view = flow.ResultsView([SimpleNamespace(mouse=mouse)], {})
    placeholder = [c for c in view.children if getattr(c, "disabled", False)]
    assert len(placeholder) == 1, "un seul bouton informatif, jamais un bouton grisé par souris"
    assert placeholder[0].label == "Liens à venir"
    assert not any(getattr(c, "url", None) for c in view.children if getattr(c, "disabled", False))
    assert not [c for c in view.children if c.label in ("Fermer", "Refaire le test", "Détails")]


def test_real_link_creates_purchase_button_without_placeholder():
    from config import MOUSE_DB_PATH
    from utils.catalog import load_catalog

    mouse = load_catalog(MOUSE_DB_PATH)[0]
    view = flow.ResultsView([SimpleNamespace(mouse=mouse)], {mouse.id: "https://shop.test/x"})
    link_buttons = [c for c in view.children if getattr(c, "url", None)]
    assert len(link_buttons) == 1 and link_buttons[0].label.startswith("Acheter ")
    assert link_buttons[0].url == "https://shop.test/x"
    assert not any(getattr(c, "disabled", False) for c in view.children)


# ---------------------------------------------------------------------------
# Refonte visuelle : charte, allègement du résultat, aucune donnée de debug
# ---------------------------------------------------------------------------
def test_embed_colors_follow_the_azemouse_charter():
    """Bordeaux #8A2342 partout, sauf « session expirée » (orange), et image de bannière branchée."""
    bordeaux = discord.Color.from_rgb(138, 35, 66)
    embeds = [
        flow.banner_embed(),
        flow.grip_step_embed(),
        flow.thenar_step_embed(),
        flow.budget_step_embed(start_for(SessionStore(ttl_seconds=600), grip=Grip.PALM,
                                         length=180.0, width=90.0, thenar=Thenar.MOYENNE)),
    ]
    assert all(e.color == bordeaux for e in embeds)
    assert flow.expired_embed().color == discord.Color.orange()


def test_result_lines_show_the_weight_then_the_shape_at_the_far_right():
    """Ligne du match idéal et de l'alternative : nom · poids · prix · % · forme (tout à droite)."""
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.PETITE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    fields = fields_of(embeds[0])
    for cle in ("🥇 Le match idéal", "🥈 L'alternative"):
        ligne = fields[cle]
        assert re.search(r"· \d+ g ·", ligne), ligne
        # Le marqueur « boutons non documentés » (2026-10-13) vient seul après la forme, en 2e et 3e place.
        ligne = ligne.rstrip().removesuffix(" · " + flow.PARTIAL_HINT)
        assert ligne.endswith(("Symétrique", "Ergonomique")), ligne


def test_shape_is_not_invented_when_the_mouse_has_no_verified_shape():
    """Forme « Inconnu » : la ligne s'arrête au pourcentage (aucune mention inventée)."""
    assert flow.SHAPE_LINE_LABELS.get("Inconnu") is None
    assert flow.SHAPE_LINE_LABELS == {"Symmetrical": "Symétrique", "Ergonomic": "Ergonomique"}


def test_budget_step_proposes_five_modes_including_no_price():
    view = flow.BudgetView()
    options = view.children[0].options
    assert [o.value for o in options] == [
        "economique", "qualite_prix", "haut_de_gamme", "peu_importe_prix", "custom",
    ]
    no_price = options[3]
    assert no_price.label == "Peu importe le prix"
    assert "forme la plus adaptée" in no_price.description


def test_no_price_mode_shows_the_price_in_small_text_with_the_components():
    """« Peu importe le prix » : nom · pourcentage, puis le prix en petit + composants documentés."""
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.PETITE)
    session.budget_mode = BudgetMode.PEU_IMPORTE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    ideal = fields_of(embeds[0])["🥇 Le match idéal"]
    headline, small = ideal.split("\n")
    assert "%**" in headline and "€" not in headline        # le prix ne concurrence pas le pourcentage
    assert small.startswith("-# ") and "€" in small         # … il passe en tout petit
    assert "sans effet sur ce classement" in small
    assert "⚙️" in small                                    # composants documentés de la souris retenue


def test_price_is_still_on_the_main_line_in_the_other_modes():
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    ideal = fields_of(embeds[0])["🥇 Le match idéal"]
    assert "€" in ideal and "- #" not in ideal and "- #" not in ideal and "-#" not in ideal


def test_embeds_respect_discord_limits_and_stay_short():
    """Limites Discord et lisibilité mobile : champs ≤ 1024, description ≤ 4096, total ≤ 6000."""
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.CLAW, length=180.0, width=90.0, thenar=Thenar.PETITE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    # Cas le plus long : recommandation, pourquoi ce choix, repères, arrière étroit, bosse, les trois
    # types de griffe (une seule image depuis le 2026-11-11), boutons.
    assert len(embeds) == 7
    total = 0
    for embed in embeds:
        assert len(embed) <= 6000
        assert len(embed.fields) <= 4
        assert len(embed.description or "") <= 4096
        for field in embed.fields:
            assert len(field.value) <= 1024, field.name
            assert len(field.value) <= 700, f"champ trop long pour mobile : {field.name}"
        total += len(embed)
    assert total <= 6000


def test_result_never_exposes_internal_scoring_details():
    """P1 : aucune ligne « … : 10 pts », aucun score partiel, aucun « 100 % » nu."""
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = BudgetMode.HAUT_DE_GAMME
    text = " ".join(str(embed.to_dict()) for embed in flow.results_embeds(session, flow.compute_selection(session)))
    # Aucune ligne de barème « … : N pts » ; la tolérance du mode reste dite en toutes lettres.
    assert re.search(r"\d+ pts(?! ou moins)", text) is None
    assert "adaptée : " not in text and "adaptés : " not in text and "vs cible" not in text
    assert "/25" not in text and "partiel" not in text
    assert "35/40" in text and "maximum théorique" in text



def test_l_illustration_d_un_conseil_montre_toujours_une_forme_conseillee():
    """Le dessin d'un bloc de conseil : la forme conseillée que porte le match idéal, sinon la première.

    Avant le 2026-11-11, la recommandation portait en tête l'image de la bosse (ou des boutons) de la
    souris retenue, sans une phrase pour l'expliquer, et le bloc « bosse » d'une griffe agressive
    montrait « Bosse arrière » sous un texte qui conseillait une bosse au milieu. La règle est maintenant
    la même partout : le dessin est TOUJOURS une forme conseillée, et son libellé est un mot de la phrase.
    """
    image = flow._advised_image
    paume, griffe = flow.HUMP_ADVISED[Grip.PALM], flow.HUMP_ADVISED[Grip.CLAW]
    assert image(paume, {"Mid"}, flow.HUMP_IMAGES) == "illustration_hump_mid"
    assert image(paume, {"Front"}, flow.HUMP_IMAGES) == "illustration_hump_front"
    assert image(paume, {"Rear"}, flow.HUMP_IMAGES) == "illustration_hump_mid"        # pas conseillée : la première
    assert image(paume, {"Inconnu"}, flow.HUMP_IMAGES) == "illustration_hump_mid"     # pas documentée : la première
    assert image(griffe, {"Mid"}, flow.HUMP_IMAGES) == "illustration_hump_mid"
    assert image(griffe, {"Mid", "Rear"}, flow.HUMP_IMAGES) == "illustration_hump_rear"
    assert image(griffe, {"Front"}, flow.HUMP_IMAGES) == "illustration_hump_rear"
    doigts = flow.BUTTONS_ADVISED[Grip.FINGERTIP]
    assert image(doigts, {"Low"}, flow.BUTTON_IMAGES) == "illustration_buttons_low"
    assert image(doigts, {"High"}, flow.BUTTON_IMAGES) == "illustration_buttons_mid"
    assert image(doigts, {None}, flow.BUTTON_IMAGES) == "illustration_buttons_mid"

    # Les formes dessinées sont exactement celles que le barème récompense : le conseil affiché ne peut
    # pas s'écarter du calcul sans que ce test tombe.
    from utils.matcher import BUTTON_IDEAL, HUMP_IDEAL
    assert {grip: set(formes) for grip, formes in flow.HUMP_ADVISED.items()} == {
        grip: set(formes) for grip, formes in HUMP_IDEAL.items()}
    assert {grip: set(formes) for grip, formes in flow.BUTTONS_ADVISED.items()} == {
        grip: set(formes) for grip, formes in BUTTON_IDEAL.items()}
    assert all(set(formes) <= HUMP_IDEAL[Grip.CLAW] for formes in flow.CLAW_HUMP_ADVISED.values())

    # Et chaque phrase de conseil contient le mot écrit sur chacun de ses dessins possibles.
    for grip, formes in flow.HUMP_ADVISED.items():
        assert all(flow.HUMP_DISPLAY[forme] in flow.HUMP_GUIDE[grip][0] for forme in formes), grip
    for variante, formes in flow.CLAW_HUMP_ADVISED.items():
        assert all(flow.HUMP_DISPLAY[forme] in flow.CLAW_HUMP_GUIDE[variante][0] for forme in formes), variante
    for grip, formes in flow.BUTTONS_ADVISED.items():
        assert all(flow.BUTTON_DISPLAY[forme] in flow.BUTTON_GUIDE[grip][0] for forme in formes), grip


def test_thenar_never_changes_the_recommendation():
    """Règle « zéro effet » (MASTER_PROMPT §7.6) : le thénar déclaré ne change ni le choix ni le score.

    Mesure du 2026-10-12, avant correction : avec l'ajustement ±2 activé par erreur, 537 profils sur
    2 805 (19,1 %) changeaient de recommandation selon le thénar déclaré. Ce test verrouille le retour
    à la règle du propriétaire : trois profils (dont un Palm et un Claw où une souris à bosse ARRIÈRE
    gagne) × trois thénar × trois modes → un seul et même résultat.
    """
    profils = ((Grip.PALM, 180.0, 90.0), (Grip.PALM, 150.0, 75.0), (Grip.CLAW, 170.0, 85.0))
    modes = (BudgetMode.QUALITE_PRIX, BudgetMode.HAUT_DE_GAMME, BudgetMode.PEU_IMPORTE_PRIX)
    for grip, length, width in profils:
        for mode in modes:
            reference = None
            for thenar in Thenar:
                store = SessionStore(ttl_seconds=600)
                session = start_for(store, grip=grip, length=length, width=width, thenar=thenar)
                session.budget_mode = mode
                selection = flow.compute_selection(session)
                resultat = (tuple(s.mouse.id for s in selection.ranked),
                            tuple(s.total for s in selection.ranked),
                            selection.reference_score)
                if reference is None:
                    reference = resultat
                assert resultat == reference, f"{grip.label} {length}×{width} {mode.value} thénar {thenar.label}"
                assert selection.ranked, "au moins un résultat attendu sur ces profils"
                assert all(s.breakdown.thenar_pts == 0 for s in (*selection.ranked, *selection.pending))

    # Non-régression du barème Palm 180 × 90 : 30/40 pour les souris du propriétaire (vérifié dans
    # test_matcher), 35/40 pour l'ATK Phantom Ultimate depuis que sa prise est publiée (18e passe).
    store = SessionStore(ttl_seconds=600)
    palm = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.GRANDE)
    palm.budget_mode = BudgetMode.QUALITE_PRIX
    assert flow.compute_selection(palm).ranked[0].total == 35


def test_thenar_petite_ou_moyenne_ajoute_le_paragraphe_arriere_etroit(monkeypatch):
    """Thénar « Petite » **et** « Moyenne » : un paragraphe dédié, illustré (T13), accordé au thénar.

    Décision du propriétaire du 2026-10-14 : le bot suit la référence, qui conseille l'arrière étroit
    aux deux thénars (« on the smaller side » / « average sized ») et n'en dit rien pour un grand.
    Un grand thénar garde donc le message d'avant, sans ce bloc.
    """
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")

    def resultat(thenar):
        store = SessionStore(ttl_seconds=600)
        session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=thenar)
        session.budget_mode = BudgetMode.QUALITE_PRIX
        return flow.results_embeds(session, flow.compute_selection(session))

    for thenar, accord in ((Thenar.PETITE, "**petite**"), (Thenar.MOYENNE, "**de taille moyenne**")):
        embeds = resultat(thenar)
        narrow = next(e for e in embeds if "arrière étroit" in e.title)
        assert "arrière étroit" in narrow.title
        assert "pilule" in narrow.description
        assert accord in narrow.description, f"thénar {thenar.label} : phrase non accordée"
        # Règle « zéro effet » : le paragraphe le dit lui-même, avec la phrase que le propriétaire a
        # écrite dans docs/MASTER_PROMPT_AZEMOUSE.md (§7.6).
        assert "Recommandation morphologique indicative, **non prise en compte dans le score**." in narrow.description
        assert narrow.image is not None and "T13_arriere_etroit" in narrow.image.url
        # Le bloc des repères de taille garde son illustration, juste avant celui de l'arrière.
        reperes = embeds[embeds.index(narrow) - 1]
        assert reperes.title == "📐 Vos repères de taille"
        assert "T12_souris_longueur_largeur" in reperes.image.url

    # Aucun conseil d'arrière pour un grand thénar : la référence n'en donne pas.
    assert not any("arrière étroit" in e.title for e in resultat(Thenar.GRANDE))


def test_l_etape_thenar_annonce_la_regle_de_la_reference_entierement():
    """Le texte de l'étape dit la règle telle quelle : petit ou moyen → arrière étroit, rien pour un grand.

    L'ancien texte affirmait qu'« un grand thénar est soutenu par un arrière marqué » — une phrase
    qu'aucune sortie de la référence ne porte (la section « Rear Design » y est absente pour un grand
    thénar). Corrigé le 2026-10-14 en même temps que le bloc du résultat.
    """
    description = flow.thenar_step_embed(Grip.PALM).description
    assert "un arrière étroit est conseillé pour une éminence petite ou moyenne" in description
    assert "aucune consigne d'arrière" in description
    assert "soutenu par un arrière marqué" not in description


def test_step_illustrations_are_branched_when_image_base_url_is_set(monkeypatch):
    """Illustrations des étapes : bannière T08, prises T09, types de griffe T16, thénar T10, mesures T11."""
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")
    assert "T08_azemouse_banniere" in flow.banner_embed().image.url
    # T09 et T16 sont composées à partir des originaux pour suivre l'ordre du texte (2026-11-11).
    assert "T09_paume_griffe_doigts" in flow.grip_step_embed().image.url
    assert "T16_griffe_relachee_agressive_pince" in flow.claw_variant_step_embed().image.url
    assert "T10_tailles_de_main" in flow.thenar_step_embed().image.url
    session = start_for(SessionStore(ttl_seconds=600), grip=Grip.PALM, length=180.0, width=90.0)
    assert "T11_mesurer_la_main" in flow.measure_step_embed(session).image.url
    session.budget_mode = BudgetMode.QUALITE_PRIX
    embeds = flow.results_embeds(session, flow.compute_selection(session))
    details = next(embed for embed in embeds if embed.title == "📐 Vos repères de taille")
    assert "T12_souris_longueur_largeur" in details.image.url


def test_without_image_base_url_no_image_is_attached_and_nothing_breaks(monkeypatch):
    monkeypatch.setattr("config.IMAGES_BASE_URL", "")
    assert flow.banner_embed().image.url is None
    assert flow.grip_step_embed().image.url is None



def test_result_hump_illustration_follows_the_winner(monkeypatch):
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    selection = flow.compute_selection(session)
    ideal = flow.result_slots(selection)[0]
    embeds = flow.results_embeds(session, selection)
    # Le dessin du bloc « bosse » est une bosse conseillée en paume (« centrale ou avant »), et c'est
    # celle de la souris RÉELLEMENT retenue quand elle en fait partie : la retenue du profil Paume
    # 180 × 90 Qualité/Prix est l'ATK Phantom Ultimate, bosse centrale → T14, montrée UNE fois.
    assert ideal.mouse.hump_position == "Mid"
    images = [embed.image.url for embed in embeds if embed.image and embed.image.url]
    assert sum("T14_bosse_centrale" in url for url in images) == 1
    bosse = next(embed for embed in embeds if embed.title == "⛰️ La bosse et la forme")
    assert "T14_bosse_centrale" in bosse.image.url
    # La phrase dit ce que porte la souris retenue, avec le mot du dessin.
    assert f"**{ideal.mouse.label}** : bosse **centrale**" in bosse.description
    # La recommandation, en tête, ne porte plus d'image : aucun dessin sans son explication.
    assert embeds[0].image.url is None


@pytest.mark.asyncio
async def test_two_slots_never_show_the_same_shell():
    """2026-10-12 : le match idéal et l'alternative ne sont jamais deux variantes de la même coque.

    Avec l'ATK Phantom Ultimate en tête (35/40, 18ᵉ passe), l'alternative est depuis le 2026-11-12 la
    Pulsar JV-X, autre coque à égalité de points (35/40) ; en troisième place, moins chère que l'idéal,
    l'ATK A9 Mini (30/40) depuis le relevé des boutiques du 2026-12-08 (la Z1 V2 Ultimate avant).
    """
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = BudgetMode.QUALITE_PRIX
    ideal, alternative, troisieme = flow.result_slots(flow.compute_selection(session))
    assert ideal is not None and alternative is not None
    assert not selection._same_shell(ideal, alternative)
    assert (ideal.mouse.label, alternative.mouse.label) == ("ATK Phantom Ultimate", "Pulsar JV-X")
    # Troisième place (décision du 2026-10-12) : elle est remplie, d'une TROISIÈME coque, et son titre
    # dit la vérité : l'A9 Mini est moins chère que l'idéal et que l'alternative, donc « L'économie ».
    assert troisieme is not None and troisieme.mouse.label == "ATK A9 Mini"
    assert not selection._same_shell(ideal, troisieme) and not selection._same_shell(alternative, troisieme)
    assert flow.third_slot_title(troisieme, ideal, alternative) == "💸 L'économie"


@pytest.mark.asyncio
async def test_double_tap_on_the_measure_button_does_not_show_an_error():
    """Double appui (fréquent sur mobile) : le second clic ne produit ni erreur ni second formulaire."""
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    inter.response.send_modal = AsyncMock(side_effect=discord.InteractionResponded(inter))
    await flow.MeasureView().open_measures.callback(inter)
    inter.response.send_message.assert_not_awaited()
    inter.followup.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_double_tap_on_the_custom_budget_menu_does_not_show_an_error():
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.CUSTOM.value)
    inter.response.send_modal = AsyncMock(side_effect=discord.InteractionResponded(inter))
    await view.children[0].callback(inter)
    inter.response.send_message.assert_not_awaited()
    inter.followup.send.assert_not_awaited()


# ---------------------------------------------------------------------------
# Chasse aux bugs du 2026-10-12 : chaque correction est verrouillée par un test
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode", list(BudgetMode))
def test_purchase_buttons_match_the_mice_shown_in_the_message(mode):
    """Les boutons d'achat suivent les souris AFFICHÉES (idéal, alternative, économie).

    Avant le correctif, ils suivaient les deux premiers du classement interne : en Qualité/Prix par
    exemple, le message montrait « Scyrox V6 » en alternative alors que le second bouton menait à
    « ATK GHOST Extreme », une souris absente du message — et l'alternative n'avait pas de bouton.
    """
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode = mode
    if mode is BudgetMode.CUSTOM:
        session.max_budget_eur = 60.0
    selection = flow.compute_selection(session)
    displayed = [s for s in flow.result_slots(selection) if s is not None]
    assert displayed, mode

    links = {s.mouse.id: f"https://shop.test/{s.mouse.id}" for s in displayed}
    view = flow.ResultsView(displayed, links)
    assert [c.label for c in view.children] == [f"Acheter {s.mouse.label}"[:80] for s in displayed]

    # Une souris classée mais NON montrée ne doit pas avoir de bouton.
    shown_ids = {s.mouse.id for s in displayed}
    hidden = [s for s in selection.ranked if s.mouse.id not in shown_ids]
    if hidden:
        assert all(hidden[0].mouse.label not in c.label for c in view.children), mode


@pytest.mark.asyncio
async def test_result_message_links_cover_exactly_the_displayed_mice():
    """Bout en bout : les boutons du message de résultat portent sur les souris des blocs affichés."""
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.QUALITE_PRIX.value)
    await view.children[0].callback(inter)

    embeds = inter.response.edit_message.call_args.kwargs["embeds"]
    fields = fields_of(embeds[0])
    noms_possibles = ("🥇 Le match idéal", "🥈 L'alternative", "💸 L'économie", "➕ L'autre option")
    shown = [fields[name] for name in noms_possibles if name in fields]
    labels = [c.label for c in inter.response.edit_message.call_args.kwargs["view"].children]
    assert len(labels) == len(shown)
    for line, label in zip(shown, labels):
        assert label == f"Acheter {line.split('**')[1]}"[:80], (line, label)


@pytest.mark.asyncio
async def test_the_result_always_shows_three_lines_when_the_budget_allows_it():
    """Décision du propriétaire (2026-10-12) : « 3 lignes partout où le budget le permet ».

    Profil Budget personnalisé serré (Palm 165 × 65, plafond 45 € depuis le relevé des boutiques du
    2026-12-08 ; Palm 150 × 65 avant, dont la Mad R est sortie du budget en passant à 56,95 €) : la zone
    du mode ne contient rien de comparable à la VXE V3 (17,95 €), qui gagne le classement. Les deux
    autres lignes sont remplies par le dernier palier — l'X1 V2 Ultra Max (42,95 €) puis l'A9 Plus
    (28,95 €), dans le budget — et chaque ligne qui n'est pas une vraie alternative porte le titre
    « 🔎 Autre piste ». Mesure de référence (2026-10-14, grille
    complète du banc : 21 736 entrées distinctes) : 3 lignes sur **86,00 %** (18 694 profils) ; les
    trous restants sont **exclusivement des budgets épuisés** — 793 profils à 2 lignes, 182 à 1,
    2 067 sans aucun résultat — ces trous sont tous dans les trois budgets personnalisés serrés (10, 25
    et 45 € ; les vides, eux, seulement à 10 et 25 €, que le banc détaille désormais), aucun dans les six autres modes (vérifié profil par profil le 2026-10-14). Le couple publié plus
    tôt sans date (23 231 · 85,50 % · 1 196 à 2 lignes, sur les 27 170 itérations d'alors) ne se
    rejoue plus : sur cette même grille d'alors, la mesure du jour donne 23 140 · 85,17 % · 1 287.
    """
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=165.0, width=65.0, thenar=Thenar.PETITE)
    session.budget_mode = BudgetMode.CUSTOM
    session.max_budget_eur = 45.0
    selection = flow.compute_selection(session)
    ideal, alternative, economy = flow.result_slots(selection)
    assert (ideal.mouse.id, alternative.mouse.id, economy.mouse.id) == ("vxe_v3", "atk_x1_ultra_max", "atk_a9_plus")
    embeds = flow.results_embeds(session, selection)
    lignes = [field.value for field in embeds[0].fields]
    montrees = [score for score in (ideal, alternative, economy) if score is not None]
    assert len(montrees) == 3
    assert len(lignes) == 3
    for score in montrees:                      # chaque souris montrée est là, avec son prix
        assert any(score.mouse.label in ligne for ligne in lignes), score.mouse.label
        assert f"{score.mouse.price_eur:.2f}".replace(".", ",") + " €" in " ".join(lignes)
    # Les deux lignes du dernier palier portent le titre qui dit la vérité (la 1re reste le match idéal).
    noms = [field.name for field in embeds[0].fields]
    assert noms[0] == "🥇 Le match idéal"
    assert noms[1] == noms[2] == PISTE_TITLE
    assert all(score.mouse.price_eur is not None and score.mouse.price_eur <= 45.0 for score in montrees)


def _fake_score(mouse_id, total, price, shell_id=None):
    return SimpleNamespace(total=total,
                           mouse=SimpleNamespace(id=mouse_id, label=mouse_id,
                                                 price_eur=price, shell_id=shell_id))


def _fake_selection(ranked, reference, mode=BudgetMode.QUALITE_PRIX):
    return SimpleNamespace(ranked=tuple(ranked), reference_score=reference, mode=mode)


def test_economy_slot_appears_with_the_cheapest_mouse_of_the_zone():
    """Correctif du 2026-10-12 : l'économie est la moins chère de la zone, montrée dès qu'elle est
    moins chère que tout ce qui est affiché (« moins chère que le match idéal ET que l'alternative »).

    Mesure honnête du 2026-10-12 (grille 1 029 profils, tous modes) : la place est remplie dans
    **4 profils sur 1 029 (0,39 %)** avec cette règle, et **2 sur 1 029 (0,19 %)** avant le correctif
    « autre coque » du même jour. Une version antérieure de ce commentaire annonçait « 101 sur 960 » :
    c'était faux (le chiffre ne se reproduisait avec aucune des deux règles) et il faisait croire que
    la troisième place sortait souvent — elle est au contraire structurellement rare, parce qu'il faut
    une souris d'une AUTRE coque, à ≤ 2 points du meilleur score (5 en Économique) et strictement
    moins chère que les deux souris déjà affichées. Chiffres suivis dans
    docs/audit/ROBUSTESSE_2026-10-12.md §8 ; élargir la zone est une décision du propriétaire."""
    ideal = _fake_score("ideal", 30, 90.0)
    alternative = _fake_score("alternative", 29, 55.0)     # meilleur profil des moins chères
    cheapest = _fake_score("cheapest", 28, 40.0)
    selection = _fake_selection([ideal, alternative, cheapest], reference=30)

    got_ideal, got_alternative, economy = flow.result_slots(selection)
    assert got_ideal is ideal
    assert got_alternative is alternative
    assert economy is cheapest
    assert economy.mouse.price_eur < alternative.mouse.price_eur


def test_economy_slot_is_not_cancelled_by_the_different_shell_preference():
    """« D'une autre coque SI POSSIBLE » : la préférence ne doit jamais supprimer la place.

    Avant le correctif du 2026-10-12, le filtrage « autre coque » avait lieu AVANT le plafond de
    prix : dès que la moins chère de l'autre coque était plus chère que l'alternative, la place
    disparaissait alors qu'une souris moins chère de la même coque que l'idéal restait disponible
    (mesure : 2 profils sur 1 029 au lieu de 4).
    """
    ideal = _fake_score("ideal", 30, 90.0, shell_id="coque_1")
    alternative = _fake_score("alternative", 29, 55.0, shell_id="coque_2")
    # Même coque que le match idéal, et moins chère que TOUT ce qui est affiché : la place économie.
    meme_coque = _fake_score("meme_coque", 28, 40.0, shell_id="coque_1")
    # Autre coque, mais plus chère que l'alternative : elle ne peut pas être l'économie.
    autre_coque = _fake_score("autre_coque", 28, 60.0, shell_id="coque_3")
    selection = _fake_selection([ideal, alternative, autre_coque, meme_coque], reference=30)

    got_ideal, got_alternative, economy = flow.result_slots(selection)
    assert got_ideal is ideal and got_alternative is alternative
    assert economy is meme_coque, "la place doit rester affichée, même d'une coque déjà montrée"
    assert economy.mouse.price_eur < alternative.mouse.price_eur


def test_result_slots_never_show_the_same_mouse_twice():
    """Quelle que soit la combinaison, les trois places restent distinctes."""
    ideal = _fake_score("ideal", 30, 70.0)
    other = _fake_score("other", 28, 60.0)
    third = _fake_score("third", 28, 50.0)
    selection = _fake_selection([ideal, other, third], reference=30)

    slots = [s for s in flow.result_slots(selection) if s is not None]
    assert len(slots) == len({s.mouse.id for s in slots})


def test_third_slot_takes_the_cheapest_other_option_when_nothing_is_cheaper():
    """Décision du propriétaire (2026-10-12) : quand plus rien n'est moins cher que le match idéal
    (cas d'une souris qui est déjà la moins chère du catalogue), la troisième place reste remplie par
    l'option la moins chère de la fenêtre — donc « un peu plus chère » au minimum — et son libellé dit
    la vérité (``third_slot_title``) : ce n'est plus « l'économie »."""
    ideal = _fake_score("ideal", 30, 40.0)          # déjà la moins chère de la zone
    alternative = _fake_score("alternative", 29, 55.0)
    option = _fake_score("option", 28, 60.0)
    selection = _fake_selection([ideal, alternative, option], reference=30)

    got_ideal, got_alternative, third = flow.result_slots(selection)
    assert (got_ideal, got_alternative) == (ideal, alternative)
    assert third is option, "la troisième place doit rester remplie"
    assert third.mouse.price_eur > ideal.mouse.price_eur
    assert flow.third_slot_title(third, ideal, alternative) == "➕ L'autre option"


def test_third_slot_is_the_cheapest_of_the_window_not_an_expensive_one():
    """« Un peu plus chère » : c'est la moins chère des options restantes, pas la plus chère."""
    ideal = _fake_score("ideal", 30, 20.0)
    proche = _fake_score("proche", 29, 45.0)
    loin = _fake_score("loin", 28, 150.0)
    selection = _fake_selection([ideal, loin, proche], reference=30)

    _, alternative, third = flow.result_slots(selection)
    assert alternative is proche, "l'alternative est le meilleur profil des moins chères"
    assert third is loin, "il ne reste que la plus chère"
    assert flow.third_slot_title(third, ideal, alternative) == "➕ L'autre option"


def test_alternative_ne_depasse_jamais_le_plafond_quand_une_souris_passe_dessous():
    """Ordre garanti (décision du 2026-10-13) : l'alternative ne peut pas mieux noter que le match idéal.

    Priorité des deux règles, telle qu'elle est codée : la préférence de coque de la 2e place gagne
    **quand elle a un candidat sous le plafond** ; sinon, l'ordre gagne et la variante de coque est
    montrée (son propre repli le prévoit : « si la zone n'offre rien d'autre, on reprend la liste
    complète »). Sans ce palier, la 2e place prenait la meilleure souris d'une AUTRE coque même
    mieux notée que le match idéal — le membre voyait alors un « idéal » moins bien noté que la ligne
    du dessous, exactement ce que la décision du 2026-10-13 a supprimé (trouvé sur 3 profils de la
    grille en corrigeant la coque de l'ATK U2, dont la variante V2 était écartée par la préférence).
    """
    ideal = _fake_score("ideal", 30, 22.95, shell_id="s1")
    variante_sous_plafond = _fake_score("variante", 28, 59.95, shell_id="s1")   # même coque, 28 ≤ 30
    autre_coque_au_dessus = _fake_score("autre", 32, 27.95, shell_id="s2")      # autre coque, 32 > 30
    selection = _fake_selection([ideal, autre_coque_au_dessus, variante_sous_plafond], reference=32)

    _, alternative, _ = flow.result_slots(selection)
    assert alternative is variante_sous_plafond, "l'ordre prime : 28 ≤ 30, la variante reste montrable"
    assert alternative.total <= ideal.total

    # Contrepartie : dès qu'une autre coque passe SOUS le plafond, c'est elle qui est préférée.
    autre_sous_plafond = _fake_score("autre_bis", 29, 27.95, shell_id="s2")
    selection = _fake_selection([ideal, autre_coque_au_dessus, variante_sous_plafond, autre_sous_plafond],
                                reference=32)
    _, alternative, _ = flow.result_slots(selection)
    assert alternative is autre_sous_plafond, "la préférence de coque garde la main quand elle le peut"


def test_third_slot_prefers_another_shell_over_a_variant_of_a_shown_mouse():
    """Décision du 2026-10-12 appliquée à la troisième place : « deux places ne montrent jamais la
    même coque ». Quand la moins chère des options restantes est une variante d'une coque déjà
    affichée, la place prend la moins chère des coques DIFFÉRENTES — mesuré sur la grille de
    référence (18 522 profils, 16 050 à trois places) le 2026-10-14 : **1 684 profils** concernés,
    surcoût médian **+4,00 €** (69 % sous +10 €), et **761** profils où aucune autre coque n'existe
    dans la fenêtre (là, la variante reste la seule option). Les valeurs d'origine (1 338 / 837)
    dataient du 2026-10-12, avant la mise à jour des prix ; elles sont re-mesurées, jamais recopiées."""
    ideal = _fake_score("ideal", 30, 20.0, shell_id="s1")
    alternative = _fake_score("alternative", 29, 45.0, shell_id="s2")
    variante = _fake_score("variante", 28, 41.95, shell_id="s2")   # même coque que l'alternative
    autre = _fake_score("autre", 27, 59.95, shell_id="s3")
    selection = _fake_selection([ideal, alternative, variante, autre], reference=30)

    got_ideal, got_alternative, third = flow.result_slots(selection)
    assert (got_ideal, got_alternative) == (ideal, alternative)
    assert variante.mouse.price_eur < autre.mouse.price_eur      # la moins chère est une variante…
    assert third is autre, "…mais la même coque deux fois n'offre aucun choix"
    assert flow.third_slot_title(third, ideal, alternative) == "➕ L'autre option"


def test_third_slot_keeps_a_variant_when_no_other_shell_exists_in_the_window():
    """Repli : s'il n'y a AUCUNE autre coque dans la fenêtre, la variante reste montrée (place
    remplie) — 837 profils sur la grille de référence. Jamais de place vide par principe."""
    ideal = _fake_score("ideal", 30, 45.0, shell_id="s1")
    alternative = _fake_score("alternative", 29, 22.95, shell_id="s2")
    variante = _fake_score("variante", 28, 41.95, shell_id="s1")
    selection = _fake_selection([ideal, alternative, variante], reference=30)

    _, _, third = flow.result_slots(selection)
    assert third is variante
    assert flow.third_slot_title(third, ideal, alternative) == "➕ L'autre option"


def test_economy_slot_stays_price_first_when_no_other_shell_is_cheaper():
    """« L'économie » d'abord au prix : si la seule souris moins chère que les deux autres partage une
    coque déjà affichée, elle reste montrée — c'est le prix qui fait le rôle de cette place (18 profils
    sur la grille de référence)."""
    ideal = _fake_score("ideal", 30, 90.0, shell_id="s1")
    alternative = _fake_score("alternative", 29, 55.0, shell_id="s2")
    meme_coque = _fake_score("meme_coque", 28, 40.0, shell_id="s1")
    selection = _fake_selection([ideal, alternative, meme_coque], reference=30)

    _, _, third = flow.result_slots(selection)
    assert third is meme_coque
    assert third.mouse.price_eur < min(ideal.mouse.price_eur, alternative.mouse.price_eur)
    assert flow.third_slot_title(third, ideal, alternative) == "💸 L'économie"


def test_third_slot_falls_back_to_the_best_remaining_mouse_when_the_window_is_empty():
    """Dernier palier (décision du propriétaire, 2026-10-12) : la fenêtre est vide → la place prend la
    meilleure souris restante et s'intitule « 🔎 Autre piste ». Deux lignes ne suffisent pas : une place
    vide n'informe pas."""
    ideal = _fake_score("ideal", 30, 60.0, shell_id="s1")
    alternative = _fake_score("alternative", 29, 45.0, shell_id="s2")
    loin = _fake_score("loin", 18, 80.0, shell_id="s3")      # 12 points sous le meilleur score, plus chère
    selection = _fake_selection([ideal, alternative, loin], reference=30)

    _, _, third = flow.result_slots(selection)
    assert third is loin
    assert flow.third_slot_title(third, ideal, alternative, 30) == PISTE_TITLE
    assert flow.third_slot_title(third, ideal, alternative, 30) == "🔎 Autre piste"


def test_second_slot_falls_back_to_the_best_remaining_mouse_and_says_it():
    """Même palier pour la DEUXIÈME place : pas de trou au milieu du résultat."""
    ideal = _fake_score("ideal", 30, 60.0, shell_id="s1")
    loin = _fake_score("loin", 18, 40.0, shell_id="s3")
    selection = _fake_selection([ideal, loin], reference=30)

    _, alternative, third = flow.result_slots(selection)
    assert alternative is loin and third is None
    assert flow.alternative_slot_title(loin, ideal, 30, tolerance=2) == PISTE_TITLE
    # Une souris comparable (dans la zone du mode) garde son titre de place.
    zone = _fake_score("zone", 29, 40.0, shell_id="s3")
    assert flow.alternative_slot_title(zone, ideal, 30, tolerance=2) == "🥈 L'alternative"


def test_the_economy_label_wins_over_the_piste_label_when_the_mouse_is_cheaper():
    """Le prix d'abord : une souris **strictement moins chère** que tout ce qui est affiché reste
    « l'économie », même si elle vient du dernier palier (574 profils de la grille, 1,8 % des trois
    places) — c'est un fait vérifiable à l'écran."""
    ideal = _fake_score("ideal", 30, 60.0, shell_id="s1")
    alternative = _fake_score("alternative", 25, 81.95, shell_id="s2")
    passee = _fake_score("passee", 20, 13.95, shell_id="s3")     # 10 points sous le meilleur score
    sous_plafond = _fake_score("sous_plafond", 12, 74.9, shell_id="s4")
    selection = _fake_selection([ideal, alternative, passee, sous_plafond], reference=30)

    _, _, third = flow.result_slots(selection)
    assert third is passee
    assert flow.third_slot_title(third, ideal, alternative, 30) == "💸 L'économie"



def test_le_sommaire_nomme_la_prise_avec_les_mots_des_illustrations():
    """« Prise en paume bien soutenue » : la prise est dite en français, comme sur le dessin de l'étape 1.

    La phrase ne prend une majuscule qu'à sa première lettre (`capitalize()` écrasait le reste : c'est
    le défaut d'origine de ce test, du temps où la phrase citait « Palm Grip »).
    """
    from utils.matcher import STATUS_SCORED, MouseScore, ScoreBreakdown

    mouse = SimpleNamespace(label="Test M1", id="t", length_mm=120.0, width_max_mm=60.0,
                            hump_position="Mid", button_height="Low", price_eur=49.9,
                            price_status="verified", shape="Symmetrical", hump_position_label=None)

    def sommaire(grip: Grip, length_pts: int = 10) -> str:
        return flow._match_summary(MouseScore(
            mouse=mouse, grip=grip, status=STATUS_SCORED,
            breakdown=ScoreBreakdown(length_pts=length_pts, width_pts=10, grip_pts=10,
                                     hump_pts=5, button_pts=5)))

    text = sommaire(Grip.PALM)
    assert "prise en paume bien soutenue" in text
    assert text.startswith("Longueur dans la cible")
    assert "prise en griffe bien soutenue" in sommaire(Grip.CLAW)
    assert "prise du bout des doigts bien soutenue" in sommaire(Grip.FINGERTIP)
    assert "Grip" not in text and "Claw" not in sommaire(Grip.CLAW)
    # Les mots du dessin, pas un synonyme : « bosse centrale » (T14), « boutons bas » (T02).
    assert "bosse centrale adaptée" in sommaire(Grip.PALM, length_pts=0)


def test_le_bilan_sait_dire_le_thenar_quand_le_bareme_en_porte_un():
    """Le thénar est en pause (0/0/0) : ses deux phrases n'étaient donc jamais produites.

    Le jour où le propriétaire réactive le thénar, le bilan doit déjà dire la bonne chose dans les deux
    sens (un arrière marqué qui soutient, ou un arrière large peu adapté) — sans jamais inventer un
    défaut quand l'ajustement est nul. Le texte est donc verrouillé ici, sur un barème fabriqué.
    """
    from utils.matcher import STATUS_SCORED, MouseScore, ScoreBreakdown

    mouse = SimpleNamespace(label="Test thénar", id="t_thenar", length_mm=120.0, width_max_mm=60.0,
                            hump_position="Inconnu", button_height="Inconnu", price_eur=49.9,
                            price_status="verified", shape="Symmetrical")

    # Thénar défavorable : la phrase s'affiche dès que les autres critères sont dans la cible.
    penalise = MouseScore(
        mouse=mouse, grip=Grip.PALM, status=STATUS_SCORED,
        breakdown=ScoreBreakdown(length_pts=10, width_pts=10, grip_pts=10, thenar_pts=-5))
    assert "arrière large peu adapté à un petit thénar" in flow._match_summary(penalise)

    # Thénar favorable : le bilan ne garde que trois « points forts » — le thénar doit donc y tenir la
    # place (ici, avec une seule autre force) pour être visible. C'est la règle de concision du bilan
    # (trois points forts, un point à noter) : le jour où le thénar compte, il ne doit pas être le
    # quatrième point muet.
    favorise = MouseScore(
        mouse=mouse, grip=Grip.PALM, status=STATUS_SCORED,
        breakdown=ScoreBreakdown(length_pts=10, thenar_pts=5))
    assert "arrière marqué qui soutient votre thénar" in flow._match_summary(favorise)

    # Thénar neutre (0) : rien n'est dit — ni éloge, ni reproche, ni mot « thénar ».
    sans_thenar = MouseScore(
        mouse=mouse, grip=Grip.PALM, status=STATUS_SCORED,
        breakdown=ScoreBreakdown(length_pts=10, width_pts=10, grip_pts=10))
    assert "thénar" not in flow._match_summary(sans_thenar)


def test_match_summary_never_claims_a_direction_the_score_does_not_carry():
    """« largeur de prise un peu large » était faux pour une souris PLUS ÉTROITE que la cible.

    Le score ne porte pas le sens de l'écart (trop large / trop étroit, trop long / trop court) :
    la phrase de bilan doit donc rester neutre (correctif du 2026-10-12).
    """
    from utils.matcher import STATUS_SCORED, MouseScore, ScoreBreakdown

    mouse = SimpleNamespace(label="Test M2", id="t2", length_mm=110.0, width_max_mm=52.0,
                            hump_position="Inconnu", button_height="Inconnu", price_eur=30.0,
                            price_status="verified", shape="Symmetrical")
    score = MouseScore(mouse=mouse, grip=Grip.CLAW, status=STATUS_SCORED,
                       breakdown=ScoreBreakdown(length_pts=10, width_pts=0, grip_pts=10))
    text = flow._match_summary(score)
    assert "largeur de prise un peu hors de la cible" in text
    assert "un peu large" not in text and "retrait" not in text


@pytest.mark.asyncio
async def test_double_tap_on_start_shows_no_error_and_opens_the_parcours():
    """Double appui sur le bouton d'accueil : le second clic n'affiche plus « erreur inattendue »."""
    store = SessionStore(ttl_seconds=600)
    inter = make_interaction(store=store)
    inter.response.send_message = AsyncMock(side_effect=discord.InteractionResponded(inter))
    await flow.StartView().start.callback(inter)
    inter.followup.send.assert_not_awaited()            # aucune erreur affichée
    session, status = store.current(99)
    assert status == "ok" and session is not None        # le parcours est bien ouvert


def test_le_poids_des_36_souris_s_affiche_sans_planter_ni_charabia():
    """Le poids est la seule ligne du résultat construite par un formatage direct (`_num`).

    Trouvé le 2026-10-13 en attaquant le catalogue : un poids en texte, une liste ou un objet passait
    la validation puis faisait lever l'affichage du résultat (`ValueError: Unknown format code 'g'`),
    soit « erreur inattendue » pour le membre. Le chargeur refuse désormais ces valeurs
    (`tests/test_data.py`), et ici la chaîne complète est parcourue : aucune des 36 souris du
    catalogue livré ne peut produire autre chose qu'un nombre de grammes.
    """
    for mouse in flow.load_catalog(flow.MOUSE_DB_PATH):
        texte = flow._weight_text(mouse)
        assert texte.endswith(" g"), f"{mouse.id} : {texte!r}"
        nombre = texte[:-2].replace(",", ".")
        assert float(nombre) == mouse.weight_g, f"{mouse.id} : {texte!r}"


@pytest.mark.asyncio
async def test_deux_appuis_sur_le_panneau_ne_laissent_qu_un_parcours_vivant():
    """Deux appuis distincts sur le bouton d'accueil : un seul parcours reste vivant, le plus récent.

    Un double appui mobile envoie deux interactions distinctes : chacune ouvre son parcours, et la
    seconde **remplace** la première. La garantie tenue est donc « un seul parcours vivant pour ce
    membre », pas « une seule réponse » — le commentaire du code affirmait le contraire avant le
    2026-10-13. Les deux messages restent utilisables : leurs composants retrouvent le parcours du
    membre qui clique (`SessionStore.current`).
    """
    store = SessionStore(ttl_seconds=600)
    premier = make_interaction(user_id=99, store=store)
    second = make_interaction(user_id=99, store=store)
    await flow.StartView().start.callback(premier)
    premiere_session, _ = store.current(99)
    await flow.StartView().start.callback(second)
    session, status = store.current(99)
    assert status == "ok" and session is not None
    assert len(store) == 1, "deux parcours vivants pour le même membre"
    assert session.session_id != premiere_session.session_id
    assert premier.response.send_message.await_count == 1
    assert second.response.send_message.await_count == 1


@pytest.mark.asyncio
async def test_expired_notice_is_an_orange_embed_with_the_restart_button():
    """Le message d'expiration garde la charte (orange) ET permet de repartir sur place."""
    store = SessionStore(ttl_seconds=600)
    inter = make_interaction(store=store)
    await flow.GripView().children[0].callback(inter)   # aucun parcours ouvert : refus privé
    kwargs = inter.response.send_message.call_args.kwargs
    assert kwargs["embed"].color == discord.Color.orange()
    assert kwargs["embed"].title == "⏱️ Session expirée"
    assert isinstance(kwargs["view"], flow.StartView)
    assert kwargs["ephemeral"] is True


# ---------------------------------------------------------------------------
# Décisions du propriétaire du 2026-10-13 : ordre des pourcentages, marqueur de prix, pied de message
# ---------------------------------------------------------------------------
def _trois_places(mode, budget=None, grip=Grip.PALM, longueur=180.0, largeur=90.0,
                  thenar=Thenar.PETITE):
    """Résultat du moteur pour un profil donné : session, sélection et trois places."""
    session = flow.FinderSession(user_id=1)
    session.budget_mode = mode
    session.max_budget_eur = budget if mode is BudgetMode.CUSTOM else None
    session.grip = grip
    session.hand_length_mm = longueur
    session.hand_width_mm = largeur
    session.thenar = None if grip is Grip.FINGERTIP else thenar
    if grip is Grip.CLAW:
        session.claw_variant = ClawVariant.RELACHEE
    selection = flow.compute_selection(session)
    return session, selection, flow.result_slots(selection)


def test_le_pourcentage_ne_remonte_jamais_d_une_place_a_l_autre():
    """Ordre garanti (décision du propriétaire, 2026-10-13) : idéal ≥ alternative ≥ économie.

    Avant, le mode Économique pouvait afficher une deuxième place mieux notée que le « match idéal » —
    c'est la règle du mode (le match idéal y est la souris la MOINS CHÈRE de la zone) : **1 622 profils
    (6,0 %)** sur la grille complète, et la troisième place dépassait la deuxième sur 24 à 128 profils
    selon le mode. Le membre lisait alors un « idéal » moins bien noté que la ligne du dessous.
    """
    from utils.matcher import compatibility_percent

    cas = [
        (None, None), (BudgetMode.ECONOMIQUE, None), (BudgetMode.QUALITE_PRIX, None),
        (BudgetMode.HAUT_DE_GAMME, None), (BudgetMode.PEU_IMPORTE_PRIX, None),
        (BudgetMode.CUSTOM, 300.0), (BudgetMode.CUSTOM, 45.0), (BudgetMode.CUSTOM, 15.0),
    ]
    profils = 0
    replis: list[str] = []
    for mode, budget in cas:
        for grip in (Grip.PALM, Grip.CLAW, Grip.FINGERTIP):
            for longueur, largeur in ((150.0, 85.0), (160.0, 70.0), (180.0, 90.0),
                                      (200.0, 110.0), (225.0, 85.0)):
                _, selection, (ideal, alternative, economy) = _trois_places(mode, budget, grip,
                                                                            longueur, largeur)
                montrees = [score for score in (ideal, alternative, economy) if score is not None]
                if not montrees:
                    continue
                profils += 1
                pourcentages = [compatibility_percent(score) for score in montrees]
                if pourcentages == sorted(pourcentages, reverse=True):
                    continue
                # Repli documenté (règle du 2026-10-12 : jamais de trou dans le résultat) : il ne peut
                # s'appliquer que si AUCUNE souris du classement ne passe sous le plafond. Le test le
                # VÉRIFIE au lieu de le tolérer — sinon le repli masquerait une vraie régression.
                montrees_ids = {score.mouse.id for score in montrees}
                for place in range(1, len(montrees)):
                    plafond = montrees[place - 1].total
                    if montrees[place].total <= plafond:
                        continue
                    candidats = [score for score in selection.ranked[1:]
                                 if score.mouse.id not in montrees_ids and score.total <= plafond]
                    assert candidats == [], (
                        f"{mode}/{grip}/{longueur}x{largeur} : le plafond laissait "
                        f"{[(c.mouse.label, c.total) for c in candidats]}")
                    replis.append(f"{mode}/{grip}/{longueur}x{largeur} place {place + 1}")
    assert profils >= 100, f"trop peu de profils contrôlés ({profils}) : le contrôle ne prouve rien"
    assert len(replis) <= profils * 0.02, f"trop de replis d'ordre ({len(replis)} sur {profils})"


def test_le_match_ideal_ne_change_pas_avec_la_regle_d_ordre():
    """La règle d'ordre ne touche JAMAIS le match idéal : elle plafonne les places du dessous.

    Mesuré sur la grille complète dans `docs/audit/ROBUSTESSE_2026-10-12.md` §24 : 0 profil sur
    24 609 change de match idéal ; seules les 2e et 3e places bougent (1 615 et 1 976 profils).
    """
    for mode, budget in ((BudgetMode.ECONOMIQUE, None), (BudgetMode.CUSTOM, 45.0)):
        _, selection, (ideal, _, _) = _trois_places(mode, budget)
        assert ideal is not None and ideal.mouse.id == selection.ranked[0].mouse.id


def test_a_prix_non_verifie_le_message_le_dit(monkeypatch):
    """Marqueur de prix (décision du propriétaire, 2026-10-13) : le message ne fait pas passer un prix

    non attesté pour un prix vérifié. Le master prompt le montrait dans ses exemples, mais l'onglet
    « Détails » qui le portait a été retiré le 2026-10-11 : plus rien ne l'affichait (16 % des profils).
    """
    # Depuis le relevé du 2026-11-12, tous les prix du vrai catalogue sont attestés : le test marque donc
    # « prix du cahier des charges », sur une copie du catalogue, la dernière souris montrée pour ce
    # profil (la Scyrox V6 jusqu'à l'ajout des MCHOSE du 2026-11-18 ; le statut du prix ne change pas
    # le classement, seulement son affichage).
    _, _, places = _trois_places(None, None, Grip.PALM, 160.0, 70.0)
    marquee = [s for s in places if s is not None][-1].mouse.id
    vrai = flow.load_catalog
    monkeypatch.setattr(flow, "load_catalog", lambda chemin: tuple(
        dataclasses.replace(m, price_status="owner_spec_unverified") if m.id == marquee else m
        for m in vrai(chemin)))
    session, selection, _ = _trois_places(None, None, Grip.PALM, 160.0, 70.0)
    embeds = flow.results_embeds(session, selection)
    texte = "\n".join((embed.description or "") + "".join(f.value for f in embed.fields) for embed in embeds)
    montrees = [s for s in flow.result_slots(selection) if s is not None]
    attendues = [s for s in montrees if s.mouse.price_status not in {"verified", "converted"}]
    assert attendues, "aucune souris à prix non attesté dans ce profil : le test ne prouverait rien"
    for score in attendues:
        assert f"{score.mouse.price_eur:.2f}".replace(".", ",") + " € (prix non vérifié)" in texte
    for score in (s for s in montrees if s.mouse.price_status == "converted"):
        assert "≈ " + f"{score.mouse.price_eur:.2f}".replace(".", ",") + " €" in texte
    for score in (s for s in montrees if s.mouse.price_status in {"verified", "converted"}):
        assert "(prix non vérifié)" not in flow._price_text(score, verified_hint=True)


def test_le_pied_de_message_ne_renvoie_plus_a_un_bloc_disparu():
    """Le renvoi « Comment lire ce résultat » (bloc supprimé le 2026-10-11) est corrigé (C27).

    Le pied de page renvoie désormais au bloc qui EXISTE — « 🧭 Pourquoi ce choix ? » — et seulement
    quand ce bloc est bien dans le message : sur un parcours incomplet, il n'y a aucun renvoi.
    """
    assert "Comment lire ce résultat" not in flow.SCORE_DISCLAIMER
    session, selection, _ = _trois_places(BudgetMode.QUALITE_PRIX)
    embeds = flow.results_embeds(session, selection)
    assert "Pourquoi ce choix ?" in embeds[-1].footer.text
    assert "Comment lire ce résultat" not in embeds[-1].footer.text
    # Parcours incomplet (aucune mesure) : aucun renvoi, puisque le bloc n'est pas affiché.
    incomplet = flow.FinderSession(user_id=1)
    incomplet.grip = Grip.PALM
    assert flow.results_embeds(incomplet, selection)[0].footer.text == flow.SCORE_DISCLAIMER


def test_une_place_au_score_partiel_l_annonce_sur_sa_ligne():
    """Score partiel en 2e / 3e place (décision du propriétaire, 2026-10-13) : la ligne le dit.

    Une souris dont la hauteur des boutons n'est pas documentée est notée sur les critères disponibles
    : son pourcentage est donc calculé SANS ce critère, donc **sous-estimé** (le critère ne peut que
    rapporter des points, jamais en retirer). La note longue du bloc « 🧭 Pourquoi ce choix ? » n'est
    écrite que pour le match idéal : sans le marqueur, les 2e et 3e places affichaient un pourcentage
    amputé comme s'il était complet (**8 187 places** sur 27 170 profils, mesuré le 2026-10-13).
    """
    session, selection, (ideal, alternative, economy) = _trois_places(
        BudgetMode.ECONOMIQUE, None, Grip.CLAW, 140.0, 65.0)
    # Largeur passée de 60 à 65 mm le 2026-11-18 : à 60 mm, la MCHOSE L7 Ultra (hauteur des boutons non
    # documentée) devient le match idéal, et le profil ne montrait plus un idéal au score complet.
    assert ideal is not None and not ideal.is_partial, "le profil de contrôle doit avoir un idéal complet"
    assert alternative is not None and alternative.is_partial
    assert economy is not None and economy.is_partial
    main = flow.results_embeds(session, selection)[0]
    lignes = {f.name: f.value.split("\n")[0]
              for f in main.fields if f.name.startswith(("🥇", "🥈", "🔎", "➕", "💸"))}
    assert len(lignes) == 3
    assert all(flow.PARTIAL_HINT not in ligne for name, ligne in lignes.items()
               if name.startswith("🥇")), "le match idéal est expliqué en clair : pas de marqueur"
    marquees = [ligne for name, ligne in lignes.items() if not name.startswith("🥇")]
    assert len(marquees) == 2 and all(ligne.endswith(flow.PARTIAL_HINT) for ligne in marquees), marquees
    # Le marqueur vient APRÈS la forme de coque : la comparaison « Symétrique / Ergonomique » reste
    # alignée tout à droite (demande du propriétaire du 2026-10-11).
    assert all(ligne.split(" · ")[-2] in ("Symétrique", "Ergonomique") for ligne in marquees)


def test_la_note_du_score_partiel_ne_se_repete_pas_sur_la_ligne_du_match_ideal():
    """Quand le match idéal est au score partiel, la note longue en tient lieu : pas de marqueur en plus."""
    session, selection, (ideal, _, _) = _trois_places(None, None, Grip.PALM, 140.0, 60.0)
    assert ideal is not None and ideal.is_partial
    embeds = flow.results_embeds(session, selection)
    main = embeds[0]
    ligne = next(f.value.split("\n")[0] for f in main.fields if f.name.startswith("🥇"))
    assert flow.PARTIAL_HINT not in ligne
    note = "\n".join((embed.description or "") for embed in embeds)
    assert "Hauteur des boutons non documentée" in note

# ---------------------------------------------------------------------------
# Chemins d'échec et chemins de reprise : les seuls que la suite ne touchait pas
# (mesure du 2026-10-13 : couverture des modules du bot à 95 %, ces branches à 0 %)
# ---------------------------------------------------------------------------
def test_un_prix_absent_est_annonce_comme_non_renseigne():
    """`_price_text` ne doit jamais afficher un montant inventé ni un vide muet.

    Aucune souris du catalogue n'a de prix manquant aujourd'hui : la branche n'était donc exercée
    par aucun test. Elle dit « prix non renseigné » — l'information existe pour le membre, et le
    mode « Peu importe le prix » reste utilisable avec une souris sans prix connu.
    """
    score = SimpleNamespace(mouse=SimpleNamespace(price_eur=None, price_status="unknown"))
    assert flow._price_text(score, verified_hint=True) == "prix non renseigné"
    # Un prix présent mais non attesté porte le marqueur ; un prix vérifié n'en porte aucun.
    assert flow._price_text(SimpleNamespace(mouse=SimpleNamespace(price_eur=91.95, price_status="verified"))) == "91,95 €"
    # 2026-12-03 : un prix converti depuis les dollars porte « ≈ » et jamais « (prix non vérifié) ».
    assert flow._price_text(SimpleNamespace(mouse=SimpleNamespace(price_eur=146.46, price_status="converted")),
                            verified_hint=True) == "≈ 146,46 €"
    assert "(prix non vérifié)" in flow._price_text(
        SimpleNamespace(mouse=SimpleNamespace(price_eur=45.0, price_status="owner_spec_unverified")),
        verified_hint=True)


def test_aucun_match_classable_reste_une_reponse_honnete_et_utile():
    """Profil sans candidat (petite main, budget 10 €) : une seule carte, qui dit quoi faire.

    C'est le cas de 2 067 profils sur les 21 736 entrées distinctes de la grille complète (2 561 sur
    les 27 170 itérations d'alors, avant le dédoublonnage du 2026-10-14). Le message ne rejette la faute
    ni sur le membre ni sur des « données manquantes » : il propose les deux seules issues réelles
    (changer de gamme, élargir le budget).
    """
    session, selection, places = _trois_places(BudgetMode.CUSTOM, 10.0, Grip.PALM, 140.0, 60.0)
    assert places == (None, None, None)
    embeds = flow.results_embeds(session, selection)
    assert len(embeds) == 1
    champs = fields_of(embeds[0])
    assert "Aucun match classable" in champs
    valeur = champs["Aucun match classable"]
    assert "Essayez une autre gamme ou un budget plus élevé" in valeur
    assert embeds[0].footer.text == flow.SCORE_DISCLAIMER
    assert not [f.name for f in embeds[0].fields if "match idéal" in f.name]


def test_le_message_sans_candidat_n_accuse_pas_le_catalogue():
    """Le message doit nommer la vraie cause : les critères fournis, jamais les données des souris.

    Trouvé le 2026-10-13 (46e passe, C59) : le texte disait « aucune souris ne peut être classée avec
    les données vérifiées pour ces critères ». Or cette carte s'affiche dans trois cas réels — mesures
    hors de la plage des 36 souris, budget trop serré, gamme sans candidat — où des souris **sont**
    classables et où le catalogue n'a rien à se reprocher : le membre recevait une explication fausse,
    qui l'incitait à attendre une correction de données au lieu d'essayer une autre gamme.
    """
    # 1. Un budget trop serré (140 × 60 mm en Palm : beaucoup de souris compatibles, aucune à 10 €).
    serre = flow.FinderSession(user_id=1)
    serre.grip, serre.thenar = Grip.PALM, Thenar.MOYENNE
    serre.hand_length_mm, serre.hand_width_mm = 140.0, 60.0
    serre.budget_mode, serre.max_budget_eur = BudgetMode.CUSTOM, 10.0
    # 2. Des mesures hors de la plage du catalogue (main de 260 × 130 mm).
    hors_plage = flow.FinderSession(user_id=1)
    hors_plage.grip, hors_plage.thenar = Grip.PALM, Thenar.MOYENNE
    hors_plage.hand_length_mm, hors_plage.hand_width_mm = 260.0, 130.0
    hors_plage.budget_mode = BudgetMode.PEU_IMPORTE_PRIX

    for session in (serre, hors_plage):
        selection = flow.compute_selection(session)
        assert flow.result_slots(selection) == (None, None, None)
        assert not selection.ranked                       # aucune souris classable pour ces critères
        valeur = fields_of(flow.results_embeds(session, selection)[0])["Aucun match classable"]
        assert "Aucune souris ne peut être retenue avec ces critères." in valeur
        assert "Essayez une autre gamme ou un budget plus élevé" in valeur
        for accusation in ("données vérifiées", "illisible", "non vérifiée", "à vérifier"):
            assert accusation not in valeur, f"le message accuse le catalogue : {valeur!r}"


@pytest.mark.asyncio
async def test_un_catalogue_illisible_dit_la_vraie_raison_au_membre(monkeypatch, tmp_path):
    """La garde « catalogue illisible » du résultat n'était jamais exercée.

    Si `mouse_db.json` devient illisible entre deux clics (édition à la main, transfert
    interrompu), le membre doit lire une phrase qui dit quoi faire — jamais « erreur inattendue »,
    ni un résultat vide. Le parcours n'est pas consommé : il peut réessayer.
    """
    casse = tmp_path / "mouse_db.json"
    casse.write_text('{"pas": "une liste"', encoding="utf-8")
    monkeypatch.setattr(flow, "MOUSE_DB_PATH", casse)
    store = SessionStore(ttl_seconds=600)
    start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    inter = make_interaction(store=store)
    view = flow.BudgetView()
    select_values(view.children[0], BudgetMode.QUALITE_PRIX.value)
    await view.children[0].callback(inter)
    assert not inter.response.edit_message.await_count
    message = inter.response.send_message.await_args.args[0]
    assert "momentanément illisibles" in message
    assert "prévenez la personne qui gère le bot" in message


@pytest.mark.asyncio
async def test_le_parcours_reprend_l_etape_manquante_si_ses_reponses_ont_disparu():
    """Clic sur « Budget » après un redémarrage sans état : on reprend à l'étape manquante.

    C'est le filet qui évite une impasse (mesures perdues par expiration ou fichier d'état
    inutilisable) : la garde existait, aucun test ne la touchait.
    """
    # Prise choisie, thénar pas encore répondu : on reprend à l'étape qui manque, pas au début.
    session = flow.FinderSession(user_id=99, grip=Grip.PALM)
    inter = make_interaction()
    await flow._show_results(inter, session)
    # Le message d'origine existe encore : l'étape reprend DANS ce message (édition), sans en créer un.
    kwargs = inter.response.edit_message.call_args.kwargs
    assert kwargs["embed"].title.startswith("Étape 2")
    assert isinstance(kwargs["view"], flow.ThenarView)
    assert not inter.response.send_message.await_count

    # Thénar renseigné, mesures absentes : la reprise saute à l'étape des mesures.
    session.thenar = Thenar.MOYENNE
    inter = make_interaction()
    await flow._show_results(inter, session)
    kwargs = inter.response.edit_message.call_args.kwargs
    assert kwargs["embed"].title.startswith("Étape 3")
    assert isinstance(kwargs["view"], flow.MeasureView)


@pytest.mark.asyncio
async def test_un_message_deja_repondu_est_edite_par_original_response():
    """Après un `defer` ou une interaction déjà répondue, l'édition passe par la réponse d'origine."""
    inter = make_interaction()
    inter.edit_original_response = AsyncMock()
    inter.response.is_done = MagicMock(return_value=True)
    await flow._show_private(inter, content="texte")
    inter.edit_original_response.assert_awaited_once_with(content="texte")
    assert not inter.response.edit_message.await_count


@pytest.mark.asyncio
async def test_un_message_non_modifiable_part_dans_un_nouveau_message_prive():
    """Message supprimé par le membre : un nouveau message privé prend le relais (jamais de silence)."""
    inter = make_interaction()
    inter.response.edit_message = AsyncMock(side_effect=discord.ClientException("message supprimé"))
    await flow._show_private(inter, content="étape suivante")
    inter.response.edit_message.assert_awaited_once()
    inter.response.send_message.assert_awaited_once_with(ephemeral=True, content="étape suivante")


@pytest.mark.asyncio
async def test_show_private_ne_leve_jamais_meme_si_le_repli_echoue():
    """Dernier maillon : si le repli échoue aussi (interaction expirée), l'erreur est journalisée."""
    inter = make_interaction()
    inter.response.edit_message = AsyncMock(side_effect=discord.ClientException("supprimé"))
    inter.response.send_message = AsyncMock(side_effect=discord.ClientException("interaction expirée"))
    await flow._show_private(inter, content="texte")          # ne lève pas
    assert not inter.followup.send.await_count


@pytest.mark.asyncio
async def test_send_ephemeral_ne_leve_jamais_sur_une_interaction_morte(caplog):
    """`_send_ephemeral` promet deux choses : choisir le bon canal, et **ne jamais lever**.

    Le test ne vérifiait ni l'un ni l'autre de façon lisible (il se contentait d'appeler la fonction) :
    il ne disait pas si le message partait en privé, ni par `response` ou par `followup`, ni ce qui se
    passait quand l'interaction est morte. Les deux chemins sont désormais vérifiés, ainsi que la trace
    laissée à l'exploitant — c'est le dernier filet avant « interaction échouée » côté Discord.
    """
    # 1. Interaction vivante : la réponse part par `response`, en privé.
    vivante = make_interaction()
    await flow._send_ephemeral(vivante, "⚠️ message")
    vivante.response.send_message.assert_awaited_once()
    assert vivante.response.send_message.call_args.kwargs["ephemeral"] is True
    assert vivante.response.send_message.call_args.args[0] == "⚠️ message"
    assert not vivante.followup.send.await_count
    assert caplog.text == ""                      # rien à signaler : aucune trace pour rien

    # 2. Réponse déjà envoyée : le message part par `followup`, toujours en privé.
    apres_coup = make_interaction()
    apres_coup.response.is_done = MagicMock(return_value=True)
    await flow._send_ephemeral(apres_coup, "⚠️ message")
    apres_coup.followup.send.assert_awaited_once()
    assert apres_coup.followup.send.call_args.kwargs["ephemeral"] is True
    assert not apres_coup.response.send_message.await_count

    # 3. Interaction morte : la fonction ne lève pas, elle journalise — et ce, sur **chaque** canal.
    morte = make_interaction()
    morte.response.send_message = AsyncMock(side_effect=discord.ClientException("expirée"))
    with caplog.at_level(logging.WARNING):
        await flow._send_ephemeral(morte, "⚠️ message")
    assert "Impossible de répondre à l'interaction" in caplog.text
    morte.response.send_message.assert_awaited_once()

    caplog.clear()
    morte_apres_coup = make_interaction()
    morte_apres_coup.response.is_done = MagicMock(return_value=True)
    morte_apres_coup.followup.send = AsyncMock(side_effect=discord.ClientException("expirée"))
    with caplog.at_level(logging.WARNING):
        await flow._send_ephemeral(morte_apres_coup, "⚠️ message")
    assert "Impossible de répondre à l'interaction" in caplog.text
    morte_apres_coup.followup.send.assert_awaited_once()


# ---------------------------------------------------------------------------
# Suite de la passe de couverture (2026-10-13) : branches atteignables en vrai, jamais exercées
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_un_composant_du_parcours_sans_parcours_renvoie_la_reprise():
    """Variante de Claw, thénar et plafond de budget cliqués **hors parcours** (expiré, redémarré).

    Trois composants, un seul filet : le membre reçoit la carte « Session expirée » avec le bouton
    pour repartir, au lieu d'un clic qui ne répond pas. Seuls les menus de prise et le budget étaient
    vérifiés ; ces trois chemins-là n'étaient exercés par aucun test.
    """
    store = SessionStore(ttl_seconds=600)

    variante = make_interaction(store=store)
    await flow.ClawVariantView().children[0].callback(variante)
    thenar = make_interaction(store=store)
    await flow.ThenarView().children[0].callback(thenar)
    budget = make_interaction(store=store)
    await modal_budget("45").on_submit(budget)

    for inter in (variante, thenar, budget):
        kwargs = inter.response.send_message.call_args.kwargs
        assert kwargs["embed"].title == "⏱️ Session expirée"
        assert isinstance(kwargs["view"], flow.StartView)
        assert kwargs["ephemeral"] is True
        inter.response.edit_message.assert_not_awaited()


def test_un_resultat_sans_gamme_choisie_dit_le_classement_morphologique():
    """Mode absent (classement morphologique) : le récapitulatif ne porte pas de budget, il le DIT."""
    session, selection, (ideal, _, _) = _trois_places(None, None, Grip.PALM, 180.0, 90.0)
    assert flow._budget_text(session) == "—"
    assert "Budget" not in flow._recap(session)

    main = flow.results_embeds(session, selection)[0]
    assert "🎚️ **Classement morphologique**" in main.description
    assert "Budget" not in main.description


def test_aucun_repere_ni_conseil_n_est_invente_sur_un_parcours_incomplet():
    """Sans prise ni mesures, les blocs de conseil valent ``None`` — jamais une valeur par défaut."""
    session, _, (ideal, _, _) = _trois_places(None, None, Grip.PALM, 180.0, 90.0)

    vide = flow.FinderSession(user_id=1)
    assert flow._hand_of(vide) is None
    assert flow._dimensions_embed(vide) is None
    assert flow._buttons_guide_embed(vide) is None
    assert flow._buttons_guide_embed(vide, ideal) is None
    assert flow._why_embed(None, "peu importe") is None           # pas de match idéal : rien à expliquer

    partielle = flow.FinderSession(user_id=1, grip=Grip.PALM)     # prise connue, mesures absentes
    assert flow._hand_of(partielle) is None
    assert flow._dimensions_embed(partielle) is None
    assert flow._buttons_guide_embed(partielle) is not None      # le conseil de boutons reste possible


def test_le_titre_de_l_alternative_reste_la_place_quand_la_regle_est_appelee_seule():
    """Appel direct (outil, test) sans référence ni tolérance : titre de la place, jamais « piste »."""
    _, _, (ideal, alternative, _) = _trois_places(BudgetMode.QUALITE_PRIX, None, Grip.PALM, 180.0, 90.0)
    assert flow.alternative_slot_title(alternative, ideal) == "🥈 L'alternative"


def test_une_meme_souris_ne_produit_qu_un_seul_bouton_d_achat():
    """Garde-fou du résultat : deux fois la même souris dans la liste ⇒ un seul bouton (pas de doublon)."""
    _, _, (ideal, _, _) = _trois_places(BudgetMode.QUALITE_PRIX, None, Grip.PALM, 180.0, 90.0)
    view = flow.ResultsView([ideal, ideal], {ideal.mouse.id: "https://www.atk.store/fr-fr/products/x"})
    assert len(view.children) == 1
    assert view.children[0].url.endswith("/x")


@pytest.mark.asyncio
async def test_une_interaction_deja_repondue_recoit_l_etape_par_le_suivi():
    """Après un `defer` (réponse déjà envoyée), la suite part en message de suivi éphémère."""
    inter = make_interaction()
    inter.message = None                       # réponse déjà envoyée : plus de message d'origine
    inter.response.is_done = MagicMock(return_value=True)
    inter.followup.send = AsyncMock()
    await flow._show_private(inter, content="étape suivante")
    inter.followup.send.assert_awaited_once_with(ephemeral=True, content="étape suivante")
    assert not inter.response.edit_message.await_count

# ---------------------------------------------------------------------------
# 52e passe (2026-10-13) : les décisions jamais prises, une par une
# ---------------------------------------------------------------------------
def _mouse_du_catalogue(identifiant: str):
    """Une **souris réelle** du catalogue : ces tests ne s'inventent pas d'exemplaire."""
    from config import MOUSE_DB_PATH
    from utils.catalog import load_catalog

    return next(mouse for mouse in load_catalog(MOUSE_DB_PATH) if mouse.id == identifiant)


def _score_reel(identifiant: str, grip=Grip.PALM):
    """Un score **calculé par le vrai moteur** sur une souris réelle (main 180 × 90 mm)."""
    from utils.matcher import HandMeasure, evaluate_mouse

    return evaluate_mouse(_mouse_du_catalogue(identifiant), HandMeasure(180.0, 90.0), grip, None, None)


def _session_prete(grip=Grip.PALM, length=180.0, width=90.0, mode=BudgetMode.QUALITE_PRIX, thenar=None):
    """Un parcours complet, prêt pour le rendu du résultat."""
    session = SessionStore(ttl_seconds=600).start(1)
    session.grip, session.hand_length_mm, session.hand_width_mm = grip, length, width
    session.budget_mode = mode
    session.thenar = thenar
    return session


def test_les_reperes_de_taille_ne_montrent_que_les_cotes_documentees():
    """`_size_text` : une cote absente disparaît de la ligne — aucun « None », aucun séparateur orphelin.

    Les deux cotes sont obligatoires au catalogue aujourd'hui ; ce test verrouille le contrat du
    formateur et exerce la branche « cote absente », jamais prise jusqu'ici.
    """
    assert flow._size_text(_mouse_du_catalogue("atk_phantom_ultimate")) == \
        "long. 119,7 mm · larg. 62,5 mm (coque)"
    assert flow._size_text(SimpleNamespace(length_mm=None, width_max_mm=63.5)) == "larg. 63,5 mm (coque)"
    assert flow._size_text(SimpleNamespace(length_mm=None, width_max_mm=None)) == ""


def test_la_ligne_des_composants_ne_montre_que_ce_qui_est_documente():
    """`_components_text` : un champ absent ne s'affiche pas — et ne dit jamais « None ».

    `pulsar_x2_v3_mini` est une souris réelle dont le **MCU** n'est documenté nulle part (l'ATK U2,
    exemple d'origine, a quitté le catalogue le 2026-11-12) : sa ligne technique s'arrête à ce qui existe.
    """
    u2 = _mouse_du_catalogue("pulsar_x2_v3_mini")
    assert not u2.mcu                          # la prémisse du test : la donnée manque vraiment
    attendu = " · ".join([u2.sensor, f"{u2.polling_hz:,}".replace(",", " ") + " Hz", u2.switches])
    assert flow._components_text(u2) == attendu
    assert "None" not in flow._components_text(u2)
    assert flow._components_text(
        SimpleNamespace(sensor=None, polling_hz=None, switches=None, mcu=None)) == ""


def test_une_ligne_de_place_sans_poids_ni_forme_connus_reste_lisible():
    """Garde-fou du formateur : jamais de séparateur en double ni de champ vide quand une donnée manque.

    Trente-six souris sur trente-six ont un poids et une forme au catalogue (vérifié le 2026-10-13) :
    cette branche protège l'affichage du jour où ce ne sera plus vrai.
    """
    score = SimpleNamespace(total=30, is_partial=False,
                            mouse=SimpleNamespace(label="Souris sans fiche", price_eur=59.95,
                                                  price_status="verified", weight_g=None, shape=None))

    assert flow._slot_text(score) == "**Souris sans fiche** · 59,95 € · **75 %**"


def test_le_mode_prix_libre_sans_composants_documentes_ne_pose_pas_de_ligne_technique():
    """« Peu importe le prix » ajoute la petite ligne des composants… quand il y en a.

    Sans composant documenté, la ligne de prix reste seule : pas de « ⚙️ » orphelin.
    """
    score = SimpleNamespace(total=30, is_partial=False,
                            mouse=SimpleNamespace(label="Souris muette", price_eur=59.95,
                                                  price_status="owner_spec_unverified", weight_g=54.0,
                                                  shape="Symmetrical", sensor=None, polling_hz=None,
                                                  switches=None, mcu=None))

    ligne = flow._slot_text(score, BudgetMode.PEU_IMPORTE_PRIX)
    assert ligne == ("**Souris muette** · 54 g · **75 %** · Symétrique\n"
                     "-# 💰 59,95 € (prix non vérifié) — sans effet sur ce classement")
    assert "⚙️" not in ligne


def test_un_resultat_a_une_seule_place_n_affiche_pas_de_lignes_vides():
    """Cas réel (1 086 profils de la grille complète) : un seul candidat classable.

    La carte ne porte alors que le match idéal — ni alternative, ni économie, ni champ vide. Les deux
    branches « place absente » du rendu n'étaient jamais exercées.
    """
    ideal = _score_reel("atk_phantom_ultimate")
    choix = selection.select([ideal], BudgetMode.QUALITE_PRIX, top_n=3)

    assert flow.result_slots(choix) == (ideal, None, None)
    embeds = flow.results_embeds(_session_prete(), choix)
    assert [f.name for f in embeds[0].fields] == ["🥇 Le match idéal"]
    assert embeds[0].description.startswith("✋ **Paume**")



def test_une_souris_sans_hauteur_de_boutons_connue_garde_le_dessin_du_conseil(monkeypatch):
    """Boutons « Inconnu » : le dessin reste celui du CONSEIL, et la phrase dit que la donnée manque.

    Avant le 2026-11-11, l'image de tête suivait la souris retenue : sans hauteur de boutons documentée,
    aucune image n'était posée en Fingertip. Le dessin illustre désormais le conseil de la prise
    (« Boutons moyens », premier niveau conseillé du bout des doigts) : il ne dépend plus d'une donnée
    absente, et rien n'est deviné sur la souris — la phrase l'écrit. `atk_u2_mini` est une souris réelle
    dont les boutons sont « Inconnu » (cas de treize souris du catalogue en Fingertip).
    """
    monkeypatch.setattr("config.IMAGES_BASE_URL", "https://cdn.aze.test/illustrations/")
    score = _score_reel("atk_u2_mini", grip=Grip.FINGERTIP)
    assert score.mouse.button_height == "Inconnu"

    choix = selection.select([score], BudgetMode.QUALITE_PRIX, top_n=3)
    embeds = flow.results_embeds(_session_prete(grip=Grip.FINGERTIP), choix)
    boutons = embeds[-1]
    assert boutons.title == "🖱️ La hauteur des boutons"
    assert "T03_boutons_moyens" in boutons.image.url
    assert "hauteur des boutons non documentée" in boutons.description
    assert "boutons **" not in boutons.description          # aucune hauteur n'est attribuée à la souris



def test_le_fichier_des_images_n_est_lu_que_pour_les_blocs_illustres(monkeypatch):
    """Une lecture d'`images.json` par bloc illustré, aucune pour les deux blocs sans image.

    Il n'y a **aucun cache** dans le projet (une image se change à chaud) : chaque lecture compte. Le
    contrôle d'origine (2026-10-13, 52e passe) gardait une lecture inutile hors de la recommandation ;
    depuis le 2026-11-11 la recommandation et le bloc « Pourquoi ce choix ? » ne portent plus d'image,
    donc ne lisent rien. Le compte ne dépend pas de la souris retenue (boutons documentés ou non).
    """
    appels = []
    vrai = flow.load_image_urls

    def compte(path, base_url=None):
        appels.append(path)
        return vrai(path, base_url)

    monkeypatch.setattr(flow, "load_image_urls", compte)

    def lectures(identifiant: str, grip: Grip, thenar=None) -> int:
        appels.clear()
        score = _score_reel(identifiant, grip=grip)
        choix = selection.select([score], BudgetMode.QUALITE_PRIX, top_n=3)
        flow.results_embeds(_session_prete(grip=grip, thenar=thenar), choix)
        return len(appels)

    # Fingertip : repères de taille et hauteur des boutons, que les boutons soient documentés ou non.
    assert lectures("atk_a9_plus", Grip.FINGERTIP) == 2
    assert lectures("atk_u2_mini", Grip.FINGERTIP) == 2
    # Paume, thénar moyen : repères, arrière étroit, bosse, boutons.
    assert lectures("atk_phantom_ultimate", Grip.PALM, Thenar.MOYENNE) == 4


def test_le_resultat_complet_porte_toujours_les_deux_blocs_d_explication():
    """Pourquoi deux gardes du rendu ne peuvent pas être fausses — dites ici plutôt que supposées.

    `results_embeds` sort plus tôt quand la prise ou les mesures manquent : au moment de construire les
    blocs, `_why_embed`, `_dimensions_embed` et `_buttons_guide_embed` ne peuvent donc **jamais**
    renvoyer ``None`` (match idéal trouvé + prise connue + mesures saisies). Vérifié sur les trois
    prises, avec les vraies souris du catalogue.
    """
    for grip in Grip:
        session = _session_prete(grip=grip)
        selection = flow.compute_selection(session)
        titres = [embed.title for embed in flow.results_embeds(session, selection)]
        assert "🧭 Pourquoi ce choix ?" in titres, grip
        assert "📐 Vos repères de taille" in titres, grip
        assert "🖱️ La hauteur des boutons" in titres, grip


@pytest.mark.asyncio
async def test_rechoisir_la_meme_prise_ne_remet_pas_a_zero_le_thenar():
    """Le membre revalide la prise qu'il avait déjà choisie (branche jamais prise du sélecteur).

    Changer de prise remet à zéro la variante et le thénar — ils en dépendent. Revalider la **même**
    prise ne doit rien effacer : sinon un simple retour en arrière ferait perdre les réponses.
    """
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, 99, grip=Grip.CLAW, length=180, width=90,
                        thenar=Thenar.GRANDE, variant=ClawVariant.RELACHEE)
    inter = make_interaction(store=store)
    view = flow.GripView()

    select_values(view.children[0], "claw")            # la même prise
    await view.children[0].callback(inter)
    assert (session.grip, session.thenar, session.claw_variant) == (
        Grip.CLAW, Thenar.GRANDE, ClawVariant.RELACHEE)

    select_values(view.children[0], "palm")            # une autre prise : les dépendances tombent
    await view.children[0].callback(inter)
    assert (session.grip, session.thenar, session.claw_variant) == (Grip.PALM, None, None)


def test_le_recapitulatif_ne_montre_que_les_reponses_deja_donnees():
    """`_recap` : une ligne de rappel, jamais de trou comblé par une valeur par défaut.

    Au tout début du parcours, aucune réponse n'existe : le rappel doit être vide plutôt qu'afficher
    « prise inconnue » ou des mesures inventées (branche « rien de répondu », jamais prise jusqu'ici).
    """
    vierge = SessionStore(ttl_seconds=600).start(1)
    assert flow._recap(vierge) == ""

    vierge.grip = Grip.PALM
    vierge.hand_length_mm, vierge.hand_width_mm = 175.0, 82.5
    assert flow._recap(vierge) == "✋ **Paume**  •  📏 **175 × 82,5 mm**"


def test_un_bloc_qui_ne_peut_pas_etre_construit_ne_ressert_pas_de_renvoi_mort(monkeypatch):
    """Gardes défensives de `results_embeds` : les trois branches « bloc absent ».

    Le test précédent prouve qu'aujourd'hui ces branches ne peuvent pas s'ouvrir (prise connue +
    mesures saisies ⇒ les trois blocs existent toujours). Celui-ci verrouille le comportement du
    **rendu** pour le jour où un bloc déclinera de se construire — p. ex. une nouvelle règle qui
    supprime l'explication du choix : la carte ne doit pas garder un renvoi vers un bloc absent. C'est
    exactement le défaut corrigé le 2026-10-13 (le pied de message renvoyait à « Comment lire ce
    résultat », un bloc disparu depuis le 2026-10-11).
    """
    session = _session_prete()
    selection = flow.compute_selection(session)

    monkeypatch.setattr(flow, "_why_embed", lambda *a, **k: None)
    monkeypatch.setattr(flow, "_dimensions_embed", lambda *a, **k: None)
    monkeypatch.setattr(flow, "_buttons_guide_embed", lambda *a, **k: None)
    embeds = flow.results_embeds(session, selection)

    titres = [embed.title for embed in embeds]
    assert "🧭 Pourquoi ce choix ?" not in titres
    assert "📐 Vos repères de taille" not in titres
    assert "🖱️ La hauteur des boutons" not in titres
    assert flow.EXPLANATION_REFERENCE not in embeds[-1].footer.text, (
        "le pied de message renvoie au bloc « 🧭 Pourquoi ce choix ? », qui n'existe plus")

    # Retour à la normale : les trois blocs reviennent, avec le renvoi dans le pied de message.
    monkeypatch.undo()
    retour = flow.results_embeds(session, selection)
    revenus = [embed.title for embed in retour]
    assert "🧭 Pourquoi ce choix ?" in revenus
    assert "📐 Vos repères de taille" in revenus and "🖱️ La hauteur des boutons" in revenus
    assert flow.EXPLANATION_REFERENCE in retour[-1].footer.text


def test_le_renvoi_du_pied_ne_s_affiche_que_quand_l_explication_est_presente():
    """Le pendant du test précédent, dans l'autre sens : bloc présent ⇒ renvoi présent."""
    session = _session_prete()
    selection = flow.compute_selection(session)
    embeds = flow.results_embeds(session, selection)
    assert flow.EXPLANATION_REFERENCE in embeds[-1].footer.text



def test_un_budget_trop_bas_donne_le_prix_de_la_moins_chere_des_souris_notees():
    """80e passe (2026-10-15) : les 2 067 profils sans résultat de la grille sont tous des budgets
    personnalisés trop bas. « Essayez un budget plus élevé » ne disait pas lequel : la carte nomme
    désormais la moins chère des souris notées pour cette main, avec son prix et son pourcentage."""
    store = SessionStore(ttl_seconds=600)
    session = start_for(store, grip=Grip.PALM, length=180.0, width=90.0, thenar=Thenar.MOYENNE)
    session.budget_mode, session.max_budget_eur = BudgetMode.CUSTOM, 10.0
    carte = flow.results_embeds(session, flow.compute_selection(session))[0].fields[0]
    assert carte.name == "Aucun match classable"
    # Relevé des boutiques du 2026-12-08 : la V3 est passée à 17,95 €, la R1 (15,95 €) est la moins chère.
    assert carte.value.endswith("La moins chère des souris notées pour votre main : "
                                "**VXE Dragonfly R1 / R1 Pro** à **15,95 €** (63 %).")
    # Hors budget personnalisé, la phrase n'a pas de sens : elle n'est jamais ajoutée.
    session.budget_mode, session.max_budget_eur = BudgetMode.ECONOMIQUE, None
    assert flow._piste_hors_budget(session) == ""
