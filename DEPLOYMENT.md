# Deploying Stacklens for free

Everything here runs on free plans that can be started without a credit card (checked December 2026). If a signup page asks for a card, stop there: plans change.

```
Browser ──► Vercel (dashboard) ──/api, /auth──► Render (FastAPI backend) ──► Render Key Value (Redis)
                                                   ▲                    ├──► Neon (Postgres)
Your Node apps + @stacklens/sdk ──── /ingest ──────┘                    └──► Qdrant Cloud (vectors)
```

The browser only talks to the Vercel address. `dashboard/next.config.ts` forwards `/api` and `/auth` to the backend, so the login cookie belongs to the dashboard's own host.

## 1. Accounts and databases

Sign up with GitHub where you can. Choose US West (Oregon) or the nearest region offered, because the backend runs in Oregon.

1. **Neon** (neon.com): create a project and copy the connection string with **connection pooling turned off**. The pooler can break the prepared statements the backend uses.
2. **Qdrant Cloud** (cloud.qdrant.io): create a free cluster. Copy its URL, including `:6333`, and an API key.
3. **Google AI Studio** (aistudio.google.com): create a Gemini API key. Without one, tracing still works but the AI agent does not.

## 2. Backend on Render

1. Push this repository to GitHub.
2. In Render, choose **New > Blueprint** and select the repository. It reads `render.yaml`, which defines the backend and its Redis.
3. Fill in `DATABASE_URL`, `QDRANT_URL`, `QDRANT_API_KEY` and `GEMINI_API_KEY` when asked. `JWT_SECRET` is generated for you.
4. When the deploy finishes, open `https://<your-backend>.onrender.com/health`. It should show `{"status":"ok"}`.

If the Blueprint flow asks for a card, create the same two things by hand: a free **Key Value** instance, then a free **Web Service**, copying the settings from `render.yaml`.

## 3. Dashboard on Vercel

1. Choose **Add New > Project** and import the repository.
2. Set **Root Directory** to `dashboard`.
3. Add the environment variable `NEXT_PUBLIC_BACKEND_URL` = `https://<your-backend>.onrender.com`.
4. Deploy, open the Vercel address and create your account.

The variable is read during the build, so redeploy if it changes.

## 4. SDK on npm

1. Create an npm account. Either create a free npm organisation called `stacklens`, or change `name` in `sdk/package.json` to `@<your-npm-username>/stacklens`. If you rename it, also update the snippet in `dashboard/app/(app)/settings/page.tsx`, the `require` calls in `demo/` and `testapp/`, and the dependency in `demo/package.json`.
2. Publish from the repository root:

```bash
npm install
npm login
npm publish -w sdk
```

## 5. Check it

Create a service under **Settings**, then run this in a separate Node project with the key it shows:

```js
const { stacklens, runWithSpan } = require('@stacklens/sdk')

stacklens({
  serviceId: 'my-app',
  apiKey: process.env.STACKLENS_API_KEY,
  backendUrl: 'https://<your-backend>.onrender.com',
})

runWithSpan('hello', async () => {})
setTimeout(() => {}, 90_000) // keep running long enough for a sleeping backend to wake
```

The span should appear in the live feed.

## Limits of the free plans

| What | Effect |
|---|---|
| Render sleeps after 15 minutes without requests | The next request takes about a minute. Background jobs, including anomaly detection, stop while it sleeps. |
| Render's free Redis is in memory only | A restart loses spans that have not reached Postgres yet, normally a few seconds' worth. The worker recovers by itself. |
| Neon: 1 GB and 100 compute-hours a month | `render.yaml` deletes spans after 7 days, and periodic jobs pause after 10 minutes without spans so Neon can sleep. Constant traffic can still use up the hours: at the smallest size they last about 400 hours awake. |
| Qdrant suspends a free cluster after a week unused and deletes it about three weeks later | Reactivate it in their dashboard, then restart the backend. Tracing works without it. |
| Vercel Hobby | Personal, non-commercial use only. |
| Render's monthly bandwidth | Without a card, going over it suspends the service until the next month instead of billing you. |

Signup is open to anyone who finds the URL, and every organisation shares your Gemini quota.
