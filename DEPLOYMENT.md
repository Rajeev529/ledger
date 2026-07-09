# Deploying to Vercel (with Aiven Postgres + Cloudinary)

This project is configured to deploy on Vercel as a Django WSGI app, with:
- **Database**: Aiven Postgres (free tier) — Vercel's filesystem can't hold a persistent SQLite file, so Postgres is required in production.
- **Media storage**: Cloudinary — Vercel's filesystem is ephemeral/read-only for serverless functions, so uploaded profile pictures and payment screenshots can't be saved to local disk in production. Cloudinary handles this instead.
- **Static files**: served via Vercel's static build + Whitenoise as a fallback.

## 1. Get your Aiven Postgres connection string

1. Log into [Aiven Console](https://console.aiven.io/) → create (or open) a PostgreSQL service (free tier).
2. Go to the service → **Overview** → **Connection information** → copy the **Service URI**.
   It looks like:
   ```
   postgres://avnadmin:PASSWORD@your-service-name.aivencloud.com:12345/defaultdb?sslmode=require
   ```
3. Keep this — you'll paste it into Vercel as `DATABASE_URL`.

## 2. Get your Cloudinary URL

1. Sign up at [cloudinary.com](https://cloudinary.com/) (free tier).
2. Dashboard → copy the **API Environment variable**, looks like:
   ```
   cloudinary://<api_key>:<api_secret>@<cloud_name>
   ```
3. Keep this — you'll paste it into Vercel as `CLOUDINARY_URL`.

## 3. Push this project to GitHub

Vercel deploys from a Git repo. Push this project (with all the files in this zip) to a new GitHub repo first.

## 4. Import into Vercel

1. [vercel.com/new](https://vercel.com/new) → Import your GitHub repo.
2. Vercel should auto-detect `vercel.json` — leave build settings as-is (it's already configured).
3. **Before deploying**, add Environment Variables (Project Settings → Environment Variables):

| Key | Value |
|---|---|
| `SECRET_KEY` | Generate one: `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `False` |
| `DATABASE_URL` | Your Aiven Service URI from step 1 |
| `CLOUDINARY_URL` | Your Cloudinary URL from step 2 |
| `ALLOWED_HOSTS` | `your-project-name.vercel.app` (add your custom domain too if you attach one, comma-separated) |
| `CSRF_TRUSTED_ORIGINS` | `https://your-project-name.vercel.app` (comma-separated if multiple) |
| `EMAIL_HOST_USER` | Your platform Gmail (for OTP emails) |
| `EMAIL_HOST_PASSWORD` | Its Gmail App Password |

   You won't know the exact `.vercel.app` URL until the first deploy — deploy once, then come back and update `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` with the real URL, then redeploy.

4. Click **Deploy**. Vercel will run `build_files.sh`, which installs dependencies, runs `migrate`, and runs `collectstatic`.

## 5. Create an admin user (one-time)

Vercel's serverless environment doesn't give you a persistent shell, so `createsuperuser` needs a workaround. Easiest options:

- **Option A — locally, pointed at Aiven**: on your own machine, set `DATABASE_URL` to the same Aiven URI in a local `.env`, then run `python manage.py createsuperuser` locally. It creates the user directly in the shared Aiven database.
- **Option B — Django shell via Vercel CLI**: `vercel env pull .env.local` then run management commands locally against production env vars.

## 6. Verify

- Visit your `.vercel.app` URL — homepage should load with styling (confirms static files + Whitenoise are working).
- Sign up a test account — confirms Postgres connection works.
- Upload a profile picture — confirms Cloudinary is working (check your Cloudinary Media Library to see it landed there).
- `/test/control-panel/` should return a 404 — confirms `DEBUG=False` correctly disabled the dev-only test panel.

## Notes / things that differ from local dev

- **The Test Control Panel (`/test/control-panel/`) is automatically disabled** when `DEBUG=False`. You won't be able to fast-forward the simulated billing month in production — use a real scheduled job (see below) instead.
- **SQLite is never used in production** — only as a local-dev fallback when `DATABASE_URL` isn't set.
- **Recurring monthly billing**: this project doesn't include a scheduler. For production, you'll want a real cron job (e.g. [Vercel Cron Jobs](https://vercel.com/docs/cron-jobs) calling a small authenticated endpoint, or an external service) that calls the same bill-generation logic used by the Test Control Panel's "Advance Month" button — on the 1st of each real month.
- **Cold starts**: serverless functions spin down when idle; the first request after inactivity will be slower. This is normal for Vercel's free tier.
