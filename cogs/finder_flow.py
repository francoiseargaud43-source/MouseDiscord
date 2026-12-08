"""Flux Discord du Mouse Shape Finder : message persistant, étapes éphémères, modals, résultat.

CONFIDENTIALITÉ (tests : tests/test_flow.py, tests/test_privacy.py ; contrôle statique :
tools/privacy_scan.py, testé par tests/test_privacy_scan.py ; limites : docs/audit/AUDIT_CONFIDENTIALITE.md) :
- seul le message d'accueil ``StartView`` est public ; il ne fait qu'ouvrir un parcours privé ;
- toutes les autres réponses sont éphémères : ``send_message(ephemeral=True)``, ``followup.send(ephemeral=True)``
  ou ``edit_message`` sur le message éphémère du parcours ;
- chaque action n'agit que sur le parcours vivant du membre qui clique (identifiant Discord) :
  aucun composant ne peut atteindre le parcours de quelqu'un d'autre.

DURABILITÉ (2026-10-12, après le signalement « le bot cherche dans le vide et dit que ce n'est plus
possible, il faut tout recommencer ») :
- tous les composants des étapes portent des identifiants FIXES, sans délai, et sont enregistrés au
  démarrage (``persistent_views``, appelé par ``bot.py``) : ils continuent de fonctionner après un
  redémarrage du bot. Avant, chaque vue portait un identifiant tiré au hasard : après un
  redémarrage (ou au bout d'une heure), un clic dans une étape n'était plus reconnu par le bot et
  Discord affichait « interaction échouée » — le parcours était à recommencer ;
- les parcours en cours sont conservés dans ``state/sessions.json`` (voir ``utils/session.py``) :
  une mise à jour du bot ne fait plus perdre un questionnaire commencé ;
- ``step_for`` est le SEUL endroit qui décide de l'étape affichée, d'après les réponses déjà
  enregistrées : un clic rejoué ou un ancien message rouvrent le questionnaire là où il en était ;
- toute erreur inattendue est tracée dans le journal ET expliquée à l'utilisateur (``on_error``) ;
  aucune interaction ne reste sans réponse.

Parcours (table ``STEP_NUMBERS``) : prise -> [type de griffe, en Claw seulement] -> [thénar, sauf en Fingertip]
-> mesures de la main -> budget, soit 4 étapes en Palm, 5 en Claw, 3 en Fingertip. Le choix des trois
souris montrées est un calcul pur, hors de ce module (``utils/slots.py``). Le thénar sert à lire l'arrière
de la souris : **conseil indicatif**,
sans aucun effet sur le score (règle « zéro effet » du MASTER_PROMPT §7.6 : le barème est strictement le
même quel que soit le thénar déclaré). Le mécanisme d'ajustement borné existe mais est en pause, valeurs
neutres (``THENAR_WIDTH_ADJUSTMENT`` dans utils/matcher.py ; méthode : docs/REVERSE_ENGINEERING_OBLIVITY.md).

CHARTE AZEMOUSE (voir docs/REPORTE_DESIGN.md) :
- **Bordeaux #8A2342** = couleur latérale de tous les embeds (identité) ; seul « session expirée » reste orange ;
- **Nuit #0B1220 / Encre #070B14** portent le fond des illustrations (``assets/illustrations/T*.png``) ;
- **Étincelle #F0C43C** est un highlight présent uniquement dans les images (jamais en aplat) ;
- **Crème #F6F1EA** n'apparaît que dans les illustrations, jamais dans un embed.
Limites Discord prises en compte : pas de police personnalisée dans le texte natif (hiérarchie rendue par le
Markdown), une seule image par embed, 25 champs maximum, 5 boutons par rangée, 1024 caractères par champ.
Le résultat est UN message : la recommandation (trois places, sans image), puis les blocs d'explication —
pourquoi ce choix, repères de taille, arrière, type de griffe, bosse, boutons —, de 4 à 7 blocs selon la
prise. Jamais les points internes du barème.

LES MOTS ET LES IMAGES (2026-11-11, demande du propriétaire : « l'ordre des images n'est pas logique
suivant l'écriture ») :
- un texte emploie les mots écrits sur l'illustration placée dessous, dans le même ordre : « Paume »,
  « Griffe », « Bout des doigts » (T09) ; « Griffe relâchée », « Griffe agressive », « Griffe pince »
  (T16, T04–T06) ; « Bosse centrale / avant / arrière » ; « Boutons hauts / moyens / bas ». Les noms
  anglais d'usage (Palm, Claw, Fingertip) ne sont cités qu'à l'étape 1, entre parenthèses ;
- une image suit toujours le texte qu'elle illustre : un bloc ne porte qu'un sujet, donc qu'une image,
  et la recommandation, en tête, n'en porte aucune ;
- dans un bloc de conseil, le dessin montre toujours une forme CONSEILLÉE pour la prise ; ce que porte
  la souris retenue est dit dans la phrase, à côté.
"""
from __future__ import annotations

import logging
from typing import Mapping, Sequence

import discord

from config import (CODES_PROMO_PATH, COMMERCIAL_LINKS_PATH, COMPTEURS_PATH, IMAGES_CONFIG_PATH, MOUSE_DB_PATH,
                    SESSION_TTL_SECONDS, VERSIONS_PATH)
from utils.achat import CodePromo, ligne_achat, load_codes, texte_visible
from utils.compteurs import COMMENCES, RESULTATS, compter
from utils.assets import load_image_urls
from utils.catalog import CatalogError, load_catalog, load_commercial_links
from utils.versions import Gamme, load_versions
from utils.versions import champs as versions_champs
from utils.matcher import (
    LENGTH_PTS_IN_RANGE,
    MAX_SCORE,
    WIDTH_PTS_IN_RANGE,
    MouseScore,
    compatibility_percent,
    compute_target_ranges,
    evaluate_mouse,
)
from utils.models import (
    BUDGET_LABELS,
    CLAW_VARIANT_LABELS,
    ClawVariant,
    GRIP_LABELS,
    GRIP_NAMES,
    THENAR_LABELS,
    BudgetMode,
    Grip,
    HandMeasure,
    Thenar,
)
from utils.selection import Selection, select
# Le choix des trois places est un calcul pur, sans Discord : il vit dans ``utils/slots.py``. Ses noms
# restent accessibles ici (``finder_flow.result_slots``…) pour les outils de mesure et les tests.
from utils.slots import (EQUAL_TITLE, alternative_slot_title, equal_choices, mode_tolerance, result_slots,
                         third_slot_title)
from utils.session import LOOKUP_OK, FinderSession
from utils.validation import InputError, parse_budget, parse_hand_measures

log = logging.getLogger(__name__)

START_CUSTOM_ID = "mouse_finder:start"

# Identifiants FIXES des composants d'étapes (voir DURABILITÉ en tête de fichier) : ils ne doivent
# jamais changer, sinon les messages déjà affichés chez les membres deviendraient muets.
GRIP_CUSTOM_ID = "mouse_finder:grip"
CLAW_VARIANT_CUSTOM_ID = "mouse_finder:claw_variant"
THENAR_CUSTOM_ID = "mouse_finder:thenar"
MEASURE_CUSTOM_ID = "mouse_finder:measures"
BUDGET_CUSTOM_ID = "mouse_finder:budget"
MEASURE_MODAL_CUSTOM_ID = "mouse_finder:measures_modal"
BUDGET_MODAL_CUSTOM_ID = "mouse_finder:budget_modal"

# --- Palette AzeMouse (voir docs/REPORTE_DESIGN.md §4) ---------------------
# Seule la couleur des embeds vit ici : le bordeaux de la charte et l'orange de l'exception.
# Le reste de la palette (nuit #0B1220, encre #070B14, étincelle #F0C43C) habite les **images** T15
# et le tableau §4 du design — deux constantes mortes le recopiaient ici sans que rien ne les lise
# (« utilisées par le rendu d'aperçu » était faux : le rendu ne les a jamais importées) ; retirées le
# 2026-10-14. Le liseré de l'aperçu, lui, prend désormais BORDEAUX à la source.
BORDEAUX = discord.Color.from_rgb(138, 35, 66)   # #8A2342 Bordeaux — couleur latérale des embeds
COLOR = BORDEAUX
COLOR_EXPIRED = discord.Color.orange()           # seule exception à la charte (session expirée)

SCORE_DISCLAIMER = (
    "Score géométrique provisoire : ni une probabilité d'achat ni une validation biomécanique."
)
# Renvoi vers un bloc qui EXISTE. Le pied de page est posé sur le dernier bloc du message, et le bloc
# « Pourquoi ce choix ? » est le deuxième : la phrase ne dit donc aucune direction (« plus bas » était
# faux, et le bloc « Comment lire ce résultat » n'existe plus depuis le 2026-10-11). Correction
# autorisée par le propriétaire le 2026-10-13 (point ouvert C27).
EXPLANATION_REFERENCE = " Le calcul est expliqué dans le bloc « 🧭 Pourquoi ce choix ? »."
# Marqueur des souris au score partiel (hauteur des boutons non documentée, décision du propriétaire du
# 2026-10-13) : la note longue n'existe que dans le bloc « 🧭 Pourquoi ce choix ? », écrit pour le
# MATCH IDÉAL seul — les 2e et 3e places portent donc ce marqueur discret à la fin de leur ligne.
PARTIAL_HINT = "boutons non documentés"
BUTTON_LABEL_MAX = 80

