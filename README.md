# Full-Stack URL Shortener

A production-grade, security-hardened **URL Shortener** monorepo featuring:

- **Backend (`backend/`)**: Asynchronous **FastAPI + SQLAlchemy 2.0 + PostgreSQL 15 + Redis** API adhering strictly to `.agents/rules/ax-stitch-architecture.md`.
- **Frontend (`frontend/`)**: **Next.js 14 App Router + TypeScript + MUI v5 + Tailwind CSS + TanStack Query** BFF & UI adhering strictly to `.agents/rules/ax-stitch-fe-architecture.md`.

---

## Key Features

- **Public & Anonymous Link Creation**: Anyone can shorten URLs and download PNG/SVG QR codes on the landing page (`user_id = NULL`).
- **Authenticated Dashboard & Custom Aliases**: Optional email/password accounts (Argon2id + `HttpOnly` JWT cookies + double-submit CSRF) unlock link management, custom aliases, expiration timestamps, and max-click caps.
- **Sub-10ms `302` Redirects**: Redis-backed redirect lookup with instant cache invalidation on link edits, pauses, soft deletes, and click-limit exhaustion.
- **Privacy-Safe Async Analytics**: Non-blocking click logging recording timestamps, stripped referrer domains, parsed browser/OS/device type, and HMAC-SHA256 IP hashes for unique visitor counting.
- **Security Hardening**:
  - Strict `http`/`https` validation + DNS/IP-literal SSRF blocking + self-domain loop prevention
  - Redis sliding-window rate limiting (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD`)
  - Optional Cloudflare Turnstile verification hook
  - Strict CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`
  - Zero tokens in `localStorage` or `sessionStorage` (Next.js same-origin BFF + `HttpOnly` cookies + `X-CSRF-Token`)

---

## Local Setup (Homebrew PostgreSQL 15 & Redis)

### 1. Start Infrastructure

```bash
# Ensure PostgreSQL 15 and Redis are running locally on 127.0.0.1
brew services start postgresql@15
brew services start redis
```

### 2. Create Database & Least-Privilege App Role

```bash
createdb url_shortener
psql -d url_shortener -c "CREATE ROLE url_shortener_app WITH LOGIN PASSWORD '<strong-password>';"
psql -d url_shortener -c "GRANT CONNECT ON DATABASE url_shortener TO url_shortener_app;"
psql -d url_shortener -c "GRANT USAGE ON SCHEMA public TO url_shortener_app;"
```

*(Alternatively, use `docker compose up -d` if Docker is installed.)*

### 3. Backend Setup & Migrations

```bash
cd backend
cp .env.example .env
# Edit .env with DATABASE_URL, ALEMBIC_DATABASE_URL, JWT_SECRET_KEY (64 hex chars), IP_HASH_SECRET (64 hex chars)

uv sync
.venv/bin/alembic upgrade head
.venv/bin/uvicorn main:app --reload
```

*(You can also use `.venv/bin/uvicorn main:app --app-dir src --host 127.0.0.1 --port 8000 --reload`)*

### 4. Frontend Setup

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Visit `http://127.0.0.1:3000`.

---

## Verification Commands

```bash
# Backend unit & integration tests (in-memory SQLite + FakeRedis)
cd backend && .venv/bin/pytest -v

# Backend linter
cd backend && .venv/bin/ruff check src

# Frontend type-check, lint, and production build
cd frontend && npm run type-check && npm run lint && npm run build
```
