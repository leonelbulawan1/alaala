# Deploying Alaala online (Render + Vercel + Claude)

```
Browser ──HTTPS──▶ Vercel (React frontend) ──HTTPS──▶ Render web service (Docker: FastAPI + SWI-Prolog)
                                                         ├─▶ Render PostgreSQL
                                                         └─▶ Anthropic API (Claude)
```

Time needed: about 20 minutes. You need accounts on GitHub, Render, Vercel and the Anthropic Console.
**Never paste API keys or passwords into chat, code or Git** — only into the hosts' settings pages.

## 0. Put the code on GitHub

```bash
cd Alaala
git remote add origin https://github.com/<you>/alaala.git      # create an empty PRIVATE repo first
git push -u origin main
```

## 1. Get a Claude API key

1. Sign in at <https://console.anthropic.com>, add billing or credits.
2. *API keys → Create key*. Copy it somewhere safe for step 2.
3. Recommended: set a monthly spend limit in the console.

Default model: `claude-sonnet-5-5`. For lower cost set `ALAALA_AI_MODEL=claude-haiku-5-5`.

## 2. Backend + database on Render

1. Render dashboard → **New → Blueprint** → choose your repository. Render reads `render.yaml` and proposes:
   * `alaala-api` — Docker web service built from `backend/Dockerfile` (installs SWI-Prolog),
   * `alaala-db` — PostgreSQL.
2. Fill in the values it asks for:

| Variable | What to enter |
|---|---|
| `ALAALA_AI_API_KEY` | your Anthropic key |
| `ALAALA_ADMIN_EMAIL` / `ALAALA_ADMIN_PASSWORD` | the first administrator (10+ chars, include a number or symbol) |
| `ALAALA_CORS_ORIGINS` | your Vercel URL from step 3 (you can fill it in after step 3 and redeploy) |
| `ALAALA_DEMO_PASSWORD` | one password for every fictional demo account (only used while `ALAALA_SEED_DEMO=true`) |

3. **Apply**. The first build takes a few minutes. When it is live, open
   `https://alaala-api-XXXX.onrender.com/api/health` — you want `"prolog": {"available": true}` and
   `"ai_configured": true`.

On start the container runs `python -m app.cli bootstrap`: migrations → creates the admin if missing → loads the
fictional demo vault once if `ALAALA_SEED_DEMO=true` and no owner exists yet.

## 3. Frontend on Vercel

1. Vercel → **Add New → Project** → import the same repository.
2. **Root Directory:** `frontend` (framework is detected as Vite; `vercel.json` adds SPA routing and security headers).
3. **Environment variable:** `VITE_API_BASE_URL = https://alaala-api-XXXX.onrender.com` (your Render URL, no trailing slash).
4. Deploy. Copy the production URL (e.g. `https://alaala.vercel.app`) into Render's `ALAALA_CORS_ORIGINS`
   and redeploy the API. Preview deployments named `alaala…vercel.app` are already allowed by
   `ALAALA_CORS_ORIGIN_REGEX`.

If you use a custom domain for the API, add it to `connect-src` in `frontend/vercel.json`.

## 4. After the defense — switch to “real use” mode

| Setting (Render) | Value | Why |
|---|---|---|
| `ALAALA_ALLOW_SIMULATION` | `false` | hides the simulated date and tamper tools |
| `ALAALA_SEED_DEMO` | `false` | no demo data on a fresh database |
| demo accounts | delete or change passwords | fictional accounts should not stay open |

## Things to know about free plans

* **Render free web services sleep after ~15 minutes idle**; the first request then takes up to a minute (the
  frontend says so if it can't reach the server). Use a paid instance for a smooth demo.
* **Render free PostgreSQL expires 30 days after creation**, with 14 more days to upgrade before deletion
  (<https://render.com/docs/free>). For anything beyond a demo, use a paid database and turn on backups.
* Claude usage is billed per token by Anthropic. Each question uses roughly 2–6 model calls.

## Operations

| Task | How |
|---|---|
| Logs | Render → alaala-api → Logs (every response carries an `X-Request-ID`) |
| Run a command | Render → Shell: `python -m app.cli check`, `python -m app.cli create-admin` |
| Backup | `pg_dump "$DATABASE_URL" > alaala.sql` (Render paid plans also have point-in-time recovery) |
| Rotate the JWT secret | change `ALAALA_SECRET_KEY` → everyone is signed out |
| Rotate the Claude key | change `ALAALA_AI_API_KEY` → redeploy |

## Verified vs not verified

Verified in the build environment: the full test suite on PostgreSQL 16; the container's start sequence
(`bootstrap` + `uvicorn --proxy-headers`) in production mode against PostgreSQL; CORS allow/deny rules; per-client
rate limiting behind a proxy; the Claude provider against a simulated Anthropic API.
**Not verified:** building the Docker image (Docker Hub was blocked in the build environment), a real Render or
Vercel deployment, and calls to the real Anthropic API. Do one full rehearsal after deploying.