# Affichage : les positions de bosse et les hauteurs de boutons portent EXACTEMENT les mots des
# illustrations (« Bosse centrale », « Bosse avant », « Bosse arrière », « Boutons moyens »…) : le membre
# lit le même mot dans la phrase et sur le dessin. Le catalogue garde ses valeurs anglaises.
HUMP_DISPLAY = {
    "Front": "avant",
    "Mid-Front": "centre-avant",
    "Mid": "centrale",
    "Mid-Rear": "centre-arrière",
    "Rear": "arrière",
}
BUTTON_DISPLAY = {"High": "hauts", "Mid": "moyens", "Low": "bas"}
# La prise dans une phrase : « prise en griffe bien soutenue », « en paume, les formes… ».
GRIP_PHRASES = {Grip.PALM: "en paume", Grip.CLAW: "en griffe", Grip.FINGERTIP: "du bout des doigts"}

# Conseils de forme par prise (vidéo Oblivity et outil de référence) : ils servent aux blocs de
# conseil du résultat, jamais au calcul — voir docs/REPORTE_DESIGN.md §9.
HUMP_GUIDE = {
    Grip.PALM: ("centrale ou avant",
                "la bosse suit l'arche naturelle de la paume : la main repose à plat, le poignet reste libre."),
    Grip.CLAW: ("centrale ou arrière",
                "la bosse soutient l'arche transverse de la main et garde les doigts arqués."),
}
# Bosse conseillée selon le type de griffe déclaré (l'outil de référence en distingue trois).
CLAW_HUMP_GUIDE = {
    ClawVariant.RELACHEE: ("arrière marquée",
                           "l'arrière de la souris vient remplir la paume : appui franc, main stable."),
    ClawVariant.AGGRESSIVE: ("centrale marquée",
                             "l'appui se fait au-dessus du milieu de la souris, les doigts restent arqués."),
    ClawVariant.PINCEE: ("arrière, flancs peu bombés",
                         "l'auriculaire se pose plus loin, sur un flanc plat : la souris reste « pincée »."),
}
# Forme de coque conseillée selon la prise (la forme de la souris retenue est citée à côté).
SHAPE_GUIDE = {
    Grip.PALM: ("en paume, les formes **symétriques** comme **ergonomiques** conviennent ; "
                "une forme **ergonomique** épouse un peu mieux l'arche de la main."),
    Grip.CLAW: ("en griffe, les formes **symétriques** conviennent aux trois types de griffe "
                "(une ergonomique basse peut aussi faire l'affaire)."),
}
SHAPE_DISPLAY = {"Symmetrical": "symétrique", "Ergonomic": "ergonomique", "Inconnu": "non vérifiée"}
# Forme affichée en bout de ligne du match idéal / de l'alternative (demande du propriétaire) :
# « tout à droite », lisible d'un coup d'œil. Forme non vérifiée = rien plutôt qu'une mention inutile.
SHAPE_LINE_LABELS = {"Symmetrical": "Symétrique", "Ergonomic": "Ergonomique"}
BUTTON_GUIDE = {
    Grip.PALM: ("hauts",
                "les doigts reposent à plat : des boutons hauts évitent de tirer sur les tendons."),
    Grip.CLAW: ("bas",
                "les doigts restent relâchés : des boutons hauts les obligeraient à tirer vers l'arrière."),
    Grip.FINGERTIP: ("moyens à bas",
                     "des boutons hauts poussent les doigts vers le haut et tendent les tendons."),
}
# Illustration d'un bloc de conseil : le dessin montre TOUJOURS une forme conseillée pour la prise, et
# son libellé (« Bosse centrale », « Boutons bas »…) est un mot de la phrase placée au-dessus. Quand
# deux formes sont conseillées (« centrale ou avant »), le dessin est celle que porte le match idéal ;
# à défaut, la première de la liste. Les listes reprennent les règles du barème (``HUMP_IDEAL`` et
# ``BUTTON_IDEAL`` dans utils/matcher.py) : tests/test_flow.py vérifie qu'elles ne s'en écartent pas.
HUMP_IMAGES = {"Front": "illustration_hump_front", "Mid": "illustration_hump_mid",
               "Rear": "illustration_hump_rear"}
BUTTON_IMAGES = {"High": "illustration_buttons_high", "Mid": "illustration_buttons_mid",
                 "Low": "illustration_buttons_low"}
HUMP_ADVISED = {Grip.PALM: ("Mid", "Front"), Grip.CLAW: ("Rear", "Mid")}
CLAW_HUMP_ADVISED = {ClawVariant.RELACHEE: ("Rear",), ClawVariant.AGGRESSIVE: ("Mid",),
                     ClawVariant.PINCEE: ("Rear",)}
BUTTONS_ADVISED = {Grip.PALM: ("High",), Grip.CLAW: ("Low",), Grip.FINGERTIP: ("Mid", "Low")}

# Étape 1 : (prise, ce que fait la main — texte de l'étape, résumé du menu). L'ORDRE est celui de
# l'illustration T09 (Paume, Griffe, Bout des doigts) : on lit de haut en bas ce qu'on voit de gauche
# à droite. Le nom affiché vient de ``GRIP_NAMES``, le nom anglais d'usage de ``GRIP_LABELS``.
GRIP_OPTIONS = (
    (Grip.PALM, "toute la paume repose sur la souris, les doigts à plat.",
     "Toute la paume repose sur la souris"),
    (Grip.CLAW, "seul le bas de la paume touche la souris, les doigts sont arqués.",
     "Bas de la paume posé, doigts arqués"),
    (Grip.FINGERTIP, "la paume ne touche pas la souris : seuls les doigts la tiennent.",
     "La paume ne touche pas la souris"),
)
# Étape de l'éminence thénar : l'ordre est celui de l'illustration T10 (Petite, Moyenne, Grande).
THENAR_OPTIONS = (
    (Thenar.PETITE, "Petite", "Coussinet peu développé"),
    (Thenar.MOYENNE, "Moyenne", "Coussinet dans la moyenne"),
    (Thenar.GRANDE, "Grande", "Coussinet bien développé"),
)
# Étape « type de griffe », posée UNIQUEMENT en Griffe (méthode Oblivity : trois façons de tenir la
# souris) : (type, ce que fait la main — texte de l'étape, résumé du menu). L'ordre est celui de
# l'illustration T16 ; les noms viennent de ``CLAW_VARIANT_LABELS``, ceux des pastilles.
CLAW_VARIANT_OPTIONS = (
    (ClawVariant.RELACHEE, "doigts légèrement arqués, la paume bien posée sur l'arrière de la souris.",
     "Doigts légèrement arqués, paume posée à l'arrière"),
    (ClawVariant.AGGRESSIVE, "doigts très arqués, la paume touche à peine la souris.",
     "Doigts très arqués, la paume touche à peine"),
    (ClawVariant.PINCEE, "souris pincée entre le pouce et l'auriculaire, posé plus en arrière sur le flanc.",
     "Souris pincée entre le pouce et l'auriculaire"),
)
# Résultat, bloc du type de griffe déclaré : sa photo (T04–T06). Le texte du bloc reprend la phrase de
# l'étape ; la bosse attendue, elle, est décrite une seule fois, dans CLAW_HUMP_GUIDE.
CLAW_VARIANT_IMAGES = {
    ClawVariant.RELACHEE: "illustration_grip_relaxed",
    ClawVariant.AGGRESSIVE: "illustration_grip_aggressive",
    ClawVariant.PINCEE: "illustration_grip_pincer",
}
BUDGET_OPTIONS = (
    (BudgetMode.ECONOMIQUE, "Économique", "La moins chère des souris adaptées à votre main"),
    (BudgetMode.QUALITE_PRIX, "Rapport qualité/prix", "Le meilleur compromis entre la forme et le prix"),
    (BudgetMode.HAUT_DE_GAMME, "Haut de gamme", "Les performances documentées les plus élevées"),
    (BudgetMode.PEU_IMPORTE_PRIX, "Peu importe le prix",
     "La forme la plus adaptée, puis les composants les plus récents"),
    (BudgetMode.CUSTOM, "Budget personnalisé", "Vous fixez un prix maximum en euros"),
)
# Libellés courts utilisés dans le récapitulatif (le catalogue garde ses libellés complets).
BUDGET_RECAP_LABELS = {mode: label for mode, label, _ in BUDGET_OPTIONS}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
async def _send_ephemeral(interaction: discord.Interaction, content: str | None = None, *,
                          embed: discord.Embed | None = None,
                          view: discord.ui.View | None = None) -> None:
    """Envoie un message éphémère, en tenant compte de l'état de la réponse.

    Ne lève jamais d'exception : si l'interaction a expiré, l'erreur est journalisée seulement.
    """
    try:
        if interaction.response.is_done():
            await interaction.followup.send(content, embed=embed, ephemeral=True, view=view)
        else:
            await interaction.response.send_message(content, embed=embed, ephemeral=True, view=view)
    except (discord.HTTPException, discord.ClientException) as exc:
        log.warning("Impossible de répondre à l'interaction (expirée ?) : %s", exc)


def _expired_text() -> str:
    """Explique l'expiration avec le vrai délai (aucune durée inventée) et propose la reprise."""
    minutes = max(1, round(SESSION_TTL_SECONDS / 60))
    return (
        f"⏱️ **Ce parcours a expiré** (plus de {minutes} min sans réponse) : pour votre "
        "confidentialité, les réponses ne sont pas conservées.\n\n"
        "Appuyez sur le bouton ci-dessous pour repartir du début : le questionnaire se relance "
        "ici, sans rien chercher dans le salon."
    )


async def _current_session(interaction: discord.Interaction) -> FinderSession | None:
    """Parcours vivant du membre qui clique ; sinon message clair AVEC le bouton de reprise.

    Le rattachement se fait par l'identifiant Discord : un composant ne peut jamais atteindre le
    parcours d'un autre membre (aucune donnée de parcours ne circule dans le message).
    """
    session, status = interaction.client.sessions.current(interaction.user.id)
    if status == LOOKUP_OK and session is not None:
        return session
    # Raison affichée (le délai réel, jamais un texte vague) ET reprise immédiate dans le message.
    await _send_ephemeral(interaction, _expired_text(), embed=expired_embed(), view=StartView())
    return None


