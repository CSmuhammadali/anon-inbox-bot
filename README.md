# Anonymous Inbox Bot

A production-ready Telegram bot that gives every user a personal, shareable link
for receiving **anonymous messages** — with two-way anonymous replies, abuse
reporting, blocking, rate limiting and a Telegram-based admin panel.

```
t.me/<BOT_USERNAME>?start=<public_token>
```

Neither side of a conversation ever learns who the other is. The database knows;
the users do not.

---

## Features

- **Personal inbox link** — cryptographically random, rotatable token; the
  recipient's Telegram id never appears in the URL.
- **Anonymous messaging** — text messages today, media-ready schema for later.
- **Two-way anonymous replies** — full threads, both directions, identity hidden.
- **Conversation model** — real `conversations` / `messages` tables; Telegram
  message ids are never used as application identity.
- **Abuse controls** — report, block, soft-delete, per-user quotas
  (minute / hour / day), flood protection, deep-link probe throttling.
- **Admin panel in Telegram** — statistics, report queue with ban/dismiss,
  banned-user list, broadcast, health check.
- **Operational hygiene** — structured JSON logs with secret redaction,
  idempotent update handling, graceful Telegram error handling, Alembic
  migrations, Docker Compose stack, 92 automated tests.

---

## Architecture

Telegram-specific code and business logic are strictly separated:

```
handlers  →  services  →  repositories  →  database
(thin)       (rules)      (SQL only)
```

