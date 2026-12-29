# Progress

**Current milestone:** M1 Foundation is complete. M2 has not started.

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

**Known gaps**

- A job whose worker dies stays `running` (fix due in M3).
- No CI yet (M6). No licence file yet: the owner needs to choose one.

**Blockers:** M2 needs a GitHub App registered by the owner, and a test repository with an open PR.

**Next task:** M2, starting with GitHub App sign-in, encrypted token storage and sessions.