def _remember(interaction: discord.Interaction) -> None:
    """Enregistre l'état du parcours tout de suite, après chaque réponse.

    Sans cet appel, une réponse donnée juste avant un redémarrage du bot serait perdue (le fichier
    d'état n'aurait que l'état précédent). L'écriture est atomique et ne peut pas faire échouer le
    parcours : toute erreur de disque est journalisée par le magasin de sessions.
    """
    interaction.client.sessions.save()


async def _handle_unexpected_error(interaction: discord.Interaction, error: Exception) -> None:
    """Dernier filet de sécurité : l'erreur est tracée en entier, l'utilisateur est prévenu.

    Sans ce filet, Discord affiche « interaction échouée » et le membre croit le bot cassé.
    """
    log.exception("Erreur inattendue dans le parcours : %s", error, exc_info=error)
    await _send_ephemeral(
        interaction,
        "⚠️ **Une erreur inattendue est survenue.** Rien n'est perdu : refaites l'action, et si cela "
        "se reproduit, relancez le test depuis le bouton **Start Mouse Shape Finder** du salon.",
    )


async def _show_private(interaction: discord.Interaction, **kwargs) -> None:
    """Affiche une étape ou un résultat en PRIVÉ.

    Cas normal : remplace le message éphémère d'origine (bouton, menu ou modal lancé depuis ce message).
    Repli 1 : Discord ne fournit pas le message d'origine (modal non lié à un composant).
    Repli 2 : l'édition est refusée (message supprimé par le membre, interaction déjà répondue) :
    un nouveau message éphémère est alors envoyé. Dans tous les cas, rien n'est publié dans le salon
    et l'utilisateur n'est jamais laissé sans réponse.
    """
    if interaction.message is not None:
        try:
            if interaction.response.is_done():
                await interaction.edit_original_response(**kwargs)
            else:
                await interaction.response.edit_message(**kwargs)
            return
        except (discord.HTTPException, discord.ClientException) as exc:
            log.warning("Message du parcours non modifiable (%s) : envoi d'un nouveau message privé.", exc)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(ephemeral=True, **kwargs)
        else:
            await interaction.response.send_message(ephemeral=True, **kwargs)
    except (discord.HTTPException, discord.ClientException) as exc:
        log.warning("Affichage privé impossible : %s", exc)


def _image(embed: discord.Embed, key: str) -> discord.Embed:
    """Attache l'illustration de ``key`` (assets/images.json) si une URL https est disponible."""
    url = load_image_urls(IMAGES_CONFIG_PATH).get(key)
    if url:
        embed.set_image(url=url)
    return embed


def _num(value: float, decimals: int = 0) -> str:
    """Nombre à la française : virgule décimale, sans zéro inutile (« 118,8 », « 59,95 », « 127 »)."""
    return (f"{value:.{decimals}f}" if decimals else f"{value:g}").replace(".", ",")


def _mm(value: float) -> str:
    """« 127 mm » plutôt que « 127.0 mm » (lisibilité mobile)."""
    return f"{_num(value)} mm"


def _size_text(mouse) -> str:
    parts = []
    if mouse.length_mm is not None:
        parts.append(f"long. {_mm(mouse.length_mm)}")
    if mouse.width_max_mm is not None:
        parts.append(f"larg. {_mm(mouse.width_max_mm)} (coque)")
    return " · ".join(parts)


# Numéro d'étape par type, selon la prise : Claw insère « claw_variant » en 2, Fingertip saute le thénar.
# Les clés sont EXACTEMENT les valeurs de ``step_kind()`` : c'est ce qui permet de numéroter l'étape
# courante sans table parallèle (défaut trouvé le 2026-10-13 : la table disait « variant » là où
# ``step_kind`` disait « claw_variant », et le titre de cette étape écrivait son numéro en dur).
# Cette table est la SEULE source des numéros d'étapes : le total affiché (« Étape n/N ») en est le
# plus grand numéro, il n'est pas réécrit ailleurs (même famille de défaut, corrigée en C42).
STEP_NUMBERS = {
    Grip.PALM: {"grip": 1, "thenar": 2, "measure": 3, "budget": 4},
    Grip.CLAW: {"grip": 1, "claw_variant": 2, "thenar": 3, "measure": 4, "budget": 5},
    Grip.FINGERTIP: {"grip": 1, "measure": 2, "budget": 3},
}

# L'étape « prise » ouvre tous les parcours : c'est le numéro que la table lui donne pour les trois
# prises. Elle n'affiche pas de dénominateur, la prise n'étant pas encore connue (voir grip_step_embed).
GRIP_STEP_NUMBER = STEP_NUMBERS[Grip.PALM]["grip"]


def _step_number(kind: str, session_or_grip) -> int:
    """Numéro de l'étape demandée pour cette prise.

    Une étape qui n'existe pas pour la prise (le thénar en Fingertip, la variante de Claw hors Claw)
    n'a pas de numéro : le dire clairement plutôt que de laisser remonter un ``KeyError`` muet, qui
    ne dit ni la prise ni l'étape fautive.
    """
    grip = getattr(session_or_grip, "grip", session_or_grip)
    numeros = STEP_NUMBERS.get(grip)
    if numeros is None or kind not in numeros:
        prise = grip.label if isinstance(grip, Grip) else repr(grip)
        etapes = ", ".join(numeros) if numeros else "aucune"
        raise ValueError(f"Étape « {kind} » inexistante en {prise} (étapes de cette prise : {etapes}).")
    return numeros[kind]


def _steps_total(session_or_grip) -> int:
    """Nombre d'étapes de la prise : le plus grand numéro de ``STEP_NUMBERS``.

    Dérivé de la table, jamais écrit en clair : ajouter ou retirer une étape dans ``STEP_NUMBERS``
    suffit alors à corriger le « /N » affiché. Un total écrit en dur formait une seconde table — et un
    total faux reste plausible, donc invisible (même famille de défaut que C41).
    """
    grip = getattr(session_or_grip, "grip", session_or_grip)
    numeros = STEP_NUMBERS.get(grip)
    if not numeros:
        prise = grip.label if isinstance(grip, Grip) else repr(grip)
        raise ValueError(f"Prise « {prise} » : aucune étape déclarée, donc aucun total à afficher.")
    return max(numeros.values())


def _step_title(index: int, session_or_grip, label: str) -> str:
    return f"Étape {index}/{_steps_total(session_or_grip)} — {label}"


def _budget_text(session: FinderSession) -> str:
    if session.budget_mode is BudgetMode.CUSTOM and session.max_budget_eur is not None:
        return f"Budget max {_num(session.max_budget_eur, 2)} €"
    if session.budget_mode is not None:
        return BUDGET_RECAP_LABELS.get(session.budget_mode, BUDGET_LABELS[session.budget_mode])
    return "—"


def _recap(session: FinderSession) -> str:
    """Récapitulatif d'une ligne (mobile) : prise, thénar, main, gamme — seules les données connues."""
    parts = []
    if session.grip:
        if session.grip is Grip.CLAW and session.claw_variant is not None:
            # Le type de griffe déclaré remplace le nom de la prise : « Griffe relâchée » le contient déjà.
            parts.append(f"✋ **{CLAW_VARIANT_LABELS[session.claw_variant]}**")
        else:
            parts.append(f"✋ **{GRIP_NAMES[session.grip]}**")
    if session.thenar:
        parts.append(f"🖐️ Éminence thénar **{THENAR_LABELS[session.thenar].lower()}**")
    if session.hand_length_mm and session.hand_width_mm:
        parts.append(f"📏 **{_num(session.hand_length_mm)} × {_num(session.hand_width_mm)} mm**")
    if session.budget_mode is not None:
        parts.append(f"🎚️ **{_budget_text(session)}**")
    return "  •  ".join(parts)


def _price_text(score: MouseScore, *, verified_hint: bool = False) -> str:
    """Prix lisible. ``verified_hint`` ajoute « (prix non vérifié) » quand le prix n'est pas attesté.

    Le marqueur est **actif dans le résultat** depuis la décision du propriétaire du 2026-10-13 : le
    master prompt le montre dans ses exemples (« 74.90 € (prix non vérifié) »), mais l'onglet
    « Détails » qui le portait a été retiré le 2026-10-11 et aucun appelant ne l'activait plus — un
    prix non attesté s'affichait donc exactement comme un prix vérifié, sur 17 % des résultats. Les
    lignes de place l'activent désormais (`_slot_text`), y compris la petite ligne de prix du mode
    « Peu importe le prix », où c'est le seul endroit où le prix apparaît.
    """
    mouse = score.mouse
    if mouse.price_eur is None:
        return "prix non renseigné"
    text = f"{_num(mouse.price_eur, 2)} €"
    if mouse.price_status == "converted":
        # 2026-12-03, demande du propriétaire : boutique en dollars seulement, prix converti au taux
        # BCE du jour du relevé — « ≈ » dit que c'est une conversion, pas un prix affiché en euros.
        return "≈ " + text
    if verified_hint and mouse.price_status != "verified":
        text += " (prix non vérifié)"
    return text


