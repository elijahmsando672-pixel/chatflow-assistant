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
- [Training the AI (Knowledge Base)](#training-the-ai-knowledge-base)
- [How human review works](#how-human-review-works)
- [How autotyping works](#how-autotyping-works)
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
(chat, conversations CRUD, settings, autotype gating), and autotype cancellation
and ESC stop. PyAutoGUI is **mocked** — tests never touch a real keyboard.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Landing page (frontend). |
| GET | `/dashboard` | Main dashboard (frontend). |
| GET | `/api/health` | Service health. |
| POST | `/api/chat/generate` | Generate reply suggestions from context (tone + length + modifier). |
| POST | `/api/chat/improve` | Improve / rewrite a single reply (mode + tone). |
| POST | `/api/chat/check` | Rule-based quality + similarity check. |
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
│   ├── models/               # Conversation, Message, Settings, KnowledgeBase, WritingProfile
│   ├── schemas/              # Pydantic request/response models
│   ├── routes/               # chat, conversations, settings, knowledge, profiles, autotype
│   └── services/
│       ├── ai_service.py     # provider-agnostic AI abstraction (+ KB injection)
│       ├── reply_checker.py  # rule-based reply quality checks + scoring
│       ├── similarity.py     # repetition detection
│       └── autotype_service.py  # PyAutoGUI typing + ESC polling
├── frontend/
│   ├── index.html            # landing page
│   ├── dashboard.html        # main app
│   ├── css/main.css, dashboard.css
│   └── js/app.js, chat.js, history.js, autotype.js
├── tests/                    # pytest suite (PyAutoGUI mocked)
├── requirements.txt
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
requirements.txt`. On Windows PyAutoGUI needs no extra drivers.

**Port already in use** — `python run.py --port 9000`.

**Database file location** — SQLite stores `chatflow.db` next to the working
directory by default; set `DATABASE_URL` to relocate.

**Permissions** — Ensure you are not running from a restricted folder that
blocks SQLite file writes; OneDrive folders are fine but folder redirection can
occasionally cause file-lock noise.