"""Ligne d'achat du résultat (2026-12-08) : le lien de la boutique et, s'il existe, son code promo.

Pourquoi : l'audit du 2026-12-08 a trouvé les boutons d'achat **en bas** du message, sous cinq grandes
illustrations (près de 5 400 px à faire défiler sur téléphone), et les codes promo affiliés affichés
**nulle part** — alors que GoAffPro attribue une commande au code seul, même quand l'achat se fait plus
tard sur un autre appareil. La ligne d'achat se place donc juste sous chaque souris recommandée ; les
boutons restent en bas, pour qui lit tout.

Règles du propriétaire, appliquées ici :

- un lien qui n'a pas été fourni n'est jamais inventé : sans lien, pas de ligne d'achat ;
- un code n'est affiché que s'il a été donné par le propriétaire (son espace affilié) **et** essayé dans
  un panier de la boutique, avec une remise réelle (``data/codes_promo.json``, sources datées) ;
- le lien est celui du bouton, octet pour octet (affiliation, pays, variante).

Ce module ne touche ni au score ni au classement.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit

from utils.catalog import _affiliation_manquante, _lien_utilisable

log = logging.getLogger(__name__)

# Un code est un mot court en lettres et chiffres : rien qui puisse casser le texte Discord autour.
_CODE = re.compile(r"^[A-Za-z0-9]{2,20}$")
# Un lien masqué « [texte](url) » se termine à la première parenthèse fermante : une URL qui en contient
# une (ou des chevrons) n'est pas écrite en ligne — le bouton du bas, lui, la porte sans risque.
_URL_HORS_LIEN_MASQUE = re.compile(r"[()<>\[\]]")
_LIEN_MASQUE = re.compile(r"\[([^\]]*)\]\((?:https?://[^)\s]+)\)")
DEVISES = {"EUR": "€", "USD": "$"}


@dataclass(frozen=True, slots=True)
class CodePromo:
    code: str
    remise: str          # telle qu'affichée : « −5 % », « −10 $ »


def _remise(brute: object) -> str | None:
    """« −5 % » pour {"type": "pourcentage", "valeur": 5} ; « −10 $ » pour un montant en dollars."""
    if not isinstance(brute, dict):
        return None
    valeur = brute.get("valeur")
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not 0 < valeur:
        return None
    nombre = f"{valeur:g}".replace(".", ",")
    if brute.get("type") == "pourcentage" and valeur < 100:
        return f"−{nombre} %"
    if brute.get("type") == "montant" and brute.get("devise") in DEVISES:
        return f"−{nombre} {DEVISES[brute['devise']]}"
    return None


def load_codes(path: Path) -> dict[str, CodePromo]:
    """{hôte de la boutique: code}. Fichier absent ou illisible : aucun code, jamais d'erreur au membre.

    Une entrée incomplète (pas de code, remise absente ou nulle) est écartée avec un avertissement : un
    code sans remise relevée ne s'affiche pas.
    """
    try:
        brut = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log.warning("Codes promo illisibles (%s) : %s", path, exc)
        return {}
    if not isinstance(brut, dict):
        log.warning("Codes promo illisibles (objet attendu) : %s", path)
        return {}
    codes: dict[str, CodePromo] = {}
    for hote, entree in brut.items():
        if hote.startswith("_"):
            continue
        code = entree.get("code") if isinstance(entree, dict) else None
        remise = _remise(entree.get("remise")) if isinstance(entree, dict) else None
        if not (isinstance(code, str) and _CODE.match(code)) or remise is None:
            log.warning("Code promo ignoré pour %s : code ou remise invalide", hote)
            continue
        codes[hote.lower()] = CodePromo(code=code, remise=remise)
    return codes


def boutique(url: str) -> str:
    """Le nom de la boutique tel que le membre le verra dans sa barre d'adresse (« atk.store »)."""
    hote = (urlsplit(url).hostname or "").lower()
    return hote[4:] if hote.startswith("www.") else hote


def ligne_achat(url: str | None, codes: Mapping[str, CodePromo]) -> str:
    """« 🛒 [Acheter sur atk.store](lien) · 🏷️ code promo **AZE** (−5 %) », ou "" sans lien utilisable."""
    if not url or not _lien_utilisable(url) or _affiliation_manquante(url) or _URL_HORS_LIEN_MASQUE.search(url):
        return ""
    ligne = f"🛒 [Acheter sur {boutique(url)}]({url})"
    code = codes.get((urlsplit(url).hostname or "").lower())
    if code is not None:
        ligne += f" · 🏷️ code promo **{code.code}** ({code.remise})"
    return ligne


def texte_visible(texte: str) -> str:
    """Le texte tel que le membre le lit : un lien masqué ne montre que son libellé, pas son adresse."""
    return _LIEN_MASQUE.sub(r"\1", texte)