def _match_summary(score: MouseScore) -> str:
    """Ce qui colle et ce qui colle moins, en clair : jamais une valeur du barème.

    C'est la phrase qui relie la souris choisie aux repères de taille affichés juste au-dessus.
    """
    mouse = score.mouse
    good, weak = [], []
    if score.breakdown.length_pts == LENGTH_PTS_IN_RANGE:
        good.append("longueur dans la cible")
    elif score.breakdown.length_pts > 0:
        weak.append("longueur à quelques millimètres de la cible")
    else:
        # Le sens de l'écart (trop long / trop court) n'est pas porté par le score : la phrase
        # reste donc neutre. Avant, elle affirmait « en léger retrait » même pour une souris plus
        # longue que la cible (correctif du 2026-10-12).
        weak.append("longueur un peu hors de la cible")
    if score.breakdown.width_pts == WIDTH_PTS_IN_RANGE:
        good.append("largeur de prise dans la cible")
    elif score.breakdown.width_pts > 0:
        weak.append("largeur de prise proche de la cible")
    else:
        # Idem : « un peu large » était faux pour une souris PLUS ÉTROITE que la cible, cas réel
        # dès qu'une grande main cherche une souris fine (mesuré au banc d'essai).
        weak.append("largeur de prise un peu hors de la cible")
    if score.breakdown.grip_pts > 0:
        good.append(f"prise {GRIP_PHRASES[score.grip]} bien soutenue")
    if score.breakdown.thenar_pts > 0:
        good.append("arrière marqué qui soutient votre thénar")
    elif score.breakdown.thenar_pts < 0:
        weak.append("arrière large peu adapté à un petit thénar")
    if mouse.hump_position != "Inconnu" and score.grip is not Grip.FINGERTIP:
        # En Fingertip, la bosse est ignorée par le barème : ne pas la présenter comme un défaut.
        (good if score.breakdown.hump_pts > 0 else weak).append(
            f"bosse {HUMP_DISPLAY.get(mouse.hump_position, mouse.hump_position)} "
            + ("adaptée" if score.breakdown.hump_pts > 0 else "moins adaptée")
        )
    if mouse.button_height != "Inconnu":
        (good if score.breakdown.button_pts > 0 else weak).append(
            f"boutons {BUTTON_DISPLAY.get(mouse.button_height, mouse.button_height)} "
            + ("adaptés" if score.breakdown.button_pts > 0 else "moins adaptés")
        )
    elif score.is_partial:
        # Critère non documenté (2026-10-12) : la souris est notée sans lui, et on le dit.
        weak.append("hauteur des boutons non documentée : ce critère n'est pas noté")
    sentence = ", ".join(good[:3]) if good else "géométrie proche de votre profil"
    sentence = sentence[0].upper() + sentence[1:]       # première lettre seule : le reste est intact
    sentence += f". À noter : {', '.join(weak[:1])}." if weak else "."
    return sentence[:1024]


def _weight_text(mouse) -> str:
    """Poids documenté (« 54 g ») — chaîne vide s'il n'est pas connu : jamais estimé."""
    return f"{_num(mouse.weight_g)} g" if mouse.weight_g else ""


def _components_text(mouse) -> str:
    """Composants documentés d'une souris : capteur, fréquence, switchs, MCU — rien de déduit.

    Un champ absent n'apparaît pas : une donnée manquante n'est pas un défaut de la souris.
    """
    parts = []
    if mouse.sensor:
        parts.append(mouse.sensor)
    if mouse.polling_hz:
        parts.append(f"{mouse.polling_hz:,}".replace(",", " ") + " Hz")
    if mouse.switches:
        parts.append(mouse.switches)
    if mouse.mcu:
        parts.append(mouse.mcu)
    return " · ".join(parts)


def _slot_text(score: MouseScore, mode: BudgetMode | None = None, *, partial_hint: bool = False,
               achat: str = "") -> str:
    """Une souris recommandée : nom · poids · prix · pourcentage · forme, sur une ligne.

    Le poids documenté et la forme de coque (« Symétrique » / « Ergonomique », tout à droite) sont
    mis en avant dès la première ligne (demande du propriétaire, 2026-10-11) : ils permettent de
    comparer le match idéal et l'alternative d'un coup d'œil. Ni score
    brut, ni badge de confiance, ni commentaire : tout cela vit dans les blocs plus bas. Seul le
    mode « Peu importe le prix » ajoute une seconde ligne, en tout petit : le prix (sans effet sur
    ce classement) et les composants documentés, qui départagent les égalités de forme.

    ``partial_hint`` ajoute « boutons non documentés » à la fin de la ligne (décision du propriétaire,
    2026-10-13) : la note complète du bloc « 📐 Vos repères de taille » n'est écrite que pour le match
    idéal, donc une souris au score partiel en 2e ou 3e place affichait son pourcentage — calculé SANS
    le critère des boutons, donc sous-estimé — sans que rien ne le dise (**9 788 places** : 4 478 en 2e
    et 5 310 en 3e, re-mesuré le 2026-10-14 sur les 21 736 profils du banc ; la valeur d'origine,
    8 187 places sur la grille de 27 170, datait d'avant son dédoublonnage). Le marqueur ne touche ni
    le score ni le classement.

    ``achat`` (2026-12-08) : la ligne « 🛒 Acheter sur … · 🏷️ code promo … » de ``utils/achat.py``,
    écrite en dernier, juste sous la souris — les boutons du bas restaient sous cinq illustrations.
    """
    mouse = score.mouse
    parts = [f"**{mouse.label}**"]
    weight = _weight_text(mouse)
    if weight:
        parts.append(weight)
    if mode is not BudgetMode.PEU_IMPORTE_PRIX:
        parts.append(_price_text(score, verified_hint=True))
    parts.append(f"**{compatibility_percent(score)} %**")
    shape = SHAPE_LINE_LABELS.get(mouse.shape)
    if shape:
        parts.append(shape)          # tout à droite : symétrique ou ergonomique
    if partial_hint and score.is_partial:
        parts.append(PARTIAL_HINT)   # score calculé sans les boutons : le dire (2026-10-13)
    line = " · ".join(parts)
    if mode is BudgetMode.PEU_IMPORTE_PRIX:
        small = f"-# 💰 {_price_text(score, verified_hint=True)} — sans effet sur ce classement"
        components = _components_text(mouse)
        if components:
            small += f" · ⚙️ {components}"
        line = f"{line}\n{small}"
    return f"{line}\n{achat}" if achat else line


def _achat(score: MouseScore, links: Mapping[str, str] | None, codes: Mapping[str, CodePromo] | None) -> str:
    """La ligne d'achat d'une souris affichée : "" sans lien fourni (jamais de lien inventé)."""
    return ligne_achat((links or {}).get(score.mouse.id), codes or {})


# ---------------------------------------------------------------------------
# Embeds d'accueil et d'étapes
# ---------------------------------------------------------------------------
def banner_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🖱️ AzeMouse — Mouse Shape Finder",
        description=(
            "Trouvez la souris dont la forme épouse **votre** main.\n\n"
            "Quelques questions rapides : votre prise, les mesures de votre main, votre budget.\n\n"
            "*Vos réponses restent privées : vous seul voyez la recommandation.*"
        ),
        color=COLOR,
    )
    return _image(embed, "banner")


def grip_step_embed() -> discord.Embed:
    lines = "\n\n".join(f"**{GRIP_NAMES[grip]}** ({GRIP_LABELS[grip]}) — {description}"
                        for grip, description, _ in GRIP_OPTIONS)
    embed = discord.Embed(
        # Pas de dénominateur : le nombre d'étapes dépend de la prise choisie (3 en Fingertip,
        # 4 en Palm, 5 en Claw) et la prise n'est pas encore connue à cette étape. Le numéro, lui,
        # vient de la table (GRIP_STEP_NUMBER) : il n'est pas réécrit ici.
        title=f"Étape {GRIP_STEP_NUMBER} — Votre prise",
        description=(
            # Le geste d'abord : beaucoup de membres ne connaissent pas le nom de leur prise, mais la
            # reconnaissent sur le dessin. Les trois lignes suivent l'ordre des trois panneaux.
            "Posez la main sur votre souris comme en jeu, puis choisissez le dessin qui lui ressemble.\n\n"
            f"{lines}"
        ),
        color=COLOR,
    )
    return _image(embed, "step1_grip")


def claw_variant_step_embed() -> discord.Embed:
    lines = "\n\n".join(f"**{CLAW_VARIANT_LABELS[variant]}** — {description}"
                        for variant, description, _ in CLAW_VARIANT_OPTIONS)
    embed = discord.Embed(
        title=_step_title(_step_number("claw_variant", Grip.CLAW), Grip.CLAW, "Votre type de griffe"),
        description=(
            "La prise en griffe se tient de trois façons. Choisissez la photo qui ressemble le plus à "
            "votre main.\n\n"
            f"{lines}\n\n"
            "Cette réponse **ne change pas le score** : elle précise le conseil de bosse du résultat."
        ),
        color=COLOR,
    )
    # Les trois photos côte à côte, dans l'ordre des trois lignes : avant le 2026-11-11, l'étape
    # décrivait trois façons de tenir la souris et n'en montrait qu'une.
    return _image(embed, "step2_claw_variant")


def thenar_step_embed(grip: Grip = Grip.PALM) -> discord.Embed:
    embed = discord.Embed(
        title=_step_title(_step_number("thenar", grip), grip, "Votre éminence thénar"),
        description=(
            "L'éminence thénar est le coussinet charnu à la base du pouce. Ouvrez la main et comparez-la "
            "aux trois dessins (zones jaunes) : la vôtre est-elle **petite**, **moyenne** ou **grande** ?\n\n"
            "Cette réponse **ne modifie pas le score**. Elle sert à un seul conseil, sur l'arrière de la "
            "souris : un arrière étroit est conseillé pour une éminence petite ou moyenne ; pour une "
            "grande, il n'y a aucune consigne d'arrière."
        ),
        color=COLOR,
    )
    return _image(embed, "step2_thenar")


