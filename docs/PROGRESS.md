# Progress

**Current milestone:** M2 GitHub. The code is complete; the check against the owner's own GitHub App
is outstanding.

**Blocker:** the GitHub App's client ID and secret in `.env`, and a test repository with an open PR.

**Next task:** sign in with the real app, open a pull request from a private test repository, and
confirm token refresh. Then start M3 with the analysis tables and stuck-job recovery.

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
- A job whose worker dies stays `running` (M3).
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
