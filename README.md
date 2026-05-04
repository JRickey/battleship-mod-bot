# battleship-mod-bot

Discord moderation bot for the BattleShip (SSB64 PC port) community. Watches
every uploaded attachment and message body, deletes anything that looks like
a copyrighted ROM dump or the canonical `BattleShip.o2r` archive, and bans
the offender. Modder `.o2r` files (built from a recompiled decomp with their
own changes) pass through cleanly because their SHA-256 differs from the
canonical build.

## What it catches

| Signal                                                         | Action          |
| -------------------------------------------------------------- | --------------- |
| Attachment SHA-256 matches a configured `BattleShip.o2r` build | delete + ban    |
| Attachment SHA-256 matches a configured ROM dump               | delete + ban    |
| Attachment starts with N64 ROM magic (`80371240` etc.)         | delete + ban    |
| `*.z64` / `*.n64` / `*.v64` filename + size >= 4 MiB           | delete + ban    |
| Any of the above found *inside* a `.zip` / `.o2r`              | delete + ban    |
| Message contains a hard-blocked file-host link (Mediafire etc) | delete          |
| Message contains a soft-blocked link (Drive, Dropbox, OneDrive)| delete          |

A modder's custom `.o2r` is **not** caught: it has different bytes than the
canonical build, so its SHA-256 won't match, and it doesn't contain a banned
sub-asset. They can share away.

## Quick start (local, for testing)

```bash
git clone <this-repo> battleship-mod-bot
cd battleship-mod-bot
python -m venv .venv
.venv\Scripts\activate         # PowerShell:  .venv\Scripts\Activate.ps1
pip install -r requirements.txt

cp config.example.yaml config.yaml
cp .env.example .env
# Edit .env: paste your bot token
# Edit config.yaml: add your canonical hashes (see below)

python -m src.bot
```

Run the unit tests:
```bash
pip install pytest
pytest
```

## Adding canonical hashes

After you build a release of `BattleShip.o2r`, hash it and add the hex string
to `config.yaml` under `o2r.canonical_sha256`:

```bash
python -m tools.hash_file path/to/BattleShip.o2r
# -> sha256: 1234abcd...
```

Same flow for `baserom.us.z64` if you want to blocklist a specific dump on
top of the generic header / extension rules. Add to `rom.sha256_blocklist`.

You can list every entry inside an `.o2r` (since it's just a zip) for
debugging with `python -m tools.hash_file --inside path/to/BattleShip.o2r`.

## Discord setup

1. Visit https://discord.com/developers/applications -> **New Application**.
2. **Bot** tab:
   - Reset Token, copy it into `.env` as `DISCORD_BOT_TOKEN`.
   - Enable **MESSAGE CONTENT INTENT** and **SERVER MEMBERS INTENT**.
3. **OAuth2 -> URL Generator**:
   - Scopes: `bot`
   - Bot permissions: `View Channels`, `Send Messages`, `Manage Messages`,
     `Read Message History`, `Ban Members`.
   - Open the generated URL, invite the bot to your server.
4. Make sure the bot's role is **above** the roles of users you want it to
   moderate (Discord won't let a lower role ban a higher one).
5. Optional: set a log channel and put its ID in `config.yaml`
   (`discord.log_channel_id`). Right-click the channel with Developer Mode on
   to copy the ID.

## Deploying on Oracle Cloud Free Tier

See `deploy/oracle-cloud-setup.md`.

## Configuration reference

See heavily-commented `config.example.yaml`. Key knobs:

- `discord.guild_ids` - lock the bot to specific guilds (defense in depth if
  the token leaks and the bot gets pulled into another server).
- `discord.exempt_roles` - role names that bypass scanning (mods, admins).
- `scanning.max_attachment_bytes` - skip oversized uploads (default 200 MiB).
- `scanning.scan_containers` - extract zip / .o2r and scan entries.
- `links.blocklist` vs `links.warn_only` - hard delete+ban vs delete-only.
- `actions.*` - per-category delete / ban toggles.

## What it does **not** do

- Scan `.rar` or `.7z` (would need extra deps; SHA + magic-byte checks
  already catch the common case where the ROM itself is the attachment).
- Scan `.otr` (MPQ) interiors. Whole-file SHA still works.
- OCR images, scan video frames, or follow links to fetch what's behind them
  (would need to host an outbound fetcher; out of scope, easy to abuse).
- Apply automod-style fuzzy text matching - link blocklist is exact-domain.

## License

MIT.