def measure_step_embed(session: FinderSession) -> discord.Embed:
    embed = discord.Embed(
        title=_step_title(_step_number("measure", session), session, "Vos mesures"),
        description=(
            f"{_recap(session)}\n\n"
            "Avec une règle, main à plat :\n\n"
            "**Longueur** — du pli du poignet au bout du majeur.\n"
            "**Largeur** — d'un bord à l'autre de la paume, au niveau des articulations, **sans le pouce**.\n\n"
            "Millimètres ou centimètres : les deux sont acceptés."
        ),
        color=COLOR,
    )
    return _image(embed, "step2_measure")


def budget_step_embed(session: FinderSession) -> discord.Embed:
    lines = "\n".join(f"**{label}** — {summary[0].lower()}{summary[1:]}." for _, label, summary in BUDGET_OPTIONS)
    embed = discord.Embed(
        title=_step_title(_step_number("budget", session), session, "Budget et gamme"),
        description=(
            f"{_recap(session)}\n\n"
            "Dernière question : comment départager les souris adaptées à votre main ?\n\n"
            f"{lines}"
        ),
        color=COLOR,
    )
    return _image(embed, "step3_budget")


def _hand_of(session: FinderSession) -> HandMeasure | None:
    """Mesures de la main, ou ``None`` tant qu'elles ne sont pas saisies (jamais de valeur par défaut)."""
    if not session.has_measures:
        return None
    return HandMeasure(float(session.hand_length_mm), float(session.hand_width_mm))


def _why_embed(ideal: MouseScore | None, explanation: str) -> discord.Embed | None:
    """Bloc « pourquoi ce choix » : le score du match idéal, la souris en clair, le rôle de la gamme.

    Aucune image : ce bloc ne parle que de la souris retenue, il n'a aucun dessin à commenter.
    ``None`` s'il n'y a pas de match idéal : rien n'est alors expliqué, ni inventé.
    """
    if ideal is None:
        return None
    embed = discord.Embed(
        title="🧭 Pourquoi ce choix ?",
        description=(
            f"Score du match idéal : **{ideal.total}/{MAX_SCORE} — {compatibility_percent(ideal)} %** "
            "du maximum théorique\n"
            "(longueur, largeur de prise, compatibilité de prise, bosse, boutons)."
            + (
                "\n\n**Hauteur des boutons non documentée** pour cette souris : ce critère n'est pas "
                "noté (aucun point inventé) ; elle est classée sur les critères disponibles."
                if ideal.is_partial else ""
            )
        ),
        color=COLOR,
    )
    embed.add_field(
        name=f"🔎 {ideal.mouse.label} en clair",
        value=f"{_size_text(ideal.mouse)} · {_price_text(ideal)}\n{_match_summary(ideal)}"[:1024],
        inline=False,
    )
    embed.add_field(name="🎚️ Le rôle de votre gamme", value=explanation[:1024], inline=False)
    return embed


def _dimensions_embed(session: FinderSession) -> discord.Embed | None:
    """Bloc « repères de taille » : les deux plages cibles, puis le dessin qui montre où elles se mesurent.

    Le bloc ne porte que ces deux cotes : l'illustration (« Longueur », « Largeur ») arrive donc juste
    sous les lignes qu'elle explique. ``None`` si le parcours est incomplet : aucun repère n'est inventé.
    """
    hand = _hand_of(session)
    if session.grip is None or hand is None:
        return None
    ranges = compute_target_ranges(hand, session.grip)
    length = (
        f"jusqu'à {_num(ranges.length_max, 1)} mm"
        if session.grip is Grip.FINGERTIP
        else f"{_num(ranges.length_min, 1)}–{_num(ranges.length_max, 1)} mm"
    )
    embed = discord.Embed(
        title="📐 Vos repères de taille",
        description=(
            "La taille de souris à viser pour votre main :\n\n"
            f"**Longueur cible : {length}**\n"
            "du talon arrière de la souris à la pointe avant.\n\n"
            f"**Largeur de prise : {_num(ranges.width_min, 1)}–{_num(ranges.width_max, 1)} mm**\n"
            "souris retournée, à hauteur du capteur."
        ),
        color=COLOR,
    )
    return _image(embed, "illustration_mouse_dimensions")


def _narrow_rear_embed(thenar: Thenar = Thenar.PETITE) -> discord.Embed:
    """Bloc « arrière étroit », affiché pour un thénar « Petite » **ou** « Moyenne » (Palm/Claw).

    La référence (`Reverse/`, les dix sorties datées de l'outil d'origine) conseille le « Narrow
    Rear » pour ces **deux** thénars — « since your thenar muscles are on the smaller side » (petite)
    et « are average sized » (moyenne) — et ne dit **rien** pour un grand thénar. Le bot, lui,
    réservait le bloc à « Petite » (écart assumé, écrit dans `docs/MASTER_PROMPT_AZEMOUSE.md` §7.6).
    Décision du propriétaire du 2026-10-14 : le bot suit la référence, et la phrase s'accorde au
    thénar déclaré. Aucun effet sur le score : c'est un repère morphologique, comme le bloc le dit,
    avec les mots mêmes du propriétaire (`docs/MASTER_PROMPT_AZEMOUSE.md` §7.6 : « Recommandation
    morphologique indicative, non prise en compte dans le score »).
    """
    precision = "petite" if thenar is Thenar.PETITE else "de taille moyenne"
    embed = discord.Embed(
        title="🖐️ Un arrière étroit pour votre thénar",
        description=(
            f"Votre éminence thénar est **{precision}** : préférez une souris à l'arrière étroit, en "
            "« pilule ». La main s'y pose sans forcer.\n\n"
            "Recommandation morphologique indicative, **non prise en compte dans le score**."
        ),
        color=COLOR,
    )
    return _image(embed, "illustration_rear_narrow")


def _advised_image(advised: Sequence[str], offered: set[str], images: dict[str, str]) -> str:
    """Illustration d'un conseil : la forme conseillée que porte le match idéal, sinon la première."""
    return images[next((value for value in advised if value in offered), advised[0])]


def _hump_guide_embed(session: FinderSession, ideal: MouseScore) -> discord.Embed | None:
    """Bloc « la bosse et la forme » : où placer la bosse et quelle coque choisir pour la prise choisie.

    Le dessin montre la bosse CONSEILLÉE (son libellé est un mot de la première phrase) ; la bosse et
    la forme du match idéal sont dites dans la dernière phrase. Rien en Fingertip : cette prise
    n'utilise ni l'arrière ni la bosse (barème et outil de référence sont d'accord là-dessus).
    """
    grip = session.grip
    if grip not in HUMP_GUIDE:
        return None
    mouse = ideal.mouse
    if grip is Grip.CLAW and session.claw_variant is not None:
        # Le type de griffe déclaré précise la bosse attendue (relâchée ≠ agressive ≠ pince).
        position, why = CLAW_HUMP_GUIDE[session.claw_variant]
        entete = f"**{CLAW_VARIANT_LABELS[session.claw_variant]} → bosse {position}.**"
        advised = CLAW_HUMP_ADVISED[session.claw_variant]
        # Le type de griffe n'entre dans aucun calcul : le score juge la bosse sur la prise en griffe
        # seule. Le bloc le dit, sinon « bosse arrière adaptée » (plus haut) et « bosse centrale »
        # (ici, griffe agressive) se liraient comme une contradiction.
        why = (f"{why} Ce conseil précise celui de la prise en griffe (bosse {HUMP_GUIDE[grip][0]}), "
               "le seul qui compte dans le score.")
    else:
        position, why = HUMP_GUIDE[grip]
        entete = f"**{GRIP_NAMES[grip]} → bosse {position}.**"
        advised = HUMP_ADVISED[grip]
    shape = SHAPE_DISPLAY.get(mouse.shape, SHAPE_DISPLAY["Inconnu"])
    hump = HUMP_DISPLAY.get(mouse.hump_position)
    # Position de bosse non documentée : la phrase ne cite que la forme (rien n'est deviné).
    fact = f"bosse **{hump}**, forme **{shape}**" if hump else f"forme **{shape}**"
    embed = discord.Embed(
        title="⛰️ La bosse et la forme",
        description=(
            f"{entete}\n\n{why[0].upper()}{why[1:]}\n\n"
            f"**Forme** — {SHAPE_GUIDE[grip]}\n\n"
            f"Votre match idéal, **{mouse.label}** : {fact}."
        ),
        color=COLOR,
    )
    offered = set((mouse.hump_position or "").split("-"))
    return _image(embed, _advised_image(advised, offered, HUMP_IMAGES))


def _claw_variant_embeds(session: FinderSession) -> list[discord.Embed]:
    """Le type de griffe, illustré. Affiché pour cette prise seulement (liste vide sinon).

    Type déclaré : sa photo (T04–T06) et la phrase de l'étape qui le décrit ; la bosse qu'il appelle est
    le bloc suivant. Repli, si le type n'a pas été demandé (parcours ouvert avant l'ajout de l'étape) :
    les trois types sur UNE image (T16), dans l'ordre des trois lignes, avec la bosse attendue pour chacun.
    """
    if session.grip is not Grip.CLAW:
        return []
    if session.claw_variant is None:
        lines = "\n".join(f"**{CLAW_VARIANT_LABELS[variant]}** → bosse {CLAW_HUMP_GUIDE[variant][0]}."
                          for variant, _, _ in CLAW_VARIANT_OPTIONS)
        embed = discord.Embed(
            title="🦾 Les trois types de griffe",
            description=f"La bosse conseillée dépend de la façon de tenir la souris :\n\n{lines}",
            color=COLOR,
        )
        return [_image(embed, "step2_claw_variant")]
    hold = next(description for variant, description, _ in CLAW_VARIANT_OPTIONS
                if variant is session.claw_variant)
    embed = discord.Embed(
        title=f"🦾 {CLAW_VARIANT_LABELS[session.claw_variant]}",
        description=(f"**Votre type de griffe.** {hold[0].upper()}{hold[1:]} "
                     "La bosse qui lui convient est décrite juste en dessous."),
        color=COLOR,
    )
    return [_image(embed, CLAW_VARIANT_IMAGES[session.claw_variant])]


