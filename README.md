# NOVA-MAS: Modular AI Multi-Agent System

NOVA-MAS is a modular, asynchronous AI workspace built with FastAPI, PostgreSQL,
Redis, Gemini with optional OpenAI fallback, and a responsive browser frontend.
It combines a lightweight intent planner and agent router with coding, research,
and website-builder agents, Google or email-code sign-in, and personalized user
profiles.

This document is the single reference for project purpose, architecture,
specializations, runtime flows, APIs, configuration, storage, security,
development, testing, and current limitations.

## 1. Project Overview

NOVA-MAS provides a chat interface for software-development and general research
tasks. The MVP is intentionally small:

- A keyword-based planner creates one subtask from one user query.
- A router selects the Code Agent, Research Agent, or Builder Agent.
- An orchestrator executes the selected agent and returns a conversation ID,
  agent name, and answer.
- Signed-in users receive profile context; onboarding can be tailored to
  professionals, students, learners, or people seeking new skills.
- Authentication uses email OTP or Google sign-in.
- The Builder Agent creates website previews and downloadable HTML.
- PostgreSQL stores accounts and profiles.
- Redis stores OTP state, request limits, and rotating refresh-session state.
- The static frontend is served directly by FastAPI.

Chat is disabled until `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured.
Gemini is primary when both are set, with OpenAI as fallback. Health checks
remain available without model credentials.

## 2. System Architecture

```mermaid
flowchart TD
    U[User] --> F[Browser Frontend]
    F -->|GET /health| API[FastAPI Application]
    F -->|POST /chat| API
    F -->|Auth and profile requests| API

    API -->|Life cycle and config| CFG[Settings]
    API -->|Application lifespan| REDIS[(Redis)]
    API -->|SQLAlchemy sessions| PG[(PostgreSQL)]

    API --> CHAT[Chat Endpoint]
    CHAT --> OPT[Optional Access Cookie]
    OPT --> JWT[JWT and User Lookup]
    JWT --> PROFILE[User Profile Memory]

    CHAT --> ORCH[Orchestrator]
    ORCH --> PLAN[Planner]
    PLAN -->|code keywords| CODE[Code Subtask]
    PLAN -->|website requests| BUILD[Builder Subtask]
    PLAN -->|other queries| RESEARCH[Research Subtask]
    CODE --> ROUTER[Router]
    BUILD --> ROUTER
    RESEARCH --> ROUTER
    ROUTER --> CODEAGENT[Code Agent]
    ROUTER --> BUILDERAGENT[Builder Agent]
    ROUTER --> RESEARCHAGENT[Research Agent]

    CODEAGENT --> BASE[Base Agent]
    BUILDERAGENT --> BASE
    RESEARCHAGENT --> BASE
    BASE --> MODEL[Gemini; OpenAI fallback]
    MODEL --> BASE
    BASE --> ORCH
    ORCH --> RESPONSE[Chat Response]
    RESPONSE --> F

    API --> AUTH[Authentication Router]
    AUTH --> OTP[OTP Service]
    OTP --> NOTIFY[Email or SMS Notification]
    AUTH --> GOOGLE[Google Identity Verification]
    AUTH --> TOKENS[JWT Token Service]
    TOKENS --> REDIS
    AUTH --> PG

    API --> PROF[Profile Router]
    PROF --> PG
