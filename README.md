# Kenyon AI: deploy kit

Everything needed to run Kenyon AI on any server, with one command:

- the chat app (LibreChat) with the Kenyon Assistant
- the Company Policy System (LiteLLM + Presidio), which masks company and personal data
  before anything reaches OpenAI and shows a policy checklist on every reply
- the file workspace (code interpreter), which makes Word, Excel and PDF files
- staff access restrictions

The kit holds only **our** settings. LibreChat, LiteLLM and the code interpreter are
downloaded at exact, tested versions (`versions.env`), so updates from those projects never
conflict with our changes.

## First install

You need a Linux server (or Mac) with **Docker**, **git** and **curl**, about **15 GB** of
free disk, and the company **OpenAI API key**.

```bash
git clone https://github.com/beginnerloc-sit/kenyon-ai-deploy.git kenyon-ai
cd kenyon-ai
./kenyon setup
```

Setup asks four things once: the chat address, whether staff may sign themselves up, the
OpenAI key (hidden as you type) and the admin accounts. Then it:

1. downloads LibreChat and the code interpreter at the pinned versions
2. generates every password and key (they stay on the server, never in git)
3. copies in our configuration and builds the file workspace (the first time takes 20–40 min)
4. starts everything, loads the 11 guardrails and the staff restrictions
5. runs the tests and prints the addresses

Running `./kenyon setup` again is safe: it keeps existing secrets and data.

### On Windows

The kit runs inside WSL (the Linux that Docker Desktop already uses), not in PowerShell.

1. Install **Docker Desktop** and keep the default *Use the WSL 2 based engine*.
2. In PowerShell (as administrator): `wsl --install -d Ubuntu`, restart, and create the
   Ubuntu user it asks for.
3. Docker Desktop → Settings → Resources → WSL integration → turn on **Ubuntu**.
4. Open **Ubuntu** from the Start menu and run the install **there**, in your Linux home
   folder (not on C:):
   ```bash
   cd ~
   git clone https://github.com/beginnerloc-sit/kenyon-ai-deploy.git kenyon-ai
   cd kenyon-ai
   ./kenyon setup
   ```
5. Let other PCs in: allow inbound TCP **3080** in Windows Firewall (PowerShell as admin):
   ```powershell
   New-NetFirewallRule -DisplayName "Kenyon AI" -Direction Inbound -Protocol TCP -LocalPort 3080 -Action Allow
   ```
6. To keep it running: Docker Desktop → Settings → General → *Start Docker Desktop when you
   sign in*, and set the PC to never sleep. Kenyon AI is only up while Docker Desktop runs,
   so a PC that someone signs out of or restarts takes it down until they sign back in.

Give Docker at least 8 GB of memory: create `C:\Users\<you>\.wslconfig` with
`[wsl2]` and `memory=8GB` on the next line, then run `wsl --shutdown`.

## Everyday commands

| Command | What it does |
|---|---|
| `./kenyon status` | What is running |
| `./kenyon add-user` | Create a staff account |
| `./kenyon test` | Check chat, file workspace, staff limits and masking |
| `./kenyon backup` | Back up chats, users, policies and files to `backups/` |
| `./kenyon logs litellm` | Follow the policy system's logs |
| `./kenyon help` | Everything else |

## Changing settings

The files in `config/` and `seed/` are the source of truth. Edit them here, commit, then on
each server:

```bash
git pull
./kenyon apply
```

| To change | Edit |
|---|---|
| Client names, quotation/PO number formats | `config/litellm/presidio-recognizers.json` |
| Models offered | `config/litellm/config.yaml` |
| Kenyon Assistant instructions, file upload rules | `config/librechat/librechat.yaml` |
| Policy checklist wording | `config/litellm/guardrail_notice.py` (`LABELS`) |
| Guardrails | the policy dashboard, then `./kenyon save-settings` and commit `seed/` |
| What staff can use | `seed/user-role-permissions.json` |

If someone changed a guardrail in the dashboard, `./kenyon apply` keeps their change and tells
you. Use `./kenyon save-settings` to keep it in the kit, or
`./kenyon apply --reset-guardrails` to put the kit's version back.

## Staying up to date with LibreChat and LiteLLM

```bash
./kenyon upgrade
```

This backs up first, moves to the newest versions, re-applies our settings and runs the
tests. If a test fails it offers to roll back. When it passes, commit `versions.env` so every
server runs the same tested versions:

```bash
git add versions.env && git commit -m "Upgrade to tested versions"
```

Other servers then just run `git pull && ./kenyon apply`.

Read the LibreChat and LiteLLM release notes before upgrading the production server; try it
on a test machine first. The piece most likely to need attention after a LiteLLM upgrade is
the policy checklist plug-in (`guardrail_notice.py`); the tests check it.

## Before going live

- **HTTPS**: put the chat app (port 3080) behind the company's HTTPS proxy or load balancer,
  then set the chat address to the `https://` name (edit `kenyon.conf`, run `./kenyon apply`).
- **Firewall**: staff need port 3080 only. Ports 4000 (policy dashboard) and 3000 (admin panel)
  are for IT only.
- **Backups**: schedule `./kenyon backup` (for example nightly with cron) and copy `backups/`
  to safe storage. Backups contain secrets and company data.
- **Self sign-up**: if staff may sign themselves up, anyone who can reach the address can create
  an account. Turn it off in `kenyon.conf` (`ALLOW_REGISTRATION=false`) and use
  `./kenyon add-user` if the server is reachable beyond the office network.

## Restoring

```bash
./kenyon restore backups/2026-12-18_093000
```

On a new server: run `./kenyon setup --no-admin` first, then restore the backup.

## What is where on the server

```
kenyon-ai/
  kenyon            the command
  versions.env      tested versions (in git)
  config/  seed/    our settings (in git)
  kenyon.conf       this server's answers (not in git)
  app/              downloaded LibreChat + code interpreter, secrets, data (not in git)
  backups/          backups (not in git)
```