def _buttons_guide_embed(session: FinderSession, ideal: MouseScore | None = None) -> discord.Embed | None:
    """Bloc « la hauteur des boutons » : le niveau conseillé pour la prise, puis celui du match idéal.

    Le dessin montre un niveau CONSEILLÉ (son libellé est un mot de la première phrase).
    ``None`` si la prise n'est pas encore connue (aucun conseil inventé).
    """
    grip = session.grip
    if grip not in BUTTON_GUIDE:
        return None
    level, why = BUTTON_GUIDE[grip]
    description = f"**{GRIP_NAMES[grip]} → boutons {level}.**\n\n{why[0].upper()}{why[1:]}"
    height = ideal.mouse.button_height if ideal is not None else None
    if ideal is not None:
        known = BUTTON_DISPLAY.get(height)
        description += (f"\n\nVotre match idéal, **{ideal.mouse.label}** : "
                        + (f"boutons **{known}**." if known else "hauteur des boutons non documentée."))
    embed = discord.Embed(title="🖱️ La hauteur des boutons", description=description, color=COLOR)
    return _image(embed, _advised_image(BUTTONS_ADVISED[grip], {height}, BUTTON_IMAGES))


EQUAL_INTRO = "-# Même note que le match idéal : elles iront aussi bien à votre main, choisissez au prix ou au goût."


def _equal_block(selection: Selection, mode: BudgetMode | None, links: Mapping[str, str] | None = None,
                 codes: Mapping[str, CodePromo] | None = None) -> tuple[list[MouseScore], str]:
    """Bloc « 🟰 Au même pourcentage » (2026-11-18) : les autres souris aussi bien notées que le match
    idéal, au format des trois places (ligne d'achat comprise) — et la liste exacte des souris écrites,
    pour que les boutons d'achat suivent le texte. Vide quand il n'y en a aucune."""
    listed, others = equal_choices(selection)
    if not listed:
        return [], ""
    listed = list(listed)
    while True:
        lines = [EQUAL_INTRO] + [_slot_text(score, mode, partial_hint=True, achat=_achat(score, links, codes))
                                 for score in listed]
        if others:
            lines.append(f"-# Et {others} autre{'s' if others > 1 else ''} au même pourcentage.")
        text = "\n".join(lines)
        # Lecture sur téléphone (2026-12-08) : un champ reste sous 700 caractères LUS (l'adresse d'un lien
        # masqué ne s'affiche pas) et sous les 1 024 caractères d'un champ Discord, adresses comprises. Au-delà,
        # la dernière souris passe dans « Et N autres », jamais coupée au milieu.
        if (len(texte_visible(text)) <= EQUAL_FIELD_MAX and len(text) <= FIELD_VALUE_MAX) or len(listed) == 1:
            return listed, text[:FIELD_VALUE_MAX]
        listed.pop()
        others += 1


def _equal_text(selection: Selection, mode: BudgetMode | None, links: Mapping[str, str] | None = None,
                codes: Mapping[str, CodePromo] | None = None) -> str:
    return _equal_block(selection, mode, links, codes)[1]


EQUAL_FIELD_MAX = 700   # même plafond « lecture mobile » que les autres champs du résultat (texte lu)
FIELD_VALUE_MAX = 1024  # limite Discord d'un champ, adresses des liens masqués comprises


def results_embeds(session: FinderSession, selection: Selection,
                   versions: Mapping[str, Gamme] | None = None, *,
                   links: Mapping[str, str] | None = None,
                   codes: Mapping[str, CodePromo] | None = None) -> list[discord.Embed]:
    """Résultat en un seul message, jamais en onglet : la recommandation, puis l'explication plus bas.

    Bloc 1 — **la recommandation** : la ligne du parcours, puis le match idéal, l'alternative et, si
    elle existe, l'économie (nom · prix · pourcentage du maximum théorique). Sous le match idéal, le
    bloc « 🟰 Au même pourcentage » liste jusqu'à trois autres souris aussi bien notées (2026-11-18).
    Rien d'autre à l'écran :
    ni score, ni badge, ni terme technique, ni image. Sous chaque souris, sa ligne d'achat (2026-12-08,
    ``links`` et ``codes``) : « 🛒 Acheter sur … », et le code promo de la boutique s'il en a un.

    Puis les blocs de compréhension, du plus particulier au plus général : pourquoi ce choix (le score,
    la souris en clair, le rôle de la gamme), puis, dans l'ordre de l'outil de référence, les repères
    de taille, l'arrière (thénar « Petite » ou « Moyenne »), la bosse — précédée du type de griffe
    déclaré en Claw —, la hauteur des boutons. Un bloc ne porte qu'un sujet : son illustration
    (assets/images.json) suit donc directement le texte qu'elle explique, et n'apparaît qu'une fois.
    """
    main = discord.Embed(title="🎯 Votre recommandation", color=COLOR)
    header = _recap(session)
    if session.budget_mode is None:
        # Mode absent : le récapitulatif ne porte pas la gamme, on l'indique explicitement.
        header = f"{header}  •  🎚️ **Classement morphologique**"
    main.description = header[:4096]

    ideal, alternative, economy = result_slots(selection)
    if ideal is None:
        main.add_field(
            name="Aucun match classable",
            # Le message nomme ce que le membre a fourni (prise, mesures, gamme ou budget) et rien
            # d'autre : l'ancien texte — « avec les données vérifiées pour ces critères » — accusait
            # le catalogue dans les trois cas réels où cette carte s'affiche (mesures hors de la
            # plage des 36 souris, budget trop serré, gamme sans candidat), alors que des souris
            # classables existent. Corrigé le 2026-10-13 (46e passe, C59).
            value=(
                "Aucune souris ne peut être retenue avec ces critères. "
                "Essayez une autre gamme ou un budget plus élevé."
                + _piste_hors_budget(session)
            ),
            inline=False,
        )
        main.set_footer(text=SCORE_DISCLAIMER)
        return [main]

    main.add_field(name="🥇 Le match idéal",
                   value=_slot_text(ideal, session.budget_mode, achat=_achat(ideal, links, codes)), inline=False)
    equal = _equal_text(selection, session.budget_mode, links, codes)
    if equal:
        main.add_field(name=EQUAL_TITLE, value=equal, inline=False)
    if alternative is not None:
        main.add_field(name=alternative_slot_title(alternative, ideal, selection.reference_score,
                                                  mode_tolerance(selection.mode)),
                       value=_slot_text(alternative, session.budget_mode, partial_hint=True,
                                        achat=_achat(alternative, links, codes)), inline=False)
    if economy is not None:
        main.add_field(name=third_slot_title(economy, ideal, alternative, selection.reference_score),
                       value=_slot_text(economy, session.budget_mode, partial_hint=True,
                                        achat=_achat(economy, links, codes)), inline=False)

    if session.grip is None or not session.has_measures:
        # Parcours incomplet : rien à expliquer, et surtout aucune valeur inventée — et donc aucun
        # renvoi vers un bloc qui n'est pas là.
        main.set_footer(text=SCORE_DISCLAIMER)
        return [main]

    embeds = [main]
    why = _why_embed(ideal, selection.explanation)
    if why is not None:
        embeds.append(why)
    dimensions = _dimensions_embed(session)
    if dimensions is not None:
        embeds.append(dimensions)
    if session.thenar in (Thenar.PETITE, Thenar.MOYENNE) and session.grip is not Grip.FINGERTIP:
        embeds.append(_narrow_rear_embed(session.thenar))
    hump = [block for block in (_hump_guide_embed(session, ideal),) if block is not None]
    claw = _claw_variant_embeds(session)
    # Type de griffe déclaré : sa photo d'abord, puis la bosse qu'il appelle. Type inconnu (repli) :
    # le conseil général d'abord, puis les trois types.
    embeds.extend(claw + hump if session.claw_variant is not None else hump + claw)
    buttons = _buttons_guide_embed(session, ideal)
    if buttons is not None:
        embeds.append(buttons)
    # Le renvoi n'est ajouté que si le bloc « Pourquoi ce choix ? » est bien dans le message.
    embeds[-1].set_footer(text=SCORE_DISCLAIMER + (EXPLANATION_REFERENCE if why is not None else ""))
    # Versions de la même souris (2026-11-12) : juste sous la recommandation, car c'est la question
    # que pose le bouton d'achat (« laquelle je prends ? »). Construit en dernier pour tenir dans ce
    # qui reste des 6 000 caractères d'un message ; rien ne s'affiche sans données.
    block = _versions_embed((ideal, alternative, economy), versions or {},
                            MESSAGE_CHARS_MAX - sum(len(e) for e in embeds))
    if block is not None and len(embeds) < MESSAGE_EMBEDS_MAX:
        embeds.insert(1, block)
    return embeds


# Limites Discord d'un message : 10 embeds, 6 000 caractères en tout (titres, textes, champs, pieds).
MESSAGE_EMBEDS_MAX = 10
MESSAGE_CHARS_MAX = 6000
# Marge gardée sous la limite : un dépassement ferait échouer l'envoi du résultat entier.
VERSIONS_MARGIN_CHARS = 200