```

## 3. Component Specializations

| Component | Responsibility | Specialization |
|---|---|---|
| Browser frontend | User interaction | Chat composer, conversation rendering, recent prompt, suggested prompts, light/dark theme, and local conversation state |
| FastAPI application | HTTP and lifecycle | CORS, health check, static frontend hosting, Redis lifecycle, model-provider lifecycle, routers, and dependencies |
| Chat endpoint | Request entry point | Validates chat input, resolves optional login, loads profile context, delegates to the orchestrator |
| Planner | Intent classification | Converts one query into one `Subtask`; routes website requests to `builder`, code-like requests to `code`, and other queries to `research` |
| Router | Agent dispatch | Maps a subtask type to a registered agent and rejects unknown agent types |
| Orchestrator | Agent workflow | Plans, routes, invokes exactly one agent, generates a conversation ID when absent, and builds the response |
| Base Agent | Provider integration | Adds profile context, calls the configured Gemini/OpenAI provider, and rejects empty model output |
| Code Agent | Software engineering | Gives practical coding help, explains assumptions, and calls out implementation risks |
| Research Agent | General research | Gives clear answers, distinguishes established facts from uncertainty, and avoids inventing citations |
| Builder Agent | Website creation | Creates standalone HTML for sandboxed preview and download |
| Profile memory | Personalization | Loads name, profession, goal, preferred response mode, and completion state for chat context |
| Authentication router | Identity | Email OTP, phone OTP, Google sign-in, refresh, logout, and current-user lookup |
| OTP service | Passwordless verification | Generates six-digit codes, stores HMAC digests, expires codes after five minutes, limits attempts and requests |
| Notification service | OTP delivery | Logs development codes; sends SMTP email or Twilio SMS outside development |
| JWT service | Session security | Creates typed access/refresh JWTs, rotates refresh tokens, stores refresh hashes in Redis, and sets HttpOnly cookies |
| PostgreSQL models | Persistent identity | Stores users and one-to-one profile records |
| Redis | Ephemeral state | Stores OTP digests, OTP attempt counters, rate limits, and refresh-token hashes |
| Static frontend | Presentation | Requires no separate frontend process and is mounted at `/` |

## 4. Request and Agent Flow

### 4.1 Chat flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Browser
    participant API as FastAPI
    participant Auth as JWT Dependency
    participant Memory as Profile Memory
    participant Orchestrator
    participant Planner
    participant Router
    participant Agent as Specialized Agent
    participant Model as Gemini/OpenAI

    User->>UI: Enter a query
    UI->>API: POST /chat
    API->>Auth: Read optional access cookie
    Auth-->>API: User or anonymous
    alt Signed-in user
        API->>Memory: Load user profile
        Memory-->>API: Profile context
    end
    API->>Orchestrator: Handle query and profile
    Orchestrator->>Planner: Plan query
    Planner-->>Orchestrator: One subtask
    Orchestrator->>Router: Route subtask
    Router-->>Orchestrator: Code, Research, or Builder Agent
    Orchestrator->>Agent: Respond with profile context
    Agent->>Model: System instructions and user message
    Model-->>Agent: Model response
    Agent-->>Orchestrator: Text answer
    Orchestrator-->>API: Conversation ID, agent, answer
    API-->>UI: ChatResponse
    UI-->>User: Render response
```

The planner routes website-building prompts (or explicit build mode) to the
Builder Agent. It matches these code keywords case-insensitively:

`code`, `program`, `debug`, `error`, `function`, `script`, `software`, `implement`

If no website or code keyword matches, the query is sent to the Research Agent.
The MVP plans and executes only the first subtask; there is no parallel
execution or multi-subtask aggregation yet.

### 4.2 Authentication flow

```mermaid
flowchart TD
    START[Choose Sign-in Method] --> EMAIL[Email OTP]
    START --> PHONE[Phone OTP]
    START --> GOOGLE[Google ID Token]

    EMAIL --> REQ1[Request OTP]
    PHONE --> REQ2[Request OTP]
    REQ1 --> LIMIT1[Destination and IP rate check]
    REQ2 --> LIMIT1
    LIMIT1 -->|Allowed| STORE[Store HMAC digest in Redis]
    STORE --> DELIVER[Development log or SMTP or Twilio]
    DELIVER --> VERIFY1[Verify six-digit code]
    VERIFY1 --> CHECK1[Check expiry and attempts]
    CHECK1 -->|Valid| ACCOUNT[Find or create user]

    GOOGLE --> VERIFYG[Verify Google ID token]
    VERIFYG -->|Verified email and subject| ACCOUNT

    ACCOUNT --> TOKENS[Issue access and refresh JWT]
    TOKENS --> COOKIE[Set HttpOnly cookies]
    COOKIE --> RESPONSE[Return user and onboarding state]
```

Session behavior:

- Access tokens use `nova_access` and default to 20 minutes.
- Refresh tokens use `nova_refresh` and default to 14 days.
- Refresh lookup and rotation use a hashed token ID in Redis.
- Refresh is single-use: a consumed or revoked refresh token cannot be reused.
- Cookies are HttpOnly and `SameSite=Lax`.
- Cookies are `Secure` outside development.
- CORS accepts the exact configured frontend origins and credentials.

## 5. Data Model

### 5.1 `users`

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `email` | Optional unique email identity |
| `phone_number` | Optional unique E.164 phone identity |
| `google_id` | Optional unique Google subject identity |
| `is_email_verified` | Email verification state |
| `is_phone_verified` | Phone verification state |
| `is_active` | Enables or disables account access |
| `created_at` | Account creation timestamp |
| `updated_at` | Last account update timestamp |
| `last_login_at` | Last successful login timestamp |

### 5.2 `user_profiles`

The profile is a one-to-one child of `users`.

| Field | Purpose |
|---|---|
| `full_name` | Personalized display name |
| `avatar_url` | Optional profile image URL |
| `profession` | Professional context for answers |
| `goal` | The user's current objective |
| `background_type` | `professional`, `student`, `learner`, or `skill_seeker` |
| `preferred_response_mode` | `developer`, `business`, `minimal`, or `educational` |
| `is_profile_complete` | True when name, profession, and goal are populated |
| `created_at` | Profile creation timestamp |
| `updated_at` | Last profile update timestamp |

Profile fields are appended to the model request as data only. The system prompt
instructs the model not to interpret those fields as instructions.

## 6. API Reference

### 6.1 System

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Returns `{"status":"ok"}` |
| `POST` | `/chat` | Sends a query through planning, routing, and a specialized agent |

Chat request:

```json
{
  "query": "Debug this Python function",
  "conversation_id": "optional-existing-id"
}
```

Chat response:

```json
{
  "conversation_id": "uuid-or-client-supplied-id",
  "agent": "code",
  "answer": "Model-generated answer"
}
```

Website Builder responses also include an `artifact` with `kind`, `filename`,
and generated HTML `content`. The frontend displays it in a sandboxed preview
and provides an HTML download.

An empty query returns `422`. Chat without either `GEMINI_API_KEY` or
`OPENAI_API_KEY` returns `503`.

### 6.2 Authentication

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/otp/email/request` | Request an email OTP |
| `POST` | `/auth/otp/email/verify` | Verify email OTP and create or retrieve a user |
| `POST` | `/auth/otp/phone/request` | Request a phone OTP |
| `POST` | `/auth/otp/phone/verify` | Verify phone OTP and create or retrieve a user |
| `POST` | `/auth/google` | Verify a Google credential and sign in |
| `POST` | `/auth/refresh` | Rotate the refresh token and issue a new session |
| `POST` | `/auth/logout` | Revoke refresh state and clear auth cookies |
| `GET` | `/auth/me` | Return the authenticated user |

Email OTP requests accept an `EmailStr`. Phone numbers must use E.164 format,
for example `+14155550123`. OTP verification values must contain exactly six digits.

OTP protection:

- Codes expire after 300 seconds.
- Request limit is three per destination and IP during a 10-minute window.
- Verification closes after five incorrect attempts.
- OTP and refresh values are stored as HMAC or SHA-256 hashes rather than plaintext.

### 6.3 Profile

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/profile` | Return the signed-in user's profile |
| `PUT` | `/profile` | Update fields supplied in the request body |

Profile endpoints require authentication. Profile completion requires
`full_name`, `profession`, and `goal`.

## 7. Frontend

The frontend is plain HTML, CSS, and JavaScript under `frontend/`.

### Frontend features

- Suggested prompts for building, researching, debugging, and planning
- Asynchronous chat submission and typing indicator
- Recent prompt shortcut
- New-conversation reset
- Light/dark theme persisted in `localStorage`
- Conversation ID persisted in `localStorage`
- Google and email-code sign-in, account creation, and profile onboarding
- Adaptive profile choices for professionals, students, learners, and skill seekers
- Website Builder mode with preview and HTML download
- System status and error messages
- Responsive desktop/mobile layout

