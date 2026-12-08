"""Commande d'administration !setup_finder : publie OU met à jour le message persistant d'accueil.

Idempotence : l'identifiant du message publié est mémorisé (FINDER_STATE_PATH). Une nouvelle
exécution dans le même salon ÉDITE ce message au lieu d'en publier un second.
Le salon est verrouillé en lecture seule pour @everyone uniquement au niveau du salon
(aucune permission serveur n'est modifiée).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import discord
from discord.ext import commands

from config import COMPTEURS_PATH, FINDER_CHANNEL_ID, FINDER_STATE_PATH, LOCK_FINDER_CHANNEL, MOUSE_DB_PATH
from cogs.finder_flow import StartView, banner_embed
from utils.catalog import CatalogError, load_catalog
from utils.compteurs import resume

log = logging.getLogger(__name__)


def load_state(path: Path) -> dict | None:
    """État enregistré, ou ``None`` : un fichier absent, illisible ou abîmé vaut « aucun état ».

    ``OSError`` et ``ValueError`` couvrent tout ce que ce fichier peut subir : dossier à la place du
    fichier, droits refusés, octets non UTF-8, JSON tronqué (`JSONDecodeError` **est** un `ValueError`).
    Trouvé le 2026-10-13 : seul le JSON invalide était prévu — un dossier ou un fichier non UTF-8
    faisaient remonter l'exception et **bloquaient `!setup_finder`** (« erreur inattendue ») au lieu de
    traiter l'état comme absent et de publier un message neuf (même règle que le fichier de sessions).
    """
    try:
        with Path(path).open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and isinstance(data.get("channel_id"), int) and isinstance(data.get("message_id"), int):
        return data
    return None


def save_state(path: Path, channel_id: int, message_id: int) -> None:
    """Écriture atomique (fichier temporaire puis renommage) : jamais de fichier à moitié écrit,
    ce qui publierait un second message d'accueil au redémarrage suivant."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(json.dumps({"channel_id": channel_id, "message_id": message_id}), encoding="utf-8")
    os.replace(temporary, path)


class MouseFinderCog(commands.Cog, name="Mouse Finder"):
    def __init__(self, bot: commands.Bot, state_path: Path = FINDER_STATE_PATH,
                 compteurs_path: Path = COMPTEURS_PATH) -> None:
        self.bot = bot
        self.state_path = Path(state_path)
        self.compteurs_path = Path(compteurs_path)

    def _target_channel(self, ctx: commands.Context, explicit: discord.TextChannel | None):
        if explicit is not None:
            return explicit
        if FINDER_CHANNEL_ID:
            return ctx.guild.get_channel(FINDER_CHANNEL_ID)
        return ctx.channel

    async def _edit_existing(self, target: discord.TextChannel) -> bool:
        """Édite le message déjà publié dans ce salon. False si introuvable (supprimé, autre salon…)."""
        state = load_state(self.state_path)
        if not state or state["channel_id"] != target.id:
            return False
        try:
            message = await target.fetch_message(state["message_id"])
            await message.edit(embed=banner_embed(), view=StartView())
            return True
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            log.info("Message Finder précédent non modifiable (%s) : publication d'un nouveau message.", exc)
            return False

    @commands.command(name="setup_finder")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def setup_finder(self, ctx: commands.Context, channel: discord.TextChannel | None = None) -> None:
        """Publie (ou met à jour) le message Mouse Shape Finder dans le salon cible."""
        target = self._target_channel(ctx, channel)
        if target is None:
            await ctx.send("❌ Le salon défini par `FINDER_CHANNEL_ID` est introuvable sur ce serveur.")
            return
        if not isinstance(target, discord.TextChannel):
            await ctx.send("❌ Le salon cible doit être un salon textuel.")
            return

        notes: list[str] = []
        if LOCK_FINDER_CHANNEL:
            try:
                await target.set_permissions(
                    ctx.guild.default_role,
                    send_messages=False,
                    add_reactions=False,
                    reason="Mouse Shape Finder : salon en lecture seule",
                )
            except discord.Forbidden:
                notes.append("⚠️ Impossible de verrouiller le salon (permission « Gérer les permissions » manquante).")

        if await self._edit_existing(target):
            message = f"♻️ Message existant mis à jour dans {target.mention} (aucun doublon publié)."
        else:
            try:
                sent = await target.send(embed=banner_embed(), view=StartView())
            except discord.Forbidden:
                await ctx.send(f"❌ Le bot ne peut pas écrire dans {target.mention}.")
                return
            try:
                save_state(self.state_path, target.id, sent.id)
            except OSError as exc:
                # Le message EST publié : ne pas laisser croire à un échec (« erreur inattendue »),
                # sinon l'administrateur relance la commande et publie un doublon. On dit la vérité :
                # publié, mais non mémorisé — donc doublon possible au prochain appel.
                notes.append(f"⚠️ Message publié, mais son identifiant n'a pas pu être enregistré "
                             f"({exc}) : la prochaine exécution publiera un second message.")
            message = f"✅ Message de départ publié dans {target.mention}."
        if notes:
            message += "\n" + "\n".join(notes)
        await ctx.send(message)

    @setup_finder.error
    async def setup_finder_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("⛔ Cette commande est réservée aux membres ayant la permission « Gérer le serveur ».")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("❌ Cette commande doit être utilisée sur un serveur.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("❌ Salon invalide. Usage : `!setup_finder` ou `!setup_finder #salon`.")
        else:
            log.exception("Erreur dans !setup_finder", exc_info=error)
            await ctx.send("⚠️ Erreur inattendue lors de la publication du message.")


    @commands.command(name="stats_finder")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def stats_finder(self, ctx: commands.Context) -> None:
        """Compteurs anonymes d'usage (2026-12-08) : tests commencés et terminés, souris le plus souvent en
        tête. Totaux par jour seulement — aucun membre, aucune réponse (``utils/compteurs.py``)."""
        try:
            noms = {mouse.id: mouse.label for mouse in load_catalog(MOUSE_DB_PATH)}
        except (CatalogError, OSError, ValueError):
            noms = {}             # sans catalogue lisible, les identifiants suffisent
        await ctx.send(resume(self.compteurs_path, noms))

    @stats_finder.error
    async def stats_finder_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("⛔ Cette commande est réservée aux membres ayant la permission « Gérer le serveur ».")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("❌ Cette commande doit être utilisée sur un serveur.")
        else:
            log.exception("Erreur dans !stats_finder", exc_info=error)
            await ctx.send("⚠️ Erreur inattendue en lisant les compteurs.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MouseFinderCog(bot))
