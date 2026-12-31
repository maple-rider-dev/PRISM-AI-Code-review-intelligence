# Progress

**Current milestone:** M3 AI engine, started. M2 stays open until it is checked against the owner's
own GitHub App.

**Blocker for M2:** the GitHub App's client ID and secret in `.env`, and a test repository with an
open PR. Then sign in, open a private pull request and confirm token refresh.

**Next task:** the AI step: a provider for Ollama, a strict output schema, and dropping findings
whose quoted code is not at the cited lines. `qwen3.5:4b` is already installed on the owner's PC.

## 2026-12-31: M3 started

**Completed**

- Recovery of jobs whose worker died, with heartbeats and at most 3 attempts.
- Tables for analyses and findings, and their deletion rules.
- Analysis of Python files with Ruff, from the API request to stored findings.
- API to start, list, read and delete analyses. The web app does not use it yet.
- Failed jobs no longer log the exception message, which could contain private code.

**Verified**

- Backend: 106 tests, Ruff and strict mypy pass. The migration runs both ways and matches the models.
- Frontend: 8 tests, ESLint, Prettier and the production build pass.
- A worker process was killed during a job; a second worker took the job over and finished it.
- The API and worker start against the migrated development database.
- The pipeline ran on 12 real public pull requests (django, ansible, home-assistant). They gave one
  finding, and its quoted code matched the file on GitHub.
- On 400 installed library files, the pipeline gave the same 119 findings as Ruff run directly on the
  files, with exact quotes.

**Not verified:** starting an analysis as a signed-in user on the real GitHub, which needs the GitHub
App.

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

- A finding about a hardcoded password quotes the password (see `ARCHITECTURE.md`).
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