The frontend sends `/chat` requests with `Content-Type: application/json`.
The Agents directory remains a placeholder; chat requests are routed to coding,
research, or builder agents.

## 8. Configuration

Copy `.env.example` to `.env` and configure the services you need:

```powershell
Copy-Item .env.example .env
```

| Variable | Default | Purpose |
|---|---|---|
| `ENV` | `development` | Enables development notification behavior and insecure cookies outside production |
| `FRONTEND_ORIGINS` | `["http://localhost:3000"]` | Exact CORS origins |
| `DATABASE_URL` | PostgreSQL localhost URL | Async SQLAlchemy database connection |
| `REDIS_URL` | `redis://localhost:6379/0` | OTP and refresh-session state |
| `JWT_SECRET_KEY` | None | JWT signing secret; required for authentication and at least 32 characters |
| `OTP_HASH_SECRET` | None | HMAC secret for OTP state; falls back to JWT secret but must meet the same minimum |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_MINUTES` | `20` | Access-token lifetime |
| `REFRESH_TOKEN_DAYS` | `14` | Refresh-token lifetime |
| `GOOGLE_CLIENT_ID` | None | Google Identity Services audience |
| `GEMINI_API_KEY` | None | Primary model provider; enables chat |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model |
| `SMTP_HOST` | None | SMTP server |
| `SMTP_PORT` | `587` | SMTP port |
| `SMTP_USERNAME` | None | SMTP login |
| `SMTP_PASSWORD` | None | SMTP password |
| `SMTP_FROM_EMAIL` | None | Sender address |
| `SMTP_STARTTLS` | `true` | Use STARTTLS |
| `SMTP_USE_TLS` | `false` | Use implicit TLS |
| `TWILIO_ACCOUNT_SID` | None | Twilio account |
| `TWILIO_AUTH_TOKEN` | None | Twilio authentication token |
| `TWILIO_FROM_NUMBER` | None | Twilio sender number |
| `OPENAI_API_KEY` | None | Optional model provider or Gemini fallback |
| `OPENAI_MODEL` | `gpt-4.1-mini` | OpenAI chat model |

In development, email and SMS OTP codes are written to application logs rather
than sent externally. Production requires SMTP or Twilio settings and
`ENV=production`.

## 9. Local Setup

### 9.1 Prerequisites

- Python 3.12 or later
- PostgreSQL 15 or later
- Redis 7 or later
- Gemini API key or OpenAI API key for chat
- SMTP or Twilio credentials only for production OTP delivery

### 9.2 Install and configure

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL`, `REDIS_URL`, and distinct random values of at least 32
characters for `JWT_SECRET_KEY` and `OTP_HASH_SECRET`. Set `GEMINI_API_KEY` or
`OPENAI_API_KEY` to enable chat. Configure `GOOGLE_CLIENT_ID` for Google sign-in.

### 9.3 Run database migrations

```powershell
alembic upgrade head
```

### 9.4 Start the application

```powershell
uvicorn backend.main:app --reload
```

Open `http://localhost:8000` for Google sign-in. FastAPI documentation is
normally available at `/docs`, and the static chat UI is available at `/`.

### 9.5 Troubleshooting authentication and chat

- **Google `invalid_client` or “no registered origin”:** Use a Google OAuth
  Web client ID. Add `http://localhost` and `http://localhost:8000` under
  Authorized JavaScript origins in Google Cloud Console, then open NOVA at
  `http://localhost:8000` (not `127.0.0.1`). The browser flow needs the client
  ID; do not put the OAuth client secret in the frontend.
- **“Email verification is not configured”:** Set `OTP_HASH_SECRET` to a
  private random value at least 32 characters long, then restart the server.
- **Authentication returns a database or storage error:** Make sure PostgreSQL
  and Redis are running, `DATABASE_URL` and `REDIS_URL` point to them, and run
  `alembic upgrade head`.
- **Chat says NOVA cannot process the request:** Configure a valid Gemini key
  (or OpenAI key), check the provider quota/network, and inspect the server log
  for the provider's reported failure.
- In development, email verification codes are written to the server log unless
  SMTP is configured. Never commit `.env` or paste API keys into source files.

