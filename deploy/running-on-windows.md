# Running battleship-mod-bot on Windows

Your venv, dependencies, and `config.yaml` (with canonical hashes wired in)
are already set up. The only remaining piece is the Discord bot token.

## 1. One-time: paste the token into `.env`

From the project root (`C:\path\to\battleship-mod-bot`):

```powershell
copy .env.example .env
notepad .env
```

Replace `paste-your-token-here` with the token you copied from the Discord
Developer Portal. Save and close. **Do not commit `.env`** — it's gitignored
already, but treat the token like a password.

## 2. Start the bot (manual run)

```powershell
cd C:\path\to\battleship-mod-bot
.venv\Scripts\Activate.ps1
$env:DISCORD_BOT_TOKEN = (Get-Content .env | Select-String '^DISCORD_BOT_TOKEN=').ToString().Split('=',2)[1]
python -m src.bot
```

You should see:
```
INFO battleship-mod-bot: Logged in as <YourBotName>#1234 (id=...) in 1 guild(s)
```

Stop with `Ctrl+C`.

If you see `discord.errors.LoginFailure: Improper token has been passed`,
the token in `.env` is wrong or stale - regenerate it in the Developer
Portal (**Bot tab -> Reset Token**) and paste the new one.

If you see `discord.errors.PrivilegedIntentsRequired`, you forgot to
enable the **Message Content Intent** and **Server Members Intent** on
the Bot tab of the Developer Portal. Toggle them on, save, restart.

## 3. Auto-start with Windows (recommended)

Two options. Task Scheduler is simpler; NSSM gives you a real Windows
service with restart-on-crash.

### Option A: Task Scheduler (no extra software)

1. Save this as `start-bot.ps1` in the project root:

   ```powershell
   $ErrorActionPreference = 'Stop'
   Set-Location 'C:\path\to\battleship-mod-bot'
   $env:DISCORD_BOT_TOKEN = (Get-Content .env | Select-String '^DISCORD_BOT_TOKEN=').ToString().Split('=',2)[1]
   $env:BOT_CONFIG = 'config.yaml'
   & '.\.venv\Scripts\python.exe' -m src.bot
   ```

2. Open **Task Scheduler** -> **Create Task** (not "Create Basic Task"):
   - **General** tab:
     - Name: `battleship-mod-bot`
     - Run whether user is logged on or not
     - Run with highest privileges: unchecked (the bot doesn't need it)
   - **Triggers** tab -> **New**:
     - Begin the task: **At log on**
     - (Or "At startup" if you want it before login - but that requires
       "Run whether user is logged on or not" which prompts for your
       Windows password.)
   - **Actions** tab -> **New**:
     - Action: Start a program
     - Program/script: `powershell.exe`
     - Arguments: `-ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\path\to\battleship-mod-bot\start-bot.ps1"`
   - **Settings** tab:
     - Allow task to be run on demand: checked
     - If the task fails, restart every: 1 minute, attempt up to 999 times
     - Stop the task if it runs longer than: unchecked
   - OK, enter your password if prompted.

3. Right-click the task -> **Run** to start it now. Verify it's running:
   in PowerShell, `Get-Process python` should show one process with high
   uptime.

4. Logs go to nowhere by default with this setup. To capture them,
   change the last line of `start-bot.ps1` to redirect:
   ```powershell
   & '.\.venv\Scripts\python.exe' -m src.bot *>> 'C:\path\to\battleship-mod-bot\bot.log'
   ```

### Option B: NSSM (proper Windows service)

1. Download NSSM from https://nssm.cc and put `nssm.exe` somewhere on PATH.
2. From an **Administrator** PowerShell:
   ```powershell
   nssm install battleship-mod-bot
   ```
3. In the GUI that pops up:
   - **Path:** `C:\path\to\battleship-mod-bot\.venv\Scripts\python.exe`
   - **Startup directory:** `C:\path\to\battleship-mod-bot`
   - **Arguments:** `-m src.bot`
   - **Environment** tab: add
     ```
     DISCORD_BOT_TOKEN=<your token>
     BOT_CONFIG=config.yaml
     ```
   - **I/O** tab: set Output and Error to a log file path inside the project.
   - Install service.
4. Start it: `nssm start battleship-mod-bot` (or use `services.msc`).
5. Stop / restart: `nssm stop battleship-mod-bot`, `nssm restart battleship-mod-bot`.

NSSM auto-restarts on crash by default, so it's the more bulletproof
option if you plan to leave the bot running indefinitely.

## 4. Updating

When you cut a new BattleShip release, hash the new `BattleShip.o2r`:

```powershell
.\.venv\Scripts\python.exe -m tools.hash_file path\to\new\BattleShip.o2r
```

Add the printed sha256 to the top of `o2r.canonical_sha256:` in
`config.yaml` (and optionally `config.example.yaml` if you want the
default to track HEAD). Restart the bot to pick up the new config:

- Manual run: Ctrl+C, restart.
- Task Scheduler: right-click the task -> End, then Run.
- NSSM: `nssm restart battleship-mod-bot`.

## 5. Caveats specific to running on a PC

- **Sleep / hibernate kills the bot.** If your PC sleeps overnight, the
  bot stops moderating until it wakes. Either disable sleep on AC power
  (`powercfg /change standby-timeout-ac 0`) or accept the gap.
- **No static IP needed** - Discord bots open an outbound websocket to
  Discord, so your home network setup doesn't matter.
- **Keep your PC on.** If reliability becomes a problem, move to Fly.io
  or a cheap VPS later. The bot is small enough that the move is a
  copy-paste of `src/`, `tools/`, `config.yaml`, and `.env` to a Linux
  host plus the systemd unit in `deploy/`.
