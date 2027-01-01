# 🚀 Deploying SnipPulse for Free (Vercel + Render + Neon + Redis Cloud)

This guide walks through deploying SnipPulse on a **\$0/month** stack using your `develop` branch on GitHub (`MannHMavani/snippulse-url-shortener`):

- **Database**: [Neon](https://neon.tech) (Free Serverless PostgreSQL — zero 30-day expiry)
- **Cache & Streams**: [Redis Cloud](https://redis.io/try-free/) (30 MB Free — no monthly command cap)
- **Backend API**: [Render](https://render.com) (Free Docker Web Service via `render.yaml` or `backend/Dockerfile`)
- **Frontend**: [Vercel](https://vercel.com) (Free Hobby Next.js 14)

---

## Step 1: Provision Free PostgreSQL on Neon

1. Sign in at [console.neon.tech](https://console.neon.tech) and create a new project (e.g. `snippulse-prod`).
2. Copy the **Connection string** (starts with `postgresql://...` — `sslmode=require` and `channel_binding=require` are handled automatically by `backend/src/core/database.py`).
3. Save this value as `DATABASE_URL`.

---

## Step 2: Provision Free Redis on Redis Cloud

1. Sign in at [app.redislabs.com](https://app.redislabs.com) and create a **Free** subscription (30 MB).
2. Create a database and copy its **Public endpoint** (`host:port`) and **Default user password**.
3. Build your Redis URL:
   ```text
   redis://default:<REDIS_PASSWORD>@<HOST>:<PORT>
   ```
   *(If TLS is enabled on your Redis Cloud database, use `rediss://default:<REDIS_PASSWORD>@<HOST>:<PORT>`.)*

---

## Step 3: Deploy Backend (FastAPI) on Render

1. Sign in to [dashboard.render.com](https://dashboard.render.com) with GitHub.
2. Click **New +** -> **Web Service** (or **Blueprint** to auto-read `render.yaml`).
3. Connect `MannHMavani/snippulse-url-shortener` and branch **`develop`**:
   - **Root Directory**: `backend`
   - **Language / Runtime**: `Docker`
   - **Instance Type**: `Free`
   - **Health Check Path**: `/api/v1/health`
4. Add the **Environment Variables** (`ENVIRONMENT`, `COOKIE_SECURE`, `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET_KEY`, `IP_HASH_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and temporary `FRONTEND_URL` / `SHORT_BASE_URL` / `CORS_ORIGINS`).
5. Click **Deploy Web Service**. Render builds `backend/Dockerfile`, verifies `/api/v1/health`, and gives you a URL like `https://snippulse-api.onrender.com`.

---

## Step 4: Deploy Frontend (Next.js 14) on Vercel

1. Sign in to [vercel.com](https://vercel.com) -> **Add New Project** -> Import `MannHMavani/snippulse-url-shortener` (branch `develop`).
2. Set **Root Directory** to `frontend`.
3. Add **Environment Variable** *(must be set before clicking Deploy so Next.js `rewrites()` compiles it into the production build)*:
   - `BACKEND_INTERNAL_URL` = `https://snippulse-api.onrender.com` *(your Render URL, no trailing slash)*
4. Click **Deploy**.
5. Copy your Vercel URL (e.g. `https://snippulse-xxx.vercel.app`).

---

## Step 5: Connect Origins & Live Google OAuth

1. **Update Render Environment Variables** with your real Vercel URL:
   ```env
   FRONTEND_URL=https://snippulse-xxx.vercel.app
   SHORT_BASE_URL=https://snippulse-xxx.vercel.app
   CORS_ORIGINS=["https://snippulse-xxx.vercel.app"]
   GOOGLE_REDIRECT_URI=https://snippulse-xxx.vercel.app/api/v1/auth/google/callback
   ```
   *(Save & deploy changes on Render so the updated environment variables take effect.)*
2. **Update Google Cloud Console** (**APIs & Services -> Credentials -> your OAuth 2.0 Client ID**):
   - Add `https://snippulse-xxx.vercel.app` to **Authorized JavaScript origins**.
   - Add `https://snippulse-xxx.vercel.app/api/v1/auth/google/callback` to **Authorized redirect URIs**.

---

## Optional: Promote an Admin User

Run once from your laptop against the Neon database URL:

```bash
cd backend
DATABASE_URL="<your-neon-connection-string>" PYTHONPATH=src .venv/bin/python scripts/promote_admin.py you@example.com
```

---

## Optional: 5-Minute Keep-Alive Cron on Cloudflare Workers (Free)

To keep the Render Free Web Service warm 24/7 (`*/5 * * * *`, 288 invocations/day out of 100,000 free/day):

```bash
cd workers/keepalive
npx wrangler login
npx wrangler deploy
```

You can also connect `MannHMavani/snippulse-url-shortener` directly in **Cloudflare Dashboard -> Workers & Pages -> Create -> Import a repository** with root directory `workers/keepalive`.
