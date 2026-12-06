# Launch checklist (submission day)

Everything that needs your accounts or your approval. Everything else is already in the repository: deployment code,
scheduled jobs, the migration script (rehearsed), docs and checks. Budget: about 75 minutes. Do the steps in order.
Commands run in PowerShell from the repository root unless a step says otherwise. Nothing here costs money.

Reference while you go: [deployment.md](deployment.md) (variables, troubleshooting, rollback).

## 0. Before you start (2 min)

- Stop the local preview servers (the local backend writes to the current database).
- `git pull` if you work from another machine.

## 1. New Supabase project in the US (5 min)

1. supabase.com > New project. Name `stormiq-us`, region **East US (North Virginia)**, free plan. Choose a strong
   database password and keep it in your password manager.
2. When it is ready: **Connect** > **Transaction pooler**. Copy the URI and replace `[YOUR-PASSWORD]` with the
   password. It looks like `postgresql://postgres.<ref>:<password>@aws-0-us-east-1.pooler.supabase.com:6543/postgres`.

The old Singapore project stays as it is for now; you pause it after the smoke test (step 10).

## 2. Copy the database (10 min)

```powershell
cd backend; uv run python scripts/migrate_db.py
```

Paste the URL from step 1 at the hidden prompt. About 5 minutes. It must end with **All tables match.**

- Interrupted or failed? Run the same command again. A failed copy leaves the new database empty.
- If it still fails, skip to step 3 and press Enter at its prompt to keep the current database for now. Everything
  works, the chat is just slower, and you can migrate later and switch `DATABASE_URL`.

## 3. Generate the production variables (1 min)

```powershell
cd backend; uv run python scripts/deploy_env.py
```

Paste the same new URL at the prompt. It writes `backend/.env.vercel` and `backend/.env.github` (both git-ignored),
built from your `backend/.env`, with the database switched to the US project and a new `CRON_SECRET`.

## 4. Vercel: the API (10 min)

1. vercel.com > Add New > Project > import `Yuval2306/StormIQ` (allow the Vercel GitHub app to access the repository if
   asked).
2. Project name `stormiq-api`. **Root Directory: `backend`**. Framework preset: FastAPI (or Other).
3. Environment Variables: open `backend/.env.vercel` in an editor, copy everything, paste into the first Key field.
   All variables fill in at once.
4. Deploy. Then open `https://<api-domain>/health`. Expected: `{"status":"ok","methodology_version":...}`.
   `https://<api-domain>/api/strategic` should answer 401 (the password gate is on).
5. Note the production domain (project > Domains), e.g. `stormiq-api.vercel.app`.

## 5. Vercel: the app (5 min)

1. Add New > Project > import the same repository again.
2. Project name `stormiq` (it becomes `stormiq.vercel.app` if free). **Root Directory: `frontend`**, framework Next.js.
3. Environment variable `BACKEND_URL` = `https://<api-domain>` from step 4 (no trailing slash).
4. Deploy.

## 6. Smoke test (10 min)

On the app's domain, in a private window:

- [ ] Log in with the app password.
- [ ] Map shows 40 hubs; switch Long-term exposure / Next 72 hours; click a hub.
- [ ] Ask in English: "Which hubs are most exposed to hurricanes?". The answer streams in, with a card and sources.
- [ ] Switch to Hebrew and ask a follow-up; voice input and read-aloud work.
- [ ] Weights: change a preset; the ranking changes.
- [ ] Take a Tour plays in both languages; the pointing hand disappears after the first tour.
- [ ] The stale-data banner is expected until step 7 runs.

Avoid mistyping the password 5 times in a row: behind Vercel the login rate limit may group visitors together
(see [security-review.md](security-review.md)) and would lock everyone out for 5 minutes.

## 7. 10-minute alert poll on cron-job.org (5 min)

1. Sign up at cron-job.org (free).
2. Create cronjob:
   - URL `https://<api-domain>/api/internal/poll`
   - Schedule: every 10 minutes
   - Advanced: request method **POST**; header `Authorization` = `Bearer <CRON_SECRET>` (the value is in
     `backend/.env.vercel`); timeout 30 s
   - Notifications: on failure
3. Save, then "Test run". Expected: HTTP 200 and `{"notifications": ..., "emailed": ...}`. Reload the app: the
   stale-data banner is gone.

## 8. Daily job on GitHub Actions (3 min)

```powershell
gh secret set -f backend/.env.github
```
```powershell
gh variable set JOBS_ENABLED --body true
```
```powershell
gh workflow run daily-jobs.yml; Start-Sleep 5; gh run watch
```

The run should end green (it takes a few minutes: NOAA download for 40 hubs).

## 9. Make the repository public (5 min)

First add the live address to the top of `README.md`, under the first paragraph, and commit it:

```
**Live app:** https://<app-domain> (the password is in the submission email)
```

Then:

```powershell
python scripts/secret_scan.py
```

It must print **No secrets found.** Then:

```powershell
gh repo edit Yuval2306/StormIQ --visibility public --accept-visibility-change-consequences
```

Note: commit author lines show the email address git was configured with. If you prefer to hide it in future
commits, use GitHub's noreply address (GitHub > Settings > Emails); existing commits keep theirs.

## 10. After the submission (optional)

- Point local development at the new database: in `backend/.env`, set `DATABASE_URL` to the new project's
  **Session pooler** URL (port 5432). Edit it in your editor.
- Pause the Singapore project once the smoke test (step 6) has passed: Supabase > that project > Settings >
  General > Pause project. Its tables have row-level security off, and the repository will be public. A paused
  project can be restored from the dashboard if you need to roll back; delete it after a week without problems.
- Free subdomain: `is-a.dev` (pull request to their repository), then add the domain to the frontend project in Vercel.
