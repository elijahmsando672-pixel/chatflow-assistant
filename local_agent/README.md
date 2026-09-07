# MessageMate Local Autotype Agent

This is the **only** component allowed to run PyAutoGUI. It lives on the
operator's Windows PC and types text into whatever field currently has focus.
It never presses Enter, never clicks, never submits forms, and never interacts
with any specific service. ESC cancels immediately. The countdown and ESC
emergency stop run here, on your machine.

It is intentionally separate from the cloud backend: the cloud API does **not**
have a desktop environment and cannot (and must not) type into your computer.

## How it works

1. You review and **approve** a generated reply in the cloud dashboard.
2. You click **Type into chat**. The cloud `/api/autotype/*` route (in agent
   mode) forwards the request here.
3. This agent re-verifies the text with the cloud moderation endpoint. If the
   cloud is unreachable, verification **fails closed** and nothing is typed.
4. The agent runs the countdown (if any), then types with PyAutoGUI. ESC
   stops it instantly.

## Install & run (Windows)

Requires a Python 3.11+ environment with PyAutoGUI support.

```powershell
cd chatflow-assistant
python -m pip install -r .\local_agent\requirements-agent.txt

# configure (one-time)
$env:CHATFLOW_API_URL = "https://your-app.onrender.com"   # or http://127.0.0.1:8000 in dev
$env:CHATFLOW_API_KEY  = "your-cloud-api-key"             # only if the cloud requires auth

# start
python -m local_agent.app
```

The agent listens on **127.0.0.1:8799** (loopback only). Open
`http://127.0.0.1:8799/` to confirm it is running.

Optional environment variables:

| Variable          | Default   | Purpose                                |
| ----------------- | --------- | -------------------------------------- |
| `AGENT_HOST`      | `127.0.0.1` | Keep loopback                          |
| `AGENT_PORT`      | `8799`    | Local port                             |
| `AGENT_API_KEY`   | (empty)   | Optional extra token the dashboard must send |
| `CHATFLOW_API_KEY`| (empty)   | Cloud `X-API-Key`                      |

## Safety properties

- **Fail closed**: no cloud, no typing.
- **Moderation enforced twice**: cloud gate + local re-verification.
- **BLOCK** content is never typed, even with approval.
- **WARN / HUMAN_REVIEW** content requires explicit operator approval.
- ESC is polled from the OS between every character (Windows `GetAsyncKeyState`).