# LeetSync Pro engineering roadmap

[Setup and current behavior](README.md) · [Live application](https://leetsync-pro.vercel.app/) · [API health](https://leetsync-pro.vercel.app/api/v1/health)

The private dashboard stores practice history in PostgreSQL on Vercel or SQLite locally. Manual entries and external publishing are separate operations. The GitHub and LeetCode connections are optional.

The tasks below are proposed work. Complete each phase’s checks before expanding the release.

## Phase 1 · Immediate hardening and technical debt

Make bulk publication recoverable after a failed database write.

- [x] In `backend/app/services/bulk_sync_service.py`, record an import intent keyed by provider submission ID before calling GitHub. On retry, reconcile the target file and revision before recording history. Keep distinct attempts at the same problem.
- [x] Replace the bare exception around HTTP error parsing with explicit decoding errors. Return stable reason codes for expired sessions, rate limits and missing details. Remove provider payloads and usernames from logs.
- [x] Page the full history read in `backend/app/services/stats_service.py`. Keep unique-title counts and CSV exports consistent across page boundaries.

**Acceptance check** — Simulate a successful remote write followed by a failed local commit. Replaying the import yields one synced submission. Two different attempts still produce two history rows and one solved title.

**Phase 1 verification** — Run `npm test`, `npm run lint`, `npm run build` and, from `backend/`, `python -m unittest test_api`. The retry test simulates a successful remote write followed by a local rollback. Replaying the same submission records one row, and a second submission for the same title records a second attempt. This test also passed against a disposable PostgreSQL instance.

## Phase 2 · Production infrastructure and CI/CD

Test both database engines and rehearse Vercel rollback.

- [x] Keep the Node 24 and Python 3.11 stages in `Dockerfile`. Add Docker Compose profiles for a writable SQLite volume and a disposable PostgreSQL instance. Check readiness before running tests.
- [x] Add GitHub Actions jobs for `npm ci`, `npm run lint`, `npm test`, `npm run build`, Ruff and `python -m unittest -v test_api` from `backend/`. Exercise the same record, edit, export and delete flow against both stores.
- [ ] Deploy a Vercel preview using `api/index.py`, a distinct dashboard token and isolated Neon storage. Disable provider writes in CI. Keep the preceding deployment compatible with schema changes.

**Acceptance check** — An anonymous history request is denied. A test owner can create and edit a record, reconnect after restart, export it once and delete it. Rolling back the client preserves the record format.

**Phase 2 implementation** — The release workflow checks both database engines and waits for service readiness. Hosted rollback is a separate operational check.

## Phase 3 · Observability and benchmarking

Track import outcomes and dashboard latency as history grows.

- [ ] Emit structured JSON events with request ID, operation, database engine, elapsed time and result code. Exclude notes, code, credentials and provider response bodies.
- [ ] Count fetched, skipped, published, reconciled and failed items separately. Report completed publications per eligible submission. Track provider throttling independently of database failures.
- [ ] Benchmark summary, history and CSV export on 100, 1,000 and 10,000 synthetic attempts. Record median and p95 durations for a fixed release and runner.

**Acceptance check** — A replay with an expired session produces zero publishes and a visible authorization error. Every input in a mixed run has an outcome and the benchmark reports both engines.

## Phase 4 · Advanced features

Turn review tags into a due queue with an owner-controlled cadence.

- [ ] Store review events separately from sync history. Let the owner grade recall, defer a problem or remove it from the queue without changing solve counts.
- [ ] Show due work by topic and compare seven-day recall with prior weeks. Include timezone handling and an export of review decisions.

**Acceptance check** — Reviewing a problem on two devices changes its due date once. Reimporting its solution preserves the schedule, notes and streak.
