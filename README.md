# Chatflow Assistant

A **human-in-the-loop AI chat reply assistant**. It helps a human operator read
conversation context, generate natural reply suggestions with AI, edit/review a
reply, and optionally **type** the approved reply into the currently focused
text field.

> **IMPORTANT SAFETY BOUNDARY:** Chatflow Assistant **never sends messages**.
> It never presses Enter, never clicks a Send button, never submits forms, and
> never interacts with any specific chat platform. Every message is reviewed
> and sent **manually by the human operator**.

---

## Table of contents

- [Project overview](#project-overview)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running the application](#running-the-application)
- [Environment variables](#environment-variables)
- [How AI generation works](#how-ai-generation-works)
- [WhatsApp Web workflow](#whatsapp-web-workflow)
- [Content moderation](#content-moderation)
- [Training the AI (Knowledge Base)](#training-the-ai-knowledge-base)
- [How human review works](#how-human-review-works)
- [How autotyping works](#how-autotyping-works)
- [Deployment (cloud backend + local agent)](#deployment-cloud-backend--local-agent)
- [Safety limitations](#safety-limitations)
- [Testing](#testing)
- [API endpoints](#api-endpoints)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## Project overview

The operator pastes the recent conversation context into the dashboard. The AI
service drafts **three distinct reply suggestions** in a chosen tone. Each
suggestion can be edited, regenerated, copied, or typed into a text field via a
safe autotype helper with a countdown and an **ESC emergency stop**.

Key features:

- AI reply generation (OpenAI API) for six tones: Friendly, Casual,
  Professional, Warm, Short, Conversational.
- **Training knowledge base**: store your own guidelines, example replies,
  frequently used phrases, and custom instructions so every AI suggestion
  follows how *you* want to sound. A generic **Custom Freelancer Writing
  Profile** is included (fully editable, no platform-specific bias).
- **Choose any AI model**: pick from a list of popular models (or type any model
  name) in Settings — the choice is applied to every generation and shown in the
  dashboard.
- Editable suggestion cards with live character/word counters.
- Human review gate displayed on every suggestion.
- Repetition detection (similarity checker).
- Reply quality checker (empty, too short, excessive punctuation, duplicate
  wording, potentially unsafe wording).
- Local-only conversation history (SQLite). Credentials are never stored.
- Safe autotype with visible countdown, cancellation, and ESC stop.
- Dark/Light theme, persisted settings.

---

## Architecture

```
Browser (HTML/CSS/JS)  <---HTTP--->  FastAPI backend  <---> OpenAI API
     |                                    |
 dashboard.html                    services/
 autotype.js (countdown UI)         ai_service.py     (provider-agnostic AI)
 history.js                        similarity.py      (writing-quality aid)
 chat.js                           reply_checker.py   (rule-based checks)
                                   autotype_service.py(PyAutoGUI typing)
                                   models/ + database.py (SQLite via SQLAlchemy)
```

- **Backend:** FastAPI + Pydantic + SQLAlchemy + SQLite. API key only stored in
  `.env`, never logged, never sent to the frontend.
- **Frontend:** vanilla HTML/CSS/JS. No framework. Uses `fetch` against the API.
- **AI service:** `AIService` is a thin, provider-agnostic wrapper. Swapping to
  another provider only requires a new implementation of the same interface.
- **Autotype:** PyAutoGUI types into whatever field the OS has focused. The
  browser handles the visible countdown; the backend handles actual typing with
  ESC detection via `GetAsyncKeyState` (works even when the browser window is
  not focused).

## Requirements

- Windows 10/11 (tested dev environment) — also runs on macOS/Linux with caveats
  for the autotype module.
- Python **3.12+** (3.14 works).
- An OpenAI API key.

## Installation

```powershell
cd chatflow-assistant

python -m venv venv
.\venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Create your environment file
Copy-Item .env.example .env
```

Then edit `.env` and set `OPENAI_API_KEY=sk-...` (get one at
https://platform.openai.com/api-keys). You can also point `OPENAI_BASE_URL` at
any OpenAI-compatible endpoint.

## Running the application

```powershell
.\venv\Scripts\python.exe run.py
```

or with auto-reload:

```powershell
.\venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload
```

Open: <http://127.0.0.1:8000>

## Environment variables

See `.env.example`. Values used by the backend:

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | — | OpenAI API key (never committed). |
| `OPENAI_MODEL` | `gpt-4o-mini` | Default model used for generation (override anytime in Settings → AI model). |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Override for compatible providers. |
| `DATABASE_URL` | `sqlite:///./chatflow.db` | Local database. |
| `CORS_ORIGINS` | localhost:8000 | Comma-separated allowed origins. |
| `APP_ENV` | `development` | Environment: development / production / test. |
| `LOG_LEVEL` | `INFO` | Logging verbosity. |
| `DEFAULT_TONE` | `Friendly` | Default suggestion tone. |
| `DEFAULT_RESPONSE_LENGTH` | `Medium` | Default response length (Short/Medium/Long). |
| `TEMPERATURE` | `0.8` | AI temperature (0.0–2.0). |
| `DEFAULT_COUNTDOWN_SECONDS` | `5` | Default autotype countdown. |
| `DEFAULT_TYPING_INTERVAL` | `0.01` | Keystroke delay during autotype. |
| `AUTOTYPE_ENABLED` | `false` | Autotype is off until enabled in Settings. |
| `THEME` | `dark` | Default UI theme. |
| `AUTOTYPE_MODE` | `local` | `local` (PyAutoGUI in this process) or `agent` (delegated to `local_agent/`). |
| `AGENT_CALLBACK_URL` | — | (agent mode) Server → agent address, e.g. `http://127.0.0.1:8799`. |
| `AGENT_PUBLIC_URL` | `http://127.0.0.1:8799` | (agent mode) Address the browser dashboard uses to reach the agent. |
| `AUTH_REQUIRED` | `false` | Require `X-API-Key` on all `/api/*` (except health/config). |
| `API_KEY` | — | The shared key used when `AUTH_REQUIRED=true`. |
| `RATE_LIMIT_REQUESTS` | `0` | Per-IP request cap per window; `0` disables. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit window length. |
| `PUBLIC_API_BASE` | — | Public API base advertised via `/api/config`. |

## How AI generation works

1. The operator pastes conversation context (customer and operator turns).
2. `POST /api/chat/generate` sends the context, tone, optional response length
   (Short/Medium/Long), and an optional modifier (more engaging / more direct /
   more polite / more confident / more empathetic) to `AIService`.
3. The system prompt instructs the model to act as a drafting assistant: never
   claim to be human, never invent facts about the operator, never perform or
   claim actions the operator did not take, and output plain reply text only.
4. Three suggestions are returned, separated by a marker line and parsed into a
   list. Each is run through the **reply quality checker** (showing an
   **Excellent / Good / Needs Improvement** badge plus any warnings directly on
   the card) and the **similarity detector**.
5. The **Improve Reply** feature rewrites an existing reply using one of nine
   modes (more natural, shorter, longer, friendlier, more professional, fix
   grammar, improve clarity, remove repetition, less robotic) or a custom
   instruction, without replacing the original until the human chooses to use it.

Generated replies are scored as **Excellent / Good / Needs Improvement** (a
heuristic writing-quality aid, clearly not scientifically validated).

Generation and improvement are **read-only**: the API never queues, submits, or
sends anything.

## WhatsApp Web workflow

Chatflow Assistant supports a **General Chat** mode and a **WhatsApp Web** mode.
The platform selector is on the Dashboard next to tone/length controls. Your
choice is saved locally in the browser (localStorage) and restored on refresh.

### Setup (WhatsApp Web)

1. Open [https://web.whatsapp.com](https://web.whatsapp.com) in your browser and sign in.
2. Open the conversation you want to reply to.
3. In Chatflow Assistant, set **Platform** to **WhatsApp Web**.

No WhatsApp account data, tokens, cookies, or credentials are ever requested or
stored by Chatflow Assistant. The app does not connect to WhatsApp.

### Conversation input

- Copy/paste the recent conversation from WhatsApp Web into the **Conversation
  Context** box (label speakers, e.g. `Customer:` / `Operator:`).
- When WhatsApp Web mode is selected, the context placeholder and a
  "WhatsApp Web mode" badge indicate the active mode. The placeholder only
  updates when the context box is empty (it never overwrites your text).

### AI reply generation

- Click **Generate Replies** to draft suggestions. In WhatsApp Web mode a small
  platform hint is added to the generation request so replies stay short,
  conversational, friendly, and emoji-appropriate (without long/formal blocks).
- General Chat mode behaves exactly as before.
- You can edit, regenerate, improve, or copy any suggestion. All moderation and
  quality checks still apply.

### Autotype into WhatsApp Web (human-approved)

1. Review/edit a suggestion and (if flagged) explicitly **Approve** it.
2. Click **⌨️ Type Into Chat**.
3. A visible countdown runs. During the countdown, switch to the WhatsApp Web
   tab and **click into the WhatsApp message input field** (the app shows this
   reminder in WhatsApp mode).
4. After the countdown, the approved text is typed into the currently focused
   field. The app **never presses Enter, never clicks Send, and never submits**.
5. Review the typed message in WhatsApp yourself and **manually press Send** only
   when you approve it.

### Emergency stop

- Press **ESC** at any time to stop typing (works globally on Windows via the
  backend key-state check, even when the browser is not focused) or click
  **Cancel** during the countdown. If stopped mid-way, the text may be partial —
  review the field before deciding what to do.

## Content moderation

A built-in rule-based **safety classifier** (`backend/services/moderation.py`)
runs before and after every AI interaction:

- **Before generation** — the incoming conversation context is classified. If it
  is `BLOCK`ed (e.g. explicit requests, minor-safety, non-consensual, threats,
  violence), the model is **never called** and the API returns `blocked: true`
  with a manual-review message.
- **After generation** — every generated, improved, and edited reply is
  classified, and the verdict (`SAFE / SEXUAL / EXPLICIT_SEXUAL /
  SEXUAL_HARASSMENT / NON_CONSENSUAL_SEXUAL / MINOR_SAFETY / VIOLENCE /
  SELF_HARM / HATE / THREAT / OTHER_UNSAFE`) is returned alongside the text.
- **In the UI** — each suggestion card shows a colored badge and disables
  Copy/Type for `WARN`/`HUMAN_REVIEW` content until you click **✔ Approve**.
  `BLOCK`ed suggestions can never be copied or typed. Editing a reply resets
  approval and re-checks it.
- **Before typing** — the autotype pipeline refuses `BLOCK` content outright and
  refuses `WARN`/`HUMAN_REVIEW` content unless explicitly approved.
- **Stored locally** — verdicts are saved with conversation history (SQLite) so
  you can audit what was flagged.
- **Fails closed** — if the classifier ever errors, content is treated as
  `HUMAN_REVIEW` (never silently allowed).

The classifier is intentionally conservative about false positives: neutral
contexts (education, medical, art, dictionaries…) and protective/refusal
messages are not blocked.

## Training the AI (Knowledge Base & Writing Profiles)

The **Knowledge Base** page (under "Knowledge Base" in the sidebar, or
`/dashboard#knowledge`) lets you guide the AI with **in-context learning**
(no model fine-tuning needed):

- **Guidelines** — free-form rules the AI must follow for every suggestion
  (tone, values, what to do/avoid, how to handle common situations).
- **Frequently used phrases** — phrases the AI may use where appropriate.
- **Custom instructions** — additional rules that override defaults.
- **Example replies** — paste `conversation → ideal reply` pairs the AI uses as
  a style reference (few-shot prompting).
- **Enable / disable** toggle — turn your training content on or off per-session.
- **Reset to Default** — clears custom content back to a clean, generic state.

In addition, the **Custom Freelancer Writing Profile** system lets you create,
edit, delete, duplicate, activate, deactivate, and reset multiple writing
profiles. Each profile can define your role, communication style, preferred
tone, topics to discuss/avoid, custom instructions, example replies, greeting
and closing preferences, and preferred minimum/maximum reply length. Only one
profile is active at a time. The profile selected in **Settings → Active writing
profile** is injected into every generation, improvement, and alternative
request (falling back to the profile flagged as active). Profiles are stored
**locally in SQLite** and contain no credentials, tokens, or platform account
data.

> **Note:** this is instruction/example "training" (in-context learning), not
> model fine-tuning. It is instant, safe, and fully editable by you. The bundled
> profile is generic and platform-agnostic — no Cloudworkers rules, policies,
> or credentials are hard-coded anywhere.

## How human review works

- Every suggestion card shows the badge **AI GENERATED — REVIEW BEFORE SENDING**.
- A persistent banner states: *"You are responsible for reviewing and manually
  sending this message. The application never sends messages automatically."*
- Suggested text is fully editable before copying or typing.
- The application contains **no send endpoint** (`/api/send` and
  `/api/auto-send` do not exist).

## How autotyping works

```
Select a reply → edit/review it → click "Type Into Chat"
     → 5-second visible countdown
     → operator clicks into the target text field
     → PyAutoGUI types the approved text into the focused field
     → modal shows "AWAITING YOUR APPROVAL" (nothing was sent)
     → operator reviews it in the chat field
     → operator manually clicks Send (the app never does)
```

Guarantees:

- **Visible countdown** with a live number and Cancel button.
- **Post-type approval checkpoint** — after typing, the modal switches to an
  "AWAITING YOUR APPROVAL" state: the app confirms nothing was sent and reminds
  you to press Send yourself.
- **ESC emergency stop** — detected both by the browser (when focused) and by
  the backend via the Windows global key state (`GetAsyncKeyState`), so ESC
  works even after you switch focus to another window.
- Never presses Enter. Never clicks. Never submits a form. Never touches a Send
  button. Never selects or navigates browser windows. Never detects or
  interacts with any specific platform.
- Autotype must be **explicitly enabled** in Settings before it works at all.
- Countdown duration and typing interval are configurable.
- **Deployment modes**: `AUTOTYPE_MODE=local` keeps PyAutoGUI in this process
  (development); `AUTOTYPE_MODE=agent` delegates typing to the local Windows
  agent (`local_agent/`) — see below.

## Deployment (cloud backend + local agent)

The project is deliberately split for production:

```
                    INTERNET
                       │
                       ▼
              ┌─────────────────┐
              │  Cloud Backend  │   FastAPI + AI + moderation + SQL
              │  (Railway/Render)│  PostgreSQL via DATABASE_URL
              └────────┬────────┘
                       │  HTTPS  (X-API-Key auth, rate limited)
                       ▼
              ┌─────────────────┐
              │  User's Windows │   local_agent/ — the ONLY PyAutoGUI
              │    Computer     │   ESC emergency stop + countdown live here
              └────────┬────────┘
                       ▼
                Focused text box
```

**Why:** a cloud server has no desktop environment and cannot type into your
PC. PyAutoGUI, the ESC emergency stop, and the countdown must stay on your
Windows machine. The cloud never runs PyAutoGUI.

### Cloud (Railway or Render)

1. Push to GitHub, then create a service from the repo.
   - **Railway**: pick the Dockerfile (`railway.json` included).
   - **Render**: use a Blueprint from `render.yaml`, or a Web Service with
     build command `pip install -r requirements-cloud.txt` and start command
     `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`.
2. Add a **PostgreSQL** database and set `DATABASE_URL` to its connection
   string. (SQLite is fine for local development; use Postgres in production
   because Render/Railway filesystems are ephemeral.)
3. Set environment variables:
   - `OPENAI_API_KEY`
   - `AUTH_REQUIRED=true` and `API_KEY=<a long random secret>`
   - `AUTOTYPE_MODE=agent`
   - `AGENT_CALLBACK_URL=http://127.0.0.1:8799` (server → agent)
   - `AGENT_PUBLIC_URL=http://127.0.0.1:8799` (browser → agent)
   - `CORS_ORIGINS` to include your dashboard origin(s)
   - optional `RATE_LIMIT_REQUESTS` (e.g. 120/min) and `PUBLIC_API_BASE`
4. The `/api/health` endpoint is the health check.

### Local Windows agent

See [`local_agent/README.md`](local_agent/README.md). In short:

```powershell
python -m pip install -r .\local_agent\requirements-agent.txt
$env:CHATFLOW_API_URL = "https://your-app.onrender.com"
$env:CHATFLOW_API_KEY = "your-cloud-api-key"
python -m local_agent.app            # listens on 127.0.0.1:8799
```

The agent re-verifies every text against the cloud moderation endpoint before
typing (fails closed if the cloud is unreachable), then types into the focused
field with ESC as an emergency stop.

### Security properties

- The OpenAI key is only in the cloud server's environment — never in the
  browser, never in the agent.
- All `/api/*` requests (except `/api/health` and `/api/config`) require the
  `X-API-Key` header when `AUTH_REQUIRED=true`. The dashboard stores the key in
  the browser (localStorage) and retries once with a prompt on 401.
- In-memory rate limiting can be enabled per-IP for the public API.
- HTTPS is terminated by the platform (Render/Railway) and the app trusts
  proxy headers (`--proxy-headers`).

Guarantees:

- **Visible countdown** with a live number and Cancel button.
- **Post-type approval checkpoint** — after typing, the modal switches to an
  "AWAITING YOUR APPROVAL" state: the app confirms nothing was sent and reminds
  you to press Send yourself.
- **ESC emergency stop** — detected both by the browser (when focused) and by
  the backend via the Windows global key state (`GetAsyncKeyState`), so ESC
  works even after you switch focus to another window.
- Never presses Enter. Never clicks. Never submits a form. Never touches a Send
  button. Never selects or navigates browser windows. Never detects or
  interacts with any specific platform.
- Autotype must be **explicitly enabled** in Settings before it works at all.
- Countdown duration and typing interval are configurable.

## Safety limitations

- This tool is a **keyboard-assistance helper and a writing aid**. It is not a
  macro for automating conversations.
- The human operator remains fully responsible for content, platform rules, and
  for reviewing every message **before** sending.
- The similarity checker is a **writing-quality aid only** — it exists to help
  you avoid repetitive wording. It is not a bot-detection evade.
- No platform credentials, cookies, tokens, or passwords are ever requested,
  collected, stored, or transmitted by this application. The generic writing
  profile is platform-agnostic.
- No randomized human-like delays, multi-account automation, CAPTCHA bypassing,
  or detection-evasion behavior exists in this codebase. Do not add any.

## Testing

```powershell
.\venv\Scripts\Activate.ps1
python -m pytest tests/ -v
```

Tests cover AI service validation/error handling, similarity math, the full API
(chat, conversations CRUD, settings, autotype gating, moderation), the content
classifier, the auth/rate-limit gates, and autotype cancellation and ESC stop.
PyAutoGUI is **mocked** — tests never touch a real keyboard.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Landing page (frontend). |
| GET | `/dashboard` | Main dashboard (frontend). |
| GET | `/api/health` | Service health. |
| GET | `/api/config` | Public client config (auth mode, autotype mode, agent URL). |
| POST | `/api/chat/generate` | Generate reply suggestions from context (tone + length + modifier). |
| POST | `/api/chat/improve` | Improve / rewrite a single reply (mode + tone). |
| POST | `/api/chat/check` | Rule-based quality + similarity check (+ moderation). |
| GET/POST | `/api/conversations` | List / create saved conversations. |
| GET | `/api/conversations/search` | Search conversations by title/messages. |
| GET/PUT/DELETE | `/api/conversations/{id}` | Read / update / delete saved conversation. |
| GET | `/api/conversations/{id}/export` | Export a conversation as JSON. |
| DELETE | `/api/conversations` | Clear all conversations. |
| GET/PUT | `/api/settings` | Read / update application settings (AI, writing, autotype, theme). |
| GET/PUT | `/api/knowledge` | Read / update the training knowledge base. |
| POST | `/api/knowledge/reset` | Reset the knowledge base to an empty default. |
| GET/POST | `/api/profiles` | List / create writing profiles. |
| GET | `/api/profiles/active` | Get the currently active writing profile. |
| GET/PUT/DELETE | `/api/profiles/{id}` | Read / update / delete a writing profile. |
| POST | `/api/profiles/{id}/duplicate` | Duplicate a writing profile. |
| POST | `/api/profiles/{id}/activate` | Activate a writing profile. |
| POST | `/api/profiles/{id}/reset` | Reset a profile to generic defaults. |
| POST | `/api/autotype/start` | Coordinated countdown + type (blocks). |
| POST | `/api/autotype/type` | Immediate type into focused field. |
| POST | `/api/autotype/cancel` | Request cancellation. |
| GET | `/api/autotype/status` | Current autotype state. |
| POST | `/api/moderation/check` | Classify a piece of text (category/severity/action). |
| GET | `/api/moderation` | List stored moderation records. |
| GET | `/api/moderation/conversations/{id}` | Moderation records for a conversation. |

There is intentionally **no** `/api/send`, **no** `/api/auto-send`, and **no**
`/api/submit-message`.

## Project structure

```
chatflow-assistant/
├── backend/
│   ├── main.py               # FastAPI app, lifespan, static serving, migrations
│   ├── config.py             # pydantic-settings (reads .env)
│   ├── database.py           # SQLAlchemy engine/session
│   ├── migrations.py         # lightweight idempotent column migrations
│   ├── security.py           # API-key auth + rate limiting
│   ├── models/               # Conversation, Message, Settings, KnowledgeBase, WritingProfile, ModerationRecord
│   ├── schemas/              # Pydantic request/response models
│   ├── routes/               # chat, conversations, settings, knowledge, profiles, autotype, moderation
│   └── services/
│       ├── ai_service.py     # provider-agnostic AI abstraction (+ KB injection)
│       ├── reply_checker.py  # rule-based reply quality checks + scoring
│       ├── similarity.py     # repetition detection
│       ├── moderation.py     # content-safety classifier (context-aware)
│       └── autotype_service.py  # PyAutoGUI typing + ESC polling
├── frontend/
│   ├── index.html            # landing page
│   ├── dashboard.html        # main app
│   ├── css/main.css, dashboard.css
│   └── js/app.js, chat.js, history.js, autotype.js
├── local_agent/              # deploy on the operator's PC ONLY (PyAutoGUI lives here)
│   ├── app.py                # local typing agent, re-verifies with the cloud
│   ├── requirements-agent.txt
│   └── run_agent.bat
├── tests/                    # pytest suite (PyAutoGUI mocked)
├── requirements.txt          # local/all-in-one
├── requirements-cloud.txt    # cloud image (NO PyAutoGUI, includes psycopg)
├── Dockerfile                # cloud image
├── render.yaml               # Render Blueprint
├── railway.json              # Railway config
├── Procfile                  # Render buildpack start command
├── run.py                    # dev launcher
└── .env.example
```

## Troubleshooting

**`AI request failed ...`** — Check your network and `OPENAI_API_KEY` in `.env`.
The app requires a live key; it surfaces a clear message instead of a stack
trace.

**`Missing OpenAI API key`** — Create `.env` from `.env.example` and fill in
`OPENAI_API_KEY`.

**Autotype complains it is disabled** — Autotype is off by default. Enable it in
**Settings → Enable autotype** and save.

**Autotype does nothing** — The target window must have the text field focused
*during* the countdown. The tool types into whatever field is focused; it never
clicks into windows. If ESC is stuck, press ESC once to reset state.

**`ImportError: No module named pyautogui`** — Re-run `pip install -r
requirements.txt`. On Windows PyAutoGUI needs no extra drivers. (The cloud image
uses `requirements-cloud.txt` and does **not** need PyAutoGUI.)

**`401 Invalid or missing API key`** — Set `AUTH_REQUIRED=false` (dev) or set
`API_KEY` and send it as `X-API-Key` (the dashboard prompts you once and stores
it in localStorage).

**`502 The local autotype agent is unreachable`** — In `AUTOTYPE_MODE=agent`
the backend forwards typing to your PC. Start the agent (`python -m
local_agent.app`) and confirm `AGENT_CALLBACK_URL` points at it.

**Port already in use** — `python run.py --port 9000`.

**Database file location** — SQLite stores `chatflow.db` next to the working
directory by default; set `DATABASE_URL` to relocate.

**Permissions** — Ensure you are not running from a restricted folder that
blocks SQLite file writes; OneDrive folders are fine but folder redirection can
occasionally cause file-lock noise.