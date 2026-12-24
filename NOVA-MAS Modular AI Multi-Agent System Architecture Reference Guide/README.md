# NOVA-MAS

NOVA-MAS is an asynchronous, modular multi-agent framework. This repository starts
with the backend MVP: a FastAPI `/chat` endpoint, a lightweight planner and router,
and specialized research and coding agents backed by the OpenAI API.

## Run locally

Requires Python 3.12+.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `OPENAI_API_KEY`, `JWT_SECRET_KEY`, and `OTP_HASH_SECRET` in `.env`, then run:

```powershell
alembic upgrade head
uvicorn backend.main:app --reload
```

Use `.env.example` as the complete configuration reference. In development,
email and SMS OTP codes are written to the application log; configure SMTP or
Twilio credentials for delivery outside development. Google sign-in requires a
Google Identity Services web client ID.

The current frontend is in `frontend/` and is served directly by FastAPI. The
Next.js authentication frontend is intentionally a separate follow-up step.
`GET /health` works without a model key; chat requests return HTTP 503 until
`OPENAI_API_KEY` is set. Optionally set `OPENAI_MODEL` (defaults to
`gpt-4.1-mini`).

## Authentication API

- `POST /auth/otp/email/request`, `POST /auth/otp/phone/request`
- `POST /auth/otp/email/verify`, `POST /auth/otp/phone/verify`
- `POST /auth/google` accepts a Google ID token credential
- `POST /auth/refresh` rotates the HttpOnly access/refresh cookie pair
- `POST /auth/logout` revokes the refresh session and clears cookies
- `GET /auth/me` returns the signed-in user and onboarding status
- `GET /profile`, `PUT /profile` read and update the signed-in user's profile

Access tokens expire after 20 minutes by default; refresh tokens rotate and
expire after 14 days. OTP digests and refresh-token hashes are stored in Redis.
Requests are limited to three per 10 minutes per destination and client IP;
verification locks an OTP after five incorrect attempts. Profile memory can be
loaded with `await backend.memory.user_profile.get_user_profile(user_id)`.

The Next.js client should use `credentials: "include"` for API requests and
configure `FRONTEND_ORIGINS` to its exact origin. In production, serve both apps
over HTTPS and set `ENV=production` so auth cookies use the `Secure` flag.

The planner currently routes software-development queries to the code agent and
other queries to the research agent. The website provides suggested prompts,
chat, a recent prompt shortcut, and a light/dark theme toggle. This intentionally
small MVP does not yet include persistent memory, web search, response profiles,
or streaming; these can be added as independent layers.

## Tests

```powershell
pytest
```
