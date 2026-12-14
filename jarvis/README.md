# Jarvis

Self-hosted chief of staff: Claude Agent SDK + Gmail + Calendar + Telegram.

    Telegram (you)  <->  bot.py  ->  agent.py (Claude, no shell/files/web)
                            |                |
                        policy.decide    11 narrow tools (tools.py)
                            |                |
                        send / invite    read, label, draft, hold, task, note
                                             |
                                   request_send -> SQLite approval queue

## Autonomy
| Runs alone | Needs your tap | Not possible |
|---|---|---|
| label mail, save drafts, calendar hold with no guests, tasks, local content notes | send email, invite with guests | delete, trash, forwarding/filters, payments, posting |

The Google token itself is broader than this (gmail.modify can send and trash). The limit is in the code,
so protect `token.json` like a password and review any new tool against this table.

## Setup (Python 3.10+)
1. `python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
2. `cp .env.example .env` and fill it in.
   - Anthropic API key from the Claude Console.
   - Telegram: create a bot with @BotFather; get your numeric id from a bot such as @userinfobot.
     Then press Start on your own bot.
3. Google Cloud: new project, enable Gmail API and Calendar API, configure the OAuth consent screen,
   create a "Desktop app" OAuth client, save the JSON as `credentials.json` here.
   While the consent screen is in "Testing", refresh tokens expire after 7 days. Publish it for personal use.
4. `python -m pytest -q`
5. `python -m jarvis run brief` (opens the browser once for Google sign-in).
6. `python -m jarvis` starts the bot and scheduler.

## Personalise
Nothing personal belongs in the repository. Keep yours in the two git-ignored files.

1. In `.env` set `JARVIS_USER_NAME`, `JARVIS_ROLE`, `JARVIS_TOPICS` and `JARVIS_TZ` (the default is UTC).
2. `cp style.md style.local.md`, then write your sign-off, tone and habits there. Jarvis uses it instead of `style.md`.
3. Change job times and prompts in `jarvis/jobs.py`.

## Use
`/brief` `/triage` `/admin` `/content` `/pending`, or just type. Each message is a fresh run;
reply to a message to carry it as context. Approvals expire after 24 hours.

## Schedule (in JARVIS_TZ, edit jarvis/jobs.py)
Brief 07:30 daily. Triage 10:15, 14:15, 18:15. Admin Saturday 09:00. Content Sunday 18:00.

## Always on
Jobs run only while the process runs. Use a small VM or home machine. On a headless box, do the Google
sign-in on your laptop first and copy `token.json` across. Example `/etc/systemd/system/jarvis.service`:

    [Service]
    User=jarvis
    WorkingDirectory=/opt/jarvis
    ExecStart=/opt/jarvis/.venv/bin/python -m jarvis
    Restart=on-failure
    [Install]
    WantedBy=multi-user.target

## Boundaries to keep
- Personal accounts only. Do not connect or forward employer mail, calendar or documents.
- Mail content goes to the Anthropic API, and briefs pass through Telegram (bot chats are not end-to-end encrypted).
- Prompt injection can still distort a summary or a draft. Read the recipient line before approving
  or sending any draft.
- `JARVIS_MAX_USD_PER_RUN` caps each run. Actual spend is logged in the `audit` table of `data/jarvis.db`.

## Not built yet
Voice, long-term memory across runs, WhatsApp, bank feeds.
