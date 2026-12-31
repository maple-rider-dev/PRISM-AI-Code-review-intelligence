# Progress

**Current state:** M3 to M6 are built and checked with a simulated GitHub. M2 stays open until PRISM
is checked against the owner's own GitHub App, and M7 waits for that.

**Blocker:** the GitHub App's client ID and secret in `.env`, and a private test repository with an
open pull request.

**Next task:** with those in place, sign in, analyse the private pull request, confirm token refresh
after 8 hours, and delete the account. Then launch.

## 2026-12-31: M3 to M6

**Completed**

- AI review with Ollama: strict output schema, and every quote checked against the file.
- Semgrep with 11 of PRISM's own rules, for Python, JavaScript and TypeScript.
- Web app: repositories, pull requests, three-panel workspace, filters, history, export, deleting an
  analysis or the account.
- Request limits, security tests, browser tests.
- Docker deployment, CI workflow, deployment guide, and an evaluation of the model.

**Verified**

- Backend: 171 tests, Ruff and strict mypy pass. Frontend: 21 tests, ESLint, Prettier and the build
  pass. Browser: 3 tests in Chrome pass, from sign-in to deletion and on a small screen.
- The real model reviewed a simulated pull request in the browser, with correct lines.
- Correct AI findings are no longer dropped when the model counts an empty line next to the code.
  Before, this hid the division by zero in the demo in 4 of 6 runs.
- Model quality on a small test set: see `EVALUATION.md`.
- Docker: all services start and are healthy, no container runs as root, and Ruff, Semgrep and the
  model work inside the worker container. Backup and restore work as documented.
- A clean clone starts by following the README. The API and worker restart after a crash.
- The backend checks also pass in a Linux container.
- The code is on GitHub, and all four CI jobs (backend, frontend, browser, images) passed on the
  first push.
- No known vulnerabilities in the dependencies (`npm audit`, `uv audit`). No secrets in the git
  history.

**Not verified**

- Sign-in, token refresh, private repositories and account deletion against the real GitHub.
- HTTPS behind a proxy, and Docker on a Linux server.

**Known limits**

- The model misses bugs and gives false alarms (`EVALUATION.md`).
- Semgrep fails on Windows if the temporary folder's path is very long. The analysis then says so.
- On Windows, run the frontend commands from a path with an upper-case drive letter (`D:\`). Vitest
  fails with a lower-case one.
- A finding about a hardcoded password quotes the password (see `ARCHITECTURE.md`).

## 2026-12-31: M3 started, static analysis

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
