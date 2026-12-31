# Progress

**Current milestone:** M3 AI engine, started. M2 stays open until it is checked against the owner's
own GitHub App.

**Blocker for M2:** the GitHub App's client ID and secret in `.env`, and a test repository with an
open PR. Then sign in, open a private pull request and confirm token refresh.

**Next task:** the analysis pipeline: fetch the changed files, run Ruff on them, and store findings.
It needs the owner's approval to make Ruff a runtime dependency.

## 2026-12-31: M3 started

**Completed**

- Recovery of jobs whose worker died, with heartbeats and at most 3 attempts.
- Tables for analyses and findings, and their deletion rules. Nothing writes to them yet.
- Failed jobs no longer log the exception message, which could contain private code.

**Verified**

- Backend: 81 tests, Ruff and strict mypy pass. The migration runs both ways and matches the models.
- Frontend: 8 tests, ESLint, Prettier and the production build pass.
- A worker process was killed during a job; a second worker took the job over and finished it.
- The API and worker start against the migrated development database.

## 2026-12-29: M2

**Completed**

- GitHub App sign-in, sessions, encrypted tokens with refresh, account deletion with revocation.
- API for installations, repositories, open pull requests, pull request details and parsed diffs.
- Sign-in panel in the web app.
- MIT licence.

**Verified**

- Backend: 67 tests, Ruff and strict mypy pass. GitHub is mocked in all of them.
- Frontend: 8 tests, ESLint, Prettier and the production build pass.
- Pull request and diff reading against 9 real public pull requests (fastapi, vite, ruff): all 980
  parsed context and added lines in 24 files matched the files on GitHub.

**Not verified:** sign-in, token refresh and private repositories against the real GitHub; the page
in a real browser.

**Known gaps**

- No rate limiting on PRISM's own API yet (M5).
- No CI yet (M6).

## 2026-12-29: M0 and M1

**Completed**

- Architecture, decisions and roadmap.
- API with health checks, request IDs, one error format, CORS, and JSON logs that redact credentials.
- PostgreSQL job queue and worker, with the first migration.
- Web app shell with a live system status page.

**Verified**

- Backend: 20 tests, Ruff and strict mypy pass. The migration runs both ways and matches the models.
- Frontend: 5 tests, ESLint, Prettier and the production build pass.
- API, worker and web app run together. When the database stops, the API returns a clear 503 and the
  worker retries; both recover when it returns.

**Not verified:** the page has not been checked visually in a browser, only through component tests
and HTTP requests.