- **handlers/** parse the update, call one service, render copy. No SQL, no rules.
- **services/** own every rule: validation, authorization, quotas, moderation.
  They never import aiogram.
- **repositories/** are the only place SQL lives.
- **delivery.py** is the one module allowed to talk back to Telegram; messages are
  always *re-created* by the bot, never forwarded (a forward would leak the author).

```
app/
├── bot/
│   ├── handlers/        start, menu, compose, conversation, admin, errors, fallback
│   ├── keyboards/       inline keyboards + typed callback data
│   ├── middlewares/     logging, idempotency, database, user context, throttling
│   ├── states/          FSM state groups
│   ├── filters/         IsAdmin
│   ├── delivery.py      anonymous delivery + Telegram error mapping
│   ├── notifications.py admin pings
│   └── texts.py         all user-facing copy (HTML-escaped)
├── core/                config, structured logging, token/id security helpers
├── db/
│   ├── models/          User, Conversation, Message, Report, Block
│   ├── repositories/    data access
│   ├── migrations/      Alembic environment + versions
│   ├── base.py          declarative base, mixins
│   └── session.py       engine / sessionmaker / unit of work
├── services/            users, conversations, messages, moderation, stats,
│                        rate_limit, errors, container (DI)
└── main.py              composition root
tests/                   92 tests (pytest, async, Telegram mocked)
```

### Request lifecycle

```
Update
  → LoggingMiddleware        (metadata only, never content)
  → IdempotencyMiddleware    (drops re-delivered update_id)
  → DatabaseMiddleware       (session + service container, unit of work)
  → UserContextMiddleware    (register user, enforce bans)
  → ThrottlingMiddleware     (per-user flood guard)
  → handler → service → repository
```

---

## Tech stack

Python 3.12 · aiogram 3 · SQLAlchemy 2 (async) · PostgreSQL 16 · Alembic ·
Pydantic Settings · Redis (FSM, rate limits, idempotency) · Docker Compose ·
pytest.

Redis is optional: without it the bot falls back to in-process storage, which is
correct only for a single worker (a startup warning says so).

---

## Database schema

| Table | Purpose | Key columns |
|---|---|---|
| `users` | inbox owners | `telegram_user_id` (unique), `public_token` (unique), `is_banned`, `inbox_open`, `notifications_enabled` |
| `conversations` | anonymous threads | `public_id`, `initiator_user_id`, `recipient_user_id`, `status`, CHECK both parties differ |
| `messages` | one message | `public_id`, `conversation_id`, `sender_user_id`, `recipient_user_id`, `sender_role`, `message_type`, `content`, `file_id`, `telegram_message_id`, `delivery_status`, `moderation_status`, `deleted_at` |
| `reports` | abuse reports | `public_id`, `message_id`, `conversation_id`, `reporter_user_id`, `reported_user_id`, `reason`, `status`, UNIQUE(`message_id`,`reporter_user_id`) |
| `blocks` | recipient ↔ sender blocks | UNIQUE(`blocker_user_id`,`blocked_user_id`), CHECK both differ |

Indexes cover every lookup path: token resolution, inbox listing
(`recipient_user_id, created_at`), thread reads (`conversation_id, created_at`),
open-conversation lookup (`initiator, recipient, status`) and the report queue.

---

## Installation

### Requirements

- Python 3.12+
- PostgreSQL 14+ (16 recommended)
- Redis 6+ (optional but recommended)

### Local setup

```bash
git clone <repo> && cd anon-inbox-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env         # then fill in BOT_TOKEN and ADMIN_IDS
alembic upgrade head
python -m app.main
```

### Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `BOT_TOKEN` | — | Telegram bot token (required) |
| `BOT_USERNAME` | auto | Used to build links; resolved from the API if empty |
| `DATABASE_URL` | `postgresql+asyncpg://anon:anon@postgres:5432/anonbot` | Async SQLAlchemy DSN |
| `REDIS_URL` | empty | e.g. `redis://redis:6379/0`; empty → in-process fallback |
| `ADMIN_IDS` | empty | Comma-separated Telegram ids with admin access |
| `RATE_LIMIT_PER_MINUTE` | `3` | Anonymous messages per sender per minute |
| `RATE_LIMIT_PER_HOUR` | `20` | Per sender per hour |
| `RATE_LIMIT_PER_DAY` | `60` | Per sender per day |
| `FLOOD_INTERVAL_SECONDS` | `0.5` | Minimum gap between any two interactions |
| `MAX_MESSAGE_LENGTH` | `1000` | Characters per anonymous message |
| `PUBLIC_TOKEN_BYTES` | `12` | Entropy of inbox tokens (12 → 96 bits) |
| `LOG_LEVEL` | `INFO` | Root log level |
| `ENVIRONMENT` | `development` | `production` switches logs to JSON |

Secrets are never committed: `.env` is git-ignored and `.env.example` holds
placeholders only.

### Migrations

```bash
alembic upgrade head          # apply
alembic downgrade -1          # roll back one
alembic revision --autogenerate -m "add media columns"
alembic current               # what's applied
```

The schema is owned by Alembic; the app never calls `create_all`.

### Running with Docker

```bash
cp .env.example .env          # set BOT_TOKEN, ADMIN_IDS
docker compose up --build
```

Brings up `postgres`, `redis` and `bot`. Migrations run automatically in the
container entrypoint before the bot starts. The image runs as a non-root user.

### Tests

```bash
pytest -q                     # 92 tests
pytest --cov=app              # with coverage (pip install pytest-cov)
ruff check app tests          # lint
```

Tests run against in-memory SQLite with foreign keys enabled and mock the
Telegram API — no network, no database server required.

---

## Example user flow

1. **Alice** sends `/start`, gets `t.me/MyBot?start=Xk3f…` and shares it.
2. **Bob** opens the link. The bot resolves the token server-side and asks him to
   write a message.
3. Bob writes "Hey! I really like your content." → the message is stored,
   delivered to Alice as a freshly composed bot message, and Bob sees
   "✅ Your anonymous message has been sent."
4. Alice sees "📨 Anonymous message" with **Reply / Report / Block / Delete** —
   no name, no username, no id.
5. Alice taps **Reply**, writes "Thank you! ❤️" → Bob receives
   "💬 Reply from your anonymous chat" with his own **Reply** button.
6. The thread continues in both directions, anonymous on both ends. If Alice taps
   **Block**, the thread closes and Bob can never open a new one with her — and
   is never told that he was blocked.

---

## Security considerations

**Identity**
- Deep links carry a random 96-bit token, never a Telegram id.
- Callback data carries opaque `public_id` values only — no database ids, no
  Telegram ids.
- Delivered messages are re-created by the bot, never forwarded.
- Log records contain update type, handler and timing — never message content.

**Authorization**
- Every callback reference is re-resolved and re-authorized server-side:
  `MessageService.get_authorized_message()` is the single choke point and
  requires the acting user to be the *recipient* of that message. A third party
  and a non-existent message produce the identical error (no IDOR, no oracle).
- The admin router applies `IsAdmin` to every message and callback, so a guessed
  admin payload is rejected at the router level. Admin ids come from
  configuration only.

**Enumeration**
- Unknown token, banned owner and closed inbox all return the same copy, so
  nobody can probe which inboxes exist.
- Deep-link resolution is itself rate limited on top of the token's entropy.

**Abuse**
- Quotas per minute/hour/day are configuration, applied before any row is
  created; a global flood guard protects the process.
- Report + block + soft delete, with a unique constraint preventing report
  spamming of the same message.
- Bans are enforced in middleware, before any handler runs.

**Integrity**
- Duplicate updates are dropped by `update_id` (Redis `SET NX`, or in-process).
- One session per update: commit on success, rollback on any exception.
- Unique constraints on tokens and public ids; CHECK constraints stop
  self-conversations and self-blocks; token creation retries on collision.
- Telegram failures are mapped explicitly: blocked bot / deleted account →
  `unreachable`, flood wait → retry once, everything else → `failed`, all
  recorded on the message row.

---

## Production notes

- Run **one** bot instance per token when polling. For multiple workers, switch
  to webhooks behind a reverse proxy and keep Redis for FSM, quotas and
  idempotency (the in-process fallback is single-worker only).
- Set `ENVIRONMENT=production` for JSON logs, and ship them to your log stack.
- Back up PostgreSQL; the `messages.content` column holds user data, so define a
  retention policy (a periodic purge of old delivered messages is a natural next
  step).
- Rotate `BOT_TOKEN` through the environment only; it is redacted from logs but
  never store it in the repository.

## Known limitations

- Text messages only in this MVP. The schema (`message_type`, `file_id`) and the
  service layer are ready for photos/voice/video; only handlers and delivery
  need extending.
- Broadcast iterates users inside one session and sends sequentially with a
  configurable pause; for very large audiences move it to a task queue.
- Moderation is manual; automated classification is a natural extension point in
  `ModerationService`.
- No web dashboard — the admin panel lives in Telegram by design.
