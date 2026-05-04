# Deploying battleship-mod-bot on Oracle Cloud Free Tier

The Always Free Ampere A1 ARM tier gives you 4 OCPUs / 24 GB RAM (you can
take all of it as one VM, or split into up to 4 VMs). One small slice is
plenty for this bot.

## 1. Create the VM

1. Sign up at https://cloud.oracle.com (you'll need a credit card for ID
   verification; you will not be charged on the Free Tier).
2. **Compute -> Instances -> Create**.
3. Image: **Canonical Ubuntu 22.04** (or 24.04).
4. Shape: change to **Ampere -> VM.Standard.A1.Flex**, allocate
   **1 OCPU / 6 GB RAM** (well within Free Tier; bot uses <100 MB).
5. Networking: a public IPv4 is fine. SSH key: paste your `~/.ssh/id_*.pub`.
6. Create. Note the public IP.

## 2. Open the bot's outbound network (no inbound needed)

Discord bots open a *outbound* websocket to gateway.discord.gg, so you don't
need any ingress rules - the default Oracle "ssh only" works. If you want
to be paranoid, add an egress allow for 443/tcp to all and call it done.

## 3. Bootstrap the VM

```bash
ssh ubuntu@<your-ip>
sudo apt update && sudo apt -y upgrade
sudo apt -y install python3 python3-venv python3-pip git
sudo useradd --system --home /opt/battleship-mod-bot --shell /usr/sbin/nologin botuser
sudo install -d -o botuser -g botuser /opt/battleship-mod-bot
sudo -u botuser git clone https://github.com/<you>/battleship-mod-bot.git /opt/battleship-mod-bot
cd /opt/battleship-mod-bot
sudo -u botuser python3 -m venv .venv
sudo -u botuser .venv/bin/pip install -r requirements.txt
```

## 4. Configure

```bash
sudo -u botuser cp config.example.yaml config.yaml
sudo -u botuser nano config.yaml          # add canonical hashes, log channel id, exempt roles
sudo -u botuser cp .env.example .env
sudo -u botuser nano .env                 # paste DISCORD_BOT_TOKEN
sudo chmod 600 /opt/battleship-mod-bot/.env
```

## 5. Install and start the systemd service

```bash
sudo cp deploy/battleship-mod-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now battleship-mod-bot
sudo systemctl status battleship-mod-bot
```

Logs:
```bash
journalctl -u battleship-mod-bot -f
```

## 6. Updates

```bash
cd /opt/battleship-mod-bot
sudo -u botuser git pull
sudo -u botuser .venv/bin/pip install -r requirements.txt
sudo systemctl restart battleship-mod-bot
```

## 7. Adding a new canonical `BattleShip.o2r` hash after a release

On any machine (your laptop is fine):
```bash
python -m tools.hash_file path/to/new/BattleShip.o2r
```
Copy the printed sha256 into `config.yaml` -> `o2r.canonical_sha256`, commit,
`git pull` on the VM, `systemctl restart battleship-mod-bot`. The bot
re-reads config on startup.

## 8. Cost

Free. The Ampere A1 Always Free shape has no time limit. Outbound bandwidth
is 10 TB/month included; this bot uses <1 GB/month even on a busy server
(it only downloads attachments under the size cap, which it does anyway to
hash them).

## Backup escape hatch

If Oracle ever pulls the Always Free shape (they reclaim idle VMs, so log
in periodically), the same `systemd` unit and Python code work on:

- Hetzner CAX11 (~4 EUR/mo, ARM, identical setup)
- Any Raspberry Pi 4/5 you already own
- Fly.io free tier with `fly launch` (would need a Dockerfile - not
  shipped here, but a 4-line one works: `FROM python:3.11-slim`, copy
  the source, `pip install -r requirements.txt`, `CMD python -m src.bot`).
