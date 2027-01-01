# LeetSync Pro

**[Live Demo](https://leetsync-pro.vercel.app/)**

The application uses a private FastAPI service and PostgreSQL. Local development defaults to SQLite. Record practice, tag a problem for review, update notes, inspect streaks and export CSV. A record created with **Record practice** stays on the server. The separate GitHub sync endpoints require explicit configuration.

The [previous address](https://ishank2301.github.io/LeetSync-Pro/) redirects to the private dashboard. The default build contains no preloaded problems.

## Next-stage engineering plan

[Engineering roadmap](ROADMAP.md) · Planned work and release checks

1. **Harden** — Bulk imports save an intent before GitHub publication. Each accepted submission has a distinct file under `solutions/attempts/<submission_id>.<ext>`. Retry the same bulk sync after an interruption. The service verifies file content and stores its GitHub blob revision without duplicating history. A conflicting remote file is never overwritten. The dashboard and CSV export use all history pages.
2. **Deliver** — Test both database engines and rehearse Vercel rollback.
3. **Measure** — Track import outcomes and dashboard latency as history grows.
4. **Expand** — Turn review tags into a due queue with an owner-controlled cadence.

## Run the full app

Use Python 3.11 in a virtual environment and Node 24. From the project root run `python -m pip install -r requirements.txt`, `npm ci` and `npm run build`. Set the environment below through the host or a private root `.env` based on [backend/.env.example](backend/.env.example). Start `python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000`. Open [the dashboard](http://127.0.0.1:8000/) and enter the owner access token. The browser only holds this token in memory until disconnect or refresh. During frontend development `npm run dev` proxies API requests to port 8000.

| Setting | Purpose |
|---|---|
| DASHBOARD_TOKEN | Required. Generate a unique random secret of at least 32 characters for this single-owner dashboard. Never expose this in Vite configuration. |
| DATABASE_URL | Required on Vercel. Connect a dedicated Neon database to production through the Vercel integration. Keep this connection string server-side. |
| DATA_DIR | Persistent writable directory. Defaults to `./data` in local use. Existing `stats.json` history in that directory is imported once by the local SQLite store. The PostgreSQL service starts independently. Back up the old file securely. |
| GITHUB_REPO and GITHUB_TOKEN | Optional server-only credentials for publishing solutions. Scope the token to contents access in the chosen owner/repo. |
| LEETCODE_SESSION | Optional server-only authorization for bulk sync. This operation can publish code to GitHub. |
| DASHBOARD_ORIGIN and VITE_API_BASE_URL | For a split deployment, set the exact allowed HTTPS frontend origin on the API and the HTTPS API URL including `/api/v1` at Vite build time. Omit both for one origin. Use separate credentials and volumes for development, preview and production. |

## Hosting and checks

On Vercel, deploy the root directory with the Vite preset. The Python entry point in `api/index.py` serves `/api/v1/*`. Set the production database URL and owner secret before deploying. Check the [production health endpoint](https://leetsync-pro.vercel.app/api/v1/health) for `postgresql`. Use separate credentials and databases for any preview. Local history stays on its original disk.

For self-hosted SQLite, build `docker build -t leetsync .` and run `docker run --rm -p 127.0.0.1:8000:8000 --env-file .env -e DATA_DIR=/data -v leetsync-data:/data leetsync`. Use one container with a persistent volume writable by the dashboard user. Terminate TLS and rate-limit public traffic at the gateway. Keep the database and secrets out of static hosting. The [readiness endpoint](http://127.0.0.1:8000/api/v1/health) checks database access and token configuration. GitHub and LeetCode are optional and are not called by readiness checks.

Run `npm test` and `npm run build` from the root. From `backend/`, run `python -m unittest -v test_api`. The tests use a disposable database with no provider credentials. Verify a deployment by recording a problem, restarting the service, reconnecting and checking the record is still present.

See [the extension installation guide](EXTENSION_INSTALL_GUIDE.md) for the separate browser extension.

## License

MIT

## Containers and release checks

Use one profile at a time. Set `DASHBOARD_TOKEN` to a new 48-byte random hexadecimal value. The PostgreSQL profile also needs a disposable hexadecimal `PG_TEST_PASSWORD`. Never reuse hosted credentials.

- `docker compose --profile sqlite up --build --wait` keeps records on the named volume.
- `docker compose --profile postgres up --build --wait` runs a temporary database in memory. The server shares its loopback interface. Stopping PostgreSQL discards these test records.
- Open http://127.0.0.1:8000 and check `/api/v1/health`. Run `docker compose --profile sqlite down` or `docker compose --profile postgres down` before switching.

GitHub checks build the browser client and run the persistence tests with no provider tokens. Preview releases use a different token and database. Verify anonymous denial, create, reload and delete with synthetic data before promoting. Preserve the previous Vercel deployment and roll it back as a unit. Keep the additive tables and columns during rollback.