def _versions_embed(displayed: Sequence[MouseScore | None], versions: Mapping[str, Gamme],
                    room: int = MESSAGE_CHARS_MAX) -> discord.Embed | None:
    """« 🧩 Plusieurs versions » : pour chaque souris affichée vendue en plusieurs versions, le prix de
    chacune, ce qu'elle apporte de plus que la moins chère, son lien, et si cela vaut le supplément.

    La forme est la même d'une version à l'autre : le score et le classement n'en dépendent pas. Les
    souris passent dans l'ordre du résultat (match idéal d'abord) ; une souris dont les versions ne
    tiennent plus dans ``room`` caractères est laissée de côté, jamais coupée au milieu.
    """
    embed = discord.Embed(
        title="🧩 Plusieurs versions de la même souris",
        description="Même forme, autres composants : choisissez selon ce que vous voulez payer.",
        color=COLOR,
    )
    used = len(embed) + VERSIONS_MARGIN_CHARS
    seen: set[str] = set()
    for score in displayed:
        if score is None or score.mouse.id in seen:
            continue
        seen.add(score.mouse.id)
        gamme = versions.get(score.mouse.id)
        if gamme is None:
            continue
        values = versions_champs(gamme)
        names = [score.mouse.label[:256]] + ["\u200b"] * (len(values) - 1)
        cost = sum(len(n) + len(v) for n, v in zip(names, values))
        if used + cost > room or len(embed.fields) + len(values) > 25:
            continue
        used += cost
        for name, value in zip(names, values):
            embed.add_field(name=name, value=value, inline=False)
    return embed if embed.fields else None


def _piste_hors_budget(session: FinderSession) -> str:
    """Budget personnalisé sans résultat : le prix à partir duquel une souris notée existe.

    Mesuré le 2026-10-15 (80e passe, ligne « Profils sans aucun résultat » du banc d'essai) : les 2 067
    profils sans résultat de la grille sont TOUS des budgets personnalisés trop bas (10 € : 1 976 ; 25 € : 91) — jamais une main hors catalogue. « Un budget plus
    élevé » ne disait pas lequel ; la phrase donne désormais le prix de la moins chère des souris notées
    pour cette main, avec son pourcentage (aucune promesse de mieux que ce qu'elle vaut).
    """
    if session.budget_mode is not BudgetMode.CUSTOM or session.grip is None or not session.has_measures:
        return ""
    hand = HandMeasure(session.hand_length_mm, session.hand_width_mm)
    notees = [score for score in (evaluate_mouse(mouse, hand, session.grip, thenar=session.thenar)
                                  for mouse in load_catalog(MOUSE_DB_PATH))
              if score.is_scored and score.mouse.price_eur is not None]
    if not notees:
        return ""
    moins_chere = min(notees, key=lambda score: (score.mouse.price_eur, -score.total))
    return (f"\n\nLa moins chère des souris notées pour votre main : **{moins_chere.mouse.label}** "
            f"à **{_price_text(moins_chere)}** ({compatibility_percent(moins_chere)} %).")


def expired_embed() -> discord.Embed:
    """Embed orange du message d'expiration (seule exception à la charte) ; la reprise est dessous."""
    minutes = max(1, round(SESSION_TTL_SECONDS / 60))
    return discord.Embed(
        title="⏱️ Session expirée",
        description=(
            f"Plus de {minutes} min sans réponse : pour votre confidentialité, les réponses ne sont "
            "pas conservées.\n\n"
            "Le bouton **ci-dessous** relance le questionnaire ici même, sans rien chercher dans le salon."
        ),
        color=COLOR_EXPIRED,
    )


# ---------------------------------------------------------------------------
# Calcul
# ---------------------------------------------------------------------------
def compute_selection(session: FinderSession) -> Selection:
    """Lecture à chaud du catalogue (les données ne sont jamais mises en cache)."""
    if session.grip is None or not session.has_measures:
        raise ValueError("Parcours incomplet : la prise et les mesures de la main sont nécessaires.")
    # Une souris épuisée partout (« en_stock » à false, relevé des boutiques) n'est jamais proposée :
    # son bouton d'achat ouvrirait une page « épuisé » (2026-12-08).
    mice = [mouse for mouse in load_catalog(MOUSE_DB_PATH) if mouse.en_stock]
    hand = HandMeasure(session.hand_length_mm, session.hand_width_mm)
    scores = [
        evaluate_mouse(mouse, hand, session.grip, session.budget_mode, session.max_budget_eur,
                       thenar=session.thenar)
        for mouse in mice
    ]
    # top_n = toutes les souris classées : la présentation en choisit trois (match idéal,
    # alternative, économie) sans jamais recalculer ni modifier les scores.
    return select(scores, session.budget_mode, top_n=len(scores))


# ---------------------------------------------------------------------------
# Vues et modals
# ---------------------------------------------------------------------------
class FinderView(discord.ui.View):
    """Base des vues du parcours : aucune donnée n'est publiée dans le salon."""

    def __init__(self) -> None:
        super().__init__(timeout=None)          # composant durable : jamais désactivé par le temps

    async def on_error(self, interaction: discord.Interaction, error: Exception, item) -> None:
        await _handle_unexpected_error(interaction, error)


class FinderModal(discord.ui.Modal):
    def __init__(self, title: str, custom_id: str) -> None:
        super().__init__(title=title, custom_id=custom_id, timeout=None)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await _handle_unexpected_error(interaction, error)


def step_kind(session: FinderSession) -> str:
    """Étape du questionnaire d'après les réponses DÉJÀ enregistrées (jamais un état inventé)."""
    if session.grip is None:
        return "grip"
    if session.grip is Grip.CLAW and session.claw_variant is None:
        return "claw_variant"
    if session.grip is not Grip.FINGERTIP and session.thenar is None:
        return "thenar"
    if not session.has_measures:
        return "measure"
    return "budget"


def step_for(session: FinderSession) -> tuple[discord.Embed, discord.ui.View]:
    """Étape à afficher, avec ses composants, pour l'état actuel du parcours.

    Seul endroit qui décide de l'étape : chaque réponse enregistre sa donnée puis redemande
    l'étape courante. Un clic rejoué, un ancien message ou une relance du bot rouvrent donc le
    questionnaire exactement là où il en était, au lieu de le casser.
    """
    kind = step_kind(session)
    if kind == "grip":
        return grip_step_embed(), GripView()
    if kind == "claw_variant":
        return claw_variant_step_embed(), ClawVariantView()
    if kind == "thenar":
        grip = session.grip if session.grip is not None else Grip.PALM
        return thenar_step_embed(grip), ThenarView()
    if kind == "measure":
        return measure_step_embed(session), MeasureView()
    return budget_step_embed(session), BudgetView()


async def _show_step(interaction: discord.Interaction, session: FinderSession) -> None:
    """Affiche l'étape courante : utilisé par TOUTES les réponses du questionnaire."""
    embed, view = step_for(session)
    await _show_private(interaction, embed=embed, view=view)


# ---------------------------------------------------------------------------
# Accueil (vue persistante : custom_id fixe, enregistrée au démarrage du bot)
# ---------------------------------------------------------------------------
class StartView(FinderView):
    @discord.ui.button(
        label="Start Mouse Shape Finder",
        style=discord.ButtonStyle.primary,
        emoji="🖱️",
        custom_id=START_CUSTOM_ID,
    )
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        # Nouveau parcours : il remplace le précédent du même membre (un seul parcours vivant).
        session = interaction.client.sessions.start(interaction.user.id)
        step_embed, step_view = step_for(session)
        try:
            await interaction.response.send_message(embed=step_embed, view=step_view, ephemeral=True)
        except discord.InteractionResponded:
            # Réémission de la MÊME interaction (double appui sur mobile, interaction rejouée par
            # Discord) : la réponse est déjà partie, on ne répond pas deux fois et rien ne s'affiche en
            # double. Le parcours créé juste au-dessus remplace l'éventuel précédent du même membre :
            # il n'y en a jamais deux vivants (vérifié par
            # tests/test_flow.py::test_deux_appuis_sur_le_panneau_ne_laissent_qu_un_parcours_vivant).
            return
        compter(COMPTEURS_PATH, COMMENCES)   # compteur anonyme du jour (2026-12-08) : rien sur le membre


# ---------------------------------------------------------------------------
# Étape 1 : prise (grip)
# ---------------------------------------------------------------------------
class GripSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            custom_id=GRIP_CUSTOM_ID,
            placeholder="Choisissez votre prise…",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=f"{GRIP_NAMES[grip]} ({GRIP_LABELS[grip]})", value=grip.value,
                                     description=summary)
                for grip, _, summary in GRIP_OPTIONS
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        grip = Grip(self.values[0])
        if session.grip is not grip:
            # Changer de prise remet à zéro les questions qui en dépendent (variante, thénar).
            session.thenar = None
            session.claw_variant = None
        session.grip = grip
        if grip is Grip.FINGERTIP:
            # L'arrière de la souris n'est pas utilisé dans cette prise : ni variante, ni thénar,
            # et aucune note « arrière étroit » (bosse ignorée par le barème).
            session.thenar = None
            session.claw_variant = None
        _remember(interaction)
        await _show_step(interaction, session)


class GripView(FinderView):
    def __init__(self) -> None:
        super().__init__()
        self.add_item(GripSelect())


# ---------------------------------------------------------------------------
# Étape 2 (Claw uniquement) : type de griffe — n'entre dans aucun calcul, précise le conseil
# ---------------------------------------------------------------------------
class ClawVariantSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            custom_id=CLAW_VARIANT_CUSTOM_ID,
            placeholder="Choisissez votre type de griffe…",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=CLAW_VARIANT_LABELS[variant], value=variant.value,
                                     description=summary)
                for variant, _, summary in CLAW_VARIANT_OPTIONS
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        session.claw_variant = ClawVariant(self.values[0])   # stocké et affiché uniquement
        _remember(interaction)
        await _show_step(interaction, session)


