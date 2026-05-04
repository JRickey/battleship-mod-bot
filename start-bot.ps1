# start-bot.ps1 - launcher used by Task Scheduler / NSSM / manual run.
#
# Reads the bot token out of .env, sets BOT_CONFIG, then runs the bot
# from the project's venv. Logs to bot.log next to this script.

$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if (-not (Test-Path '.env')) {
    Write-Error ".env not found at $ProjectRoot\.env - copy .env.example and paste your DISCORD_BOT_TOKEN."
    exit 2
}

$tokenLine = Get-Content .env | Select-String '^DISCORD_BOT_TOKEN='
if (-not $tokenLine) {
    Write-Error "DISCORD_BOT_TOKEN line missing from .env"
    exit 2
}
$token = $tokenLine.ToString().Split('=', 2)[1].Trim().Trim('"').Trim("'")
if (-not $token -or $token -eq 'paste-your-token-here') {
    Write-Error "DISCORD_BOT_TOKEN in .env is empty or still the placeholder."
    exit 2
}

$env:DISCORD_BOT_TOKEN = $token
$env:BOT_CONFIG = 'config.yaml'
$env:PYTHONUNBUFFERED = '1'

$python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Error "venv python not found at $python - run 'python -m venv .venv' and 'pip install -r requirements.txt' first."
    exit 2
}

# From here on, switch off Stop mode: a long-running native process that
# logs to stderr (e.g. discord.py warnings) would otherwise terminate the
# script via PowerShell's ErrorRecord-from-stderr behavior. We also pipe
# through ForEach-Object to flatten ErrorRecord objects into plain strings
# so they don't render as red errors in the console / Tee'd log.
$ErrorActionPreference = 'Continue'

& $python -m src.bot 2>&1 |
    ForEach-Object { "$_" } |
    Tee-Object -FilePath (Join-Path $ProjectRoot 'bot.log') -Append
