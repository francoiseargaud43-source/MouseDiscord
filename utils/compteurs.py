"""Compteurs anonymes d'usage (2026-12-08) : tests commencés, résultats affichés, souris en tête.

Pourquoi : l'audit du 2026-12-08 n'a trouvé **aucune** mesure d'usage. Impossible de savoir si le bot
sert, combien de membres vont au bout, ni quelles souris il met en tête — donc impossible de relier les
clics des espaces affiliés à quoi que ce soit. Les liens d'achat, eux, sont ouverts par Discord : le bot
ne voit pas les clics (les espaces affiliés les comptent).

Confidentialité (``docs/audit/AUDIT_CONFIDENTIALITE.md``) : **aucun** identifiant Discord, aucune mesure
de main, aucune réponse, aucune heure. Seulement des totaux par jour : tests commencés, résultats
affichés, et combien de fois chaque souris a été le match idéal. Gardés ``JOURS_GARDES`` jours, dans
``state/compteurs.json`` (ignoré par Git, jamais touché par le déploiement).

Une panne d'écriture n'empêche jamais un test : elle est notée dans les journaux, c'est tout.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Mapping

log = logging.getLogger(__name__)

JOURS_GARDES = 120
COMMENCES = "commences"
RESULTATS = "resultats"
MATCH_IDEAL = "match_ideal"
EVENEMENTS = (COMMENCES, RESULTATS)


def _lire(chemin: Path) -> dict:
    """Les totaux enregistrés ; un fichier absent, abîmé ou d'une autre forme vaut « aucun total »."""
    try:
        brut = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(brut, dict):
        return {}
    jours: dict = {}
    for jour, totaux in brut.items():
        try:
            date.fromisoformat(jour)
        except (TypeError, ValueError):
            continue
        if not isinstance(totaux, dict):
            continue
        propre = {cle: totaux[cle] for cle in EVENEMENTS
                  if isinstance(totaux.get(cle), int) and not isinstance(totaux.get(cle), bool) and totaux[cle] > 0}
        souris = totaux.get(MATCH_IDEAL)
        if isinstance(souris, dict):
            propre[MATCH_IDEAL] = {k: v for k, v in souris.items()
                                   if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v > 0}
        jours[jour] = propre
    return jours


def _ecrire(chemin: Path, jours: Mapping) -> None:
    """Écriture atomique (fichier temporaire puis renommage) : jamais de fichier à moitié écrit."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f"{chemin.name}.tmp")
    try:
        temporaire.write_text(json.dumps(jours, ensure_ascii=False, sort_keys=True, indent=1) + "\n",
                              encoding="utf-8")
        os.replace(temporaire, chemin)
    except OSError:
        temporaire.unlink(missing_ok=True)     # pas de fichier temporaire laissé derrière une panne
        raise


def compter(chemin: Path, evenement: str, match_ideal: str | None = None, jour: date | None = None) -> None:
    """+1 au total du jour pour ``evenement`` (et, pour un résultat, +1 à la souris en tête). Ne lève jamais."""
    if evenement not in EVENEMENTS:
        raise ValueError(f"événement inconnu : {evenement!r}")
    jour = jour or date.today()
    try:
        jours = _lire(chemin)
        totaux = jours.setdefault(jour.isoformat(), {})
        totaux[evenement] = totaux.get(evenement, 0) + 1
        if evenement == RESULTATS and match_ideal:
            souris = totaux.setdefault(MATCH_IDEAL, {})
            souris[match_ideal] = souris.get(match_ideal, 0) + 1
        limite = (jour - timedelta(days=JOURS_GARDES)).isoformat()
        _ecrire(chemin, {j: t for j, t in sorted(jours.items()) if j > limite})
    except OSError as exc:
        log.warning("Compteurs d'usage non enregistrés (%s) : %s", chemin, exc)


def totaux(chemin: Path, jours: int, aujourd_hui: date | None = None) -> dict:
    """Totaux des ``jours`` derniers jours (aujourd'hui compris) : commencés, résultats, matchs idéaux."""
    aujourd_hui = aujourd_hui or date.today()
    debut = (aujourd_hui - timedelta(days=jours - 1)).isoformat()
    somme = {COMMENCES: 0, RESULTATS: 0, MATCH_IDEAL: {}}
    for jour, valeurs in _lire(chemin).items():
        if not debut <= jour <= aujourd_hui.isoformat():
            continue
        for cle in EVENEMENTS:
            somme[cle] += valeurs.get(cle, 0)
        for souris, nombre in valeurs.get(MATCH_IDEAL, {}).items():
            somme[MATCH_IDEAL][souris] = somme[MATCH_IDEAL].get(souris, 0) + nombre
    return somme


def resume(chemin: Path, noms: Mapping[str, str] | None = None, aujourd_hui: date | None = None) -> str:
    """Le message de ``!stats_finder`` : 7 et 30 derniers jours, et les souris le plus souvent en tête."""
    noms = noms or {}
    lignes = ["📊 **AzeMouse — usage du Mouse Shape Finder** (compteurs anonymes : aucun membre, aucune réponse)"]
    for periode in (7, 30):
        t = totaux(chemin, periode, aujourd_hui)
        taux = f" ({round(100 * t[RESULTATS] / t[COMMENCES])} % vont au bout)" if t[COMMENCES] else ""
        lignes.append(f"• **{periode} derniers jours** : {t[COMMENCES]} test(s) commencé(s), "
                      f"{t[RESULTATS]} résultat(s) affiché(s){taux}")
    tete = totaux(chemin, 30, aujourd_hui)[MATCH_IDEAL]
    if tete:
        classement = sorted(tete.items(), key=lambda item: (-item[1], item[0]))[:5]
        lignes.append("• **Match idéal le plus fréquent (30 jours)** : "
                      + ", ".join(f"{noms.get(souris, souris)} ({nombre})" for souris, nombre in classement))
    lignes.append("-# Les clics sur « Acheter » ne passent pas par le bot : ils se lisent dans chaque espace affilié.")
    return "\n".join(lignes)
