# 🚀 Deploying SnipPulse for Free (Vercel + Koyeb + Neon + Redis Cloud)

This guide walks through deploying SnipPulse on a **\$0/month** production-ready stack using your `develop` branch on GitHub (`mannmavani1/snippulse-url-shortener`):

- **Database**: [Neon](https://neon.tech) (Free Serverless PostgreSQL — zero 30-day expiry)
- **Cache & Streams**: [Redis Cloud](https://redis.io/try-free/) (30 MB Free — no monthly command cap)
- **Backend API**: [Koyeb](https://www.koyeb.com) (Free Starter Web Service via `backend/Dockerfile`)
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

## Step 3: Deploy Backend (FastAPI) on Koyeb

1. Sign in to [app.koyeb.com](https://app.koyeb.com) and click **Create Web Service** -> **GitHub**.
2. Select `mannmavani1/snippulse-url-shortener` and branch **`develop`**.
3. Configure Build & Deployment:
   - **Builder**: `Dockerfile`
   - **Work directory / Build context**: `backend`
   - **Dockerfile location**: `backend/Dockerfile`
   - **Instance**: Free (`0.1 vCPU`, `512 MB RAM`)
   - **Port**: `8000`
   - **Health check path**: `/api/v1/health`
4. Add **Environment Variables** on Koyeb:
   ```env
   ENVIRONMENT=production
   ALLOW_OPENAPI=false
   COOKIE_SECURE=true
   COOKIE_PREFIX=__Host-
   COOKIE_SAMESITE=lax

   DATABASE_URL=<your-neon-connection-string>
   REDIS_URL=<your-redis-cloud-url>

   # Generate two 64-hex-char secrets locally with:
   # python3 -c "import secrets; print(secrets.token_hex(32))"
   JWT_SECRET_KEY=<64-char-hex-secret-1>
   IP_HASH_SECRET=<64-char-hex-secret-2>

   # Temporary placeholders until Step 4 gives you your Vercel URL:
   FRONTEND_URL=https://placeholder.vercel.app
   SHORT_BASE_URL=https://placeholder.vercel.app
   CORS_ORIGINS=["https://placeholder.vercel.app"]

   # Optional Google OAuth 2.0 (fill in Step 5):
   GOOGLE_CLIENT_ID=<your-google-client-id>
   GOOGLE_CLIENT_SECRET=<your-google-client-secret>
   ```
5. Click **Deploy**. Koyeb automatically runs `alembic -c alembic.prod.ini upgrade head` on startup and boots Uvicorn.
6. Copy your Koyeb public URL (e.g. `https://snippulse-api-xxxx.koyeb.app`).

---

## Step 4: Deploy Frontend (Next.js 14) on Vercel

1. Sign in to [vercel.com](https://vercel.com) -> **Add New Project** -> Import `mannmavani1/snippulse-url-shortener` (branch `develop`).
2. Set **Root Directory** to `frontend`.
3. Add **Environment Variable** *(must be set before clicking Deploy so Next.js `rewrites()` compiles it into the production build)*:
   - `BACKEND_INTERNAL_URL` = `https://snippulse-api-xxxx.koyeb.app` *(no trailing slash)*
4. Click **Deploy**.
5. Copy your Vercel URL (e.g. `https://snippulse-xxx.vercel.app`).

---

## Step 5: Connect Origins & Live Google OAuth

1. **Update Koyeb Environment Variables** with your real Vercel URL:
   ```env
   FRONTEND_URL=https://snippulse-xxx.vercel.app
   SHORT_BASE_URL=https://snippulse-xxx.vercel.app
   CORS_ORIGINS=["https://snippulse-xxx.vercel.app"]
   GOOGLE_REDIRECT_URI=https://snippulse-xxx.vercel.app/api/v1/auth/google/callback
   ```
   *(Redeploy Koyeb so the updated environment variables take effect.)*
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
