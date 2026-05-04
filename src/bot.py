"""battleship-mod-bot - Discord moderation bot.

Scans message attachments for BattleShip.o2r (canonical hash) and N64 ROMs,
and watches message text for known file-host links. Configurable via YAML.

Run with:
    DISCORD_BOT_TOKEN=... BOT_CONFIG=config.yaml python -m src.bot
"""

from __future__ import annotations

import logging
import os
import re
import sys
from typing import Iterable
from urllib.parse import urlparse

import discord
import yaml
from discord.ext import commands

from src.scanner import ScanConfig, ScanResult, domain_matches, scan_attachment


logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("battleship-mod-bot")


# discord.py logs a WARNING about missing voice deps (PyNaCl, davey, ...)
# every startup if those optional deps aren't installed. We don't do voice.
# Drop the noise so PowerShell hosts don't render it as a scary red
# NativeCommandError.
class _DropVoiceDepWarning(logging.Filter):
    def filter(self, record):
        return "voice will NOT be supported" not in record.getMessage()


logging.getLogger("discord.client").addFilter(_DropVoiceDepWarning())


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_scan_config(cfg: dict) -> ScanConfig:
    rom = cfg["rom"]
    o2r = cfg["o2r"]
    scanning = cfg["scanning"]
    return ScanConfig(
        rom_min_size_bytes=int(rom["min_size_bytes"]),
        rom_extensions=tuple(rom.get("extensions", [".z64", ".n64", ".v64"])),
        rom_sha256_blocklist=set((h or "").lower() for h in (rom.get("sha256_blocklist") or [])),
        o2r_canonical_sha256=set((h or "").lower() for h in (o2r.get("canonical_sha256") or [])),
        scan_containers=bool(scanning.get("scan_containers", True)),
        max_container_entries=int(scanning.get("max_container_entries", 2000)),
    )


URL_RE = re.compile(r"https?://[^\s<>\)\]]+", re.IGNORECASE)


def _domain_of(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        return host.lower()
    except ValueError:
        return ""


def _extract_domains(text: str) -> Iterable[str]:
    for url in URL_RE.findall(text or ""):
        d = _domain_of(url)
        if d:
            yield url, d


def _is_exempt(member: discord.abc.User, exempt_roles: set) -> bool:
    if not isinstance(member, discord.Member):
        return False
    if member.guild_permissions.administrator:
        return True
    return any(r.name in exempt_roles for r in member.roles)


def main() -> int:
    token = os.environ.get("DISCORD_BOT_TOKEN")
    if not token:
        print("DISCORD_BOT_TOKEN environment variable not set.", file=sys.stderr)
        return 2

    cfg_path = os.environ.get("BOT_CONFIG", "config.yaml")
    if not os.path.exists(cfg_path):
        print(f"Config file not found: {cfg_path}", file=sys.stderr)
        return 2

    cfg = load_config(cfg_path)
    scan_cfg = make_scan_config(cfg)
    max_attachment_bytes = int(cfg["scanning"]["max_attachment_bytes"])
    exempt_roles = set(cfg["discord"].get("exempt_roles", []) or [])
    guild_allowlist = set(int(g) for g in (cfg["discord"].get("guild_ids") or []))
    log_channel_id = cfg["discord"].get("log_channel_id")

    intents = discord.Intents.default()
    intents.message_content = True
    intents.members = True
    bot = commands.Bot(command_prefix="!bsmodbot ", intents=intents)

    async def log_action(message: discord.Message, result: ScanResult, action: str) -> None:
        log.warning(
            "[%s] guild=%s channel=%s author=%s reason=%s detail=%s",
            action,
            message.guild.id if message.guild else "-",
            getattr(message.channel, "name", "?"),
            f"{message.author} ({message.author.id})",
            result.reason,
            result.detail,
        )
        if not log_channel_id:
            return
        ch = bot.get_channel(int(log_channel_id))
        if ch is None:
            return
        try:
            await ch.send(
                f":no_entry: **{result.reason}** - action: `{action}`\n"
                f"User: {message.author.mention} (`{message.author.id}`)\n"
                f"Channel: {message.channel.mention}\n"
                f"Detail: `{result.detail or '-'}`"
            )
        except discord.HTTPException as e:
            log.error("Failed to write log message: %s", e)

    async def punish(message: discord.Message, result: ScanResult, *,
                     delete: bool, ban: bool, delete_message_seconds: int = 0) -> None:
        action = []
        if delete:
            try:
                await message.delete()
                action.append("delete")
            except discord.HTTPException as e:
                log.error("Failed to delete message %s: %s", message.id, e)
        if ban and isinstance(message.author, discord.Member):
            try:
                await message.guild.ban(
                    message.author,
                    reason=f"battleship-mod-bot: {result.reason}",
                    delete_message_seconds=delete_message_seconds,
                )
                action.append("ban")
            except discord.HTTPException as e:
                log.error("Failed to ban %s: %s", message.author, e)
        await log_action(message, result, "+".join(action) or "noop")

    @bot.event
    async def on_ready():
        log.info("Logged in as %s (id=%s) in %d guild(s)",
                 bot.user, bot.user.id if bot.user else "?", len(bot.guilds))

    @bot.event
    async def on_message(message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        if guild_allowlist and message.guild.id not in guild_allowlist:
            return
        if _is_exempt(message.author, exempt_roles):
            await bot.process_commands(message)
            return

        # 1. Attachments
        for att in message.attachments:
            if att.size > max_attachment_bytes:
                continue
            try:
                data = await att.read()
            except (discord.HTTPException, discord.NotFound) as e:
                log.warning("Failed to fetch attachment %s: %s", att.filename, e)
                continue

            result = scan_attachment(att.filename, data, scan_cfg)
            if result and result.matched:
                actions = cfg["actions"]["on_rom_or_canonical_o2r"]
                await punish(
                    message, result,
                    delete=actions["delete"],
                    ban=actions["ban"],
                    delete_message_seconds=int(actions.get("delete_message_seconds", 0)),
                )
                return

        # 2. Links
        block = cfg["links"].get("blocklist") or []
        warn = cfg["links"].get("warn_only") or []
        for url, dom in _extract_domains(message.content or ""):
            if domain_matches(dom, block):
                actions = cfg["actions"]["on_blocked_link"]
                await punish(
                    message,
                    ScanResult(True, "Blocked file-host link", url),
                    delete=actions["delete"], ban=actions["ban"],
                )
                return
            if domain_matches(dom, warn):
                actions = cfg["actions"]["on_warn_link"]
                await punish(
                    message,
                    ScanResult(True, "Suspect file-host link", url),
                    delete=actions["delete"], ban=actions["ban"],
                )
                return

        await bot.process_commands(message)

    bot.run(token, log_handler=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