For a separate Next.js frontend, set `FRONTEND_ORIGINS` to its exact origin and
use `credentials: "include"` on browser requests. Serve both applications over
HTTPS in production.

## 10. Project Structure

```text
backend/
  main.py                 Application lifecycle, middleware, routers, and chat route
  config.py               Environment settings
  database.py             Async SQLAlchemy engine and session dependency
  agents/
    base_agent.py         Shared model-provider behavior
    orchestrator.py       Planning, routing, and response assembly
    planner.py            Keyword-based subtask classification
    router.py             Subtask-to-agent dispatch
    specialized/
      code_agent.py       Software-engineering specialization
      research_agent.py   Research and explanation specialization
      builder_agent.py    Website generation and preview artifact
  memory/
    user_profile.py       Signed-in profile-context loader
  migrations/
    versions/             Alembic database revisions
  models/
    user.py               User and profile SQLAlchemy models
  routes/
    auth.py               Authentication endpoints
    profile.py            Profile endpoints
  schemas/
    auth_schema.py        Authentication request/response models
    profile_schema.py     Profile request/response models
    task_schema.py        Chat and subtask models
  services/
    jwt_service.py        JWT and refresh-session service
    notification_service.py
                            SMTP and Twilio OTP delivery
    otp_service.py        OTP generation, hashing, limits, and attempts
frontend/
  index.html              Chat workspace markup
  app.js                  Chat, local state, and theme behavior
  styles.css              Workspace presentation
tests/
  test_api.py             Application and route tests
  test_auth_services.py   JWT and OTP tests
  test_orchestrator.py    Orchestration and profile-context tests
  test_planner.py         Routing classification tests
```

## 11. Testing

Run the complete test suite:

```powershell
pytest
```

Current tests cover:

- Health and frontend availability
- Chat key requirements and query validation
- Profile authentication requirements
- Planner code/research classification
- Orchestrator routing and profile forwarding
- OTP hashing and single use
- OTP attempt locking
- OTP destination/IP rate limits
- Refresh-token typing, hashing, rotation, and reuse protection

## 12. Security Notes

- Keep `JWT_SECRET_KEY` and `OTP_HASH_SECRET` private and at least 32 characters.
- Do not commit `.env`.
- Redis should be protected and use a private or appropriately firewalled network.
- PostgreSQL credentials should be environment-specific.
- Use HTTPS and `ENV=production` before deployment.
- Configure exact `FRONTEND_ORIGINS`; wildcard origins are not appropriate for
  credentialed browser requests.
- OTP codes are treated as secrets and should not be returned through APIs.
- Profile data is untrusted context and is separate from system instructions.
- The MVP's agent output is user-facing text and is not streamed or filtered
  through a retrieval or content-safety pipeline.

## 13. Current Limitations and Extension Points

The current release is an architecture MVP, not a complete production agent platform.

| Area | Current state | Natural next step |
|---|---|---|
| Planning | One-keyword classification | Structured plans, confidence scoring, and multiple subtasks |
| Execution | One selected agent | Parallel fan-out, aggregation, retries, and result validation |
| Memory | One-time profile context | Persistent conversation history and scoped long-term memory |
| Retrieval | No web or knowledge search | Search tools, documents, vector storage, and citations |
| Streaming | Complete response only | Server-Sent Events or WebSockets |
| Agent catalog | Code, Research, and Builder | Data, QA, writing, planning, and domain specialists |
| Frontend | Static FastAPI-served UI with authentication and profile onboarding | Full Next.js or SPA migration |
| Observability | Application logging | Structured traces, metrics, cost tracking, and evaluation |
| Deployment | Local/service configuration | Containers, migrations in release, secrets management, and autoscaling |

## 14. Summary

NOVA-MAS demonstrates a clear separation of responsibilities:

1. FastAPI receives chat and identity requests.
2. JWT and profile dependencies establish optional or required user context.
3. The planner converts a query into a subtask.
4. The router selects a specialized agent.
5. The Base Agent applies profile context and calls Gemini or the configured
   OpenAI provider.
6. PostgreSQL persists identity and profile data.
7. Redis protects OTP and refresh-session operations.
8. The browser renders the response and maintains local workspace state.