class ClawVariantView(FinderView):
    def __init__(self) -> None:
        super().__init__()
        self.add_item(ClawVariantSelect())


# ---------------------------------------------------------------------------
# Étape 3 : éminence thénar (informative : THENAR_WIDTH_ADJUSTMENT est en pause à 0 / 0 / 0)
# ---------------------------------------------------------------------------
class ThenarSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            custom_id=THENAR_CUSTOM_ID,
            placeholder="Choisissez la taille de votre éminence thénar…",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=label, value=thenar.value, description=desc)
                for thenar, label, desc in THENAR_OPTIONS
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        session.thenar = Thenar(self.values[0])  # stocké et affiché ; aucun effet sur le score
        _remember(interaction)
        await _show_step(interaction, session)


class ThenarView(FinderView):
    def __init__(self) -> None:
        super().__init__()
        self.add_item(ThenarSelect())


# ---------------------------------------------------------------------------
# Mesures (bouton -> modal)
# ---------------------------------------------------------------------------
class MeasureModal(FinderModal):
    def __init__(self) -> None:
        super().__init__(title="Mesure de votre main", custom_id=MEASURE_MODAL_CUSTOM_ID)
        self.length = discord.ui.TextInput(
            label="Longueur de la main (mm ou cm)",
            placeholder="Ex : 180 ou 18 cm",
            required=True,
            min_length=1,
            max_length=6,
        )
        self.width = discord.ui.TextInput(
            label="Largeur sans le pouce (mm ou cm)",
            placeholder="Ex : 90 ou 9 cm",
            required=True,
            min_length=1,
            max_length=6,
        )
        self.add_item(self.length)
        self.add_item(self.width)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        try:
            length, width = parse_hand_measures(self.length.value, self.width.value)
        except InputError as exc:
            # Erreur de saisie : message PRIVÉ, étape courante inchangée, données non enregistrées.
            await _send_ephemeral(
                interaction,
                f"❌ **Saisie invalide**\n{exc}\n\nCliquez à nouveau sur **Saisir mes mesures**.",
            )
            return
        session.hand_length_mm = length
        session.hand_width_mm = width
        _remember(interaction)
        await _show_step(interaction, session)


class MeasureView(FinderView):
    @discord.ui.button(label="Saisir mes mesures", style=discord.ButtonStyle.primary, emoji="📏",
                       custom_id=MEASURE_CUSTOM_ID)
    async def open_measures(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        if step_kind(session) != "measure":
            # Le questionnaire n'est pas à cette étape (ancien message, clic rejoué) : on réaffiche
            # l'étape réelle plutôt que d'ouvrir un formulaire qui n'a plus de sens.
            await _show_step(interaction, session)
            return
        try:
            await interaction.response.send_modal(MeasureModal())
        except discord.InteractionResponded:
            # Double appui (fréquent sur mobile) : le premier formulaire est déjà ouvert.
            return


# ---------------------------------------------------------------------------
# Budget (select -> modal si budget personnalisé)
# ---------------------------------------------------------------------------
class BudgetSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            custom_id=BUDGET_CUSTOM_ID,
            placeholder="Choisissez votre gamme…",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=label, value=mode.value, description=desc)
                for mode, label, desc in BUDGET_OPTIONS
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        mode = BudgetMode(self.values[0])
        if mode is BudgetMode.CUSTOM:
            # Le modal est la réponse à cette interaction ; la session est mise à jour à la soumission.
            try:
                await interaction.response.send_modal(BudgetModal())
            except discord.InteractionResponded:
                return          # double appui : un formulaire est déjà ouvert
            return
        session.budget_mode = mode
        session.max_budget_eur = None
        _remember(interaction)
        await _show_results(interaction, session)


class BudgetView(FinderView):
    def __init__(self) -> None:
        super().__init__()
        self.add_item(BudgetSelect())


class BudgetModal(FinderModal):
    def __init__(self) -> None:
        super().__init__(title="Budget personnalisé", custom_id=BUDGET_MODAL_CUSTOM_ID)
        self.price = discord.ui.TextInput(
            label="Prix maximum (€)",
            placeholder="Ex : 60",
            required=True,
            min_length=1,
            max_length=8,
        )
        self.add_item(self.price)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        session = await _current_session(interaction)
        if session is None:
            return
        try:
            budget = parse_budget(self.price.value)
        except InputError as exc:
            await _send_ephemeral(
                interaction,
                f"❌ **Saisie invalide**\n{exc}\n\nRouvrez le menu « Budget personnalisé ».",
            )
            return
        session.budget_mode = BudgetMode.CUSTOM
        session.max_budget_eur = budget
        _remember(interaction)
        await _show_results(interaction, session)


# ---------------------------------------------------------------------------
# Résultat final (privé) et fermeture
# ---------------------------------------------------------------------------
async def _show_results(interaction: discord.Interaction, session: FinderSession) -> None:
    """Calcule et affiche le résultat ; ne laisse jamais le membre sans réponse."""
    if session.grip is None or not session.has_measures:
        # Parcours incomplet (relance, interaction rejouée) : on reprend à l'étape manquante.
        await _show_step(interaction, session)
        return
    try:
        selection = compute_selection(session)
    except (CatalogError, OSError, ValueError) as exc:
        log.exception("Catalogue illisible : %s", exc)
        await _send_ephemeral(
            interaction,
            "⚠️ **Les données des souris sont momentanément illisibles.** Réessayez dans un instant ; "
            "si le problème persiste, prévenez la personne qui gère le bot.",
        )
        return
    links = load_commercial_links(COMMERCIAL_LINKS_PATH)
    codes = load_codes(CODES_PROMO_PATH)
    embeds = results_embeds(session, selection, load_versions(VERSIONS_PATH), links=links, codes=codes)
    # Les boutons d'achat suivent EXACTEMENT les souris affichées (match idéal, alternative,
    # économie). Avant, ils suivaient les deux premiers du classement interne — qui ne sont pas
    # toujours les souris montrées : le membre voyait une souris sans bouton, et un bouton pour une
    # souris absente du message.
    displayed = [score for score in result_slots(selection) if score is not None]
    displayed += _equal_block(selection, session.budget_mode, links, codes)[0]   # bloc « au même pourcentage »
    if not session.finished:
        # Compteur anonyme (2026-12-08) : un résultat de plus aujourd'hui, et la souris en tête — rien sur
        # le membre. Un clic rejoué par Discord (parcours déjà terminé) n'est pas recompté.
        compter(COMPTEURS_PATH, RESULTATS, displayed[0].mouse.id if displayed else None)
    # Minimisation : le parcours est TERMINÉ (ses réponses sont retirées du fichier d'état) ; il
    # reste quelques minutes en mémoire pour qu'un clic rejoué par Discord reçoive le même résultat
    # au lieu du message « ce parcours n'est plus actif ».
    interaction.client.sessions.finish(session.session_id)
    # Les deux blocs sont toujours affichés : la recommandation, puis l'explication plus bas.
    await _show_private(interaction, embeds=embeds, view=ResultsView(displayed, links))


def persistent_views() -> tuple[discord.ui.BaseView, ...]:
    """Composants durables à enregistrer au démarrage du bot (``bot.add_view``).

    Sans cet enregistrement, Discord continue d'afficher les menus mais le bot ne reconnaît plus les
    clics après un redémarrage : c'est exactement la panne corrigée le 2026-10-12.
    """
    return (StartView(), GripView(), ClawVariantView(), ThenarView(), MeasureView(), BudgetView(),
            MeasureModal(), BudgetModal())


BUTTONS_PER_ROW = 5                  # limite Discord : 5 boutons par rangée


class ResultsView(discord.ui.View):
    """Boutons d'achat du résultat : des LIENS, gérés par Discord, jamais par le bot.

    « Fermer », « Refaire le test » et « Détails » ont été retirés le 2026-10-11 : ces boutons
    interactifs pouvaient cesser de répondre après un redémarrage du bot (« AzeMouse n'a pas
    répondu à temps »). Un lien, lui, ne dépend pas du bot et fonctionne toujours ; le message
    éphémère se ferme avec la croix du client Discord, et un nouveau test se lance depuis le
    panneau du salon. Conséquence : plus aucun bouton du résultat ne peut rester muet.
    """

    def __init__(self, displayed: Sequence[MouseScore], links: dict[str, str]) -> None:
        """``displayed`` : les souris MONTREÉES dans le message, dans l'ordre (match idéal,
        alternative, économie, puis le bloc « au même pourcentage »). Un bouton par souris affichée —
        jamais pour une souris absente."""
        super().__init__(timeout=None)
        purchases = 0
        seen: set[str] = set()
        for score in displayed:
            if score.mouse.id in seen:
                continue
            seen.add(score.mouse.id)
            url = links.get(score.mouse.id)
            if url:
                self.add_item(
                    discord.ui.Button(
                        label=f"Acheter {score.mouse.label}"[:BUTTON_LABEL_MAX],
                        style=discord.ButtonStyle.link,
                        url=url,
                        emoji="🛒",
                        row=purchases // BUTTONS_PER_ROW,
                    )
                )
                purchases += 1
        if purchases == 0:
            # Plus un bouton grisé par souris : un seul bouton informatif, jamais de lien inventé.
            self.add_item(
                discord.ui.Button(
                    label="Liens à venir",
                    style=discord.ButtonStyle.secondary,
                    emoji="🔗",
                    disabled=True,
                    custom_id="mouse_finder:nolink",
                    row=0,
                )
            )
