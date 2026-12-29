# Architecture

One backend codebase runs as two processes, an API and a worker. PostgreSQL stores the data and is
also the job queue. Parts marked *planned* do not exist yet.

```mermaid
flowchart LR
  Web[React app] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  Worker --> DB
  API --> GitHub[GitHub API]
  Worker -. planned .-> GitHub
  Worker -. planned .-> LLM[Ollama or API provider]
```

## Backend modules

| Module | Responsibility | Status |
|---|---|---|
| `core` | Settings, logging with redaction, error format | Built |
| `db` | Engine, sessions, model registry | Built |
| `jobs` | Queue and worker | Built |
| `api` | Routes, middleware, sign-in and origin checks | Built |
| `auth` | Users, sessions, encrypted GitHub tokens | Built |
| `github` | Authorization, read-only API client, diff parser | Built |
| `analysis`, `ai`, `reports` | Pipeline, providers, validation, export | Planned, M3 |

## Sign-in and GitHub access

- Sign-in uses the GitHub App's user authorization with PKCE. The `state` value and PKCE verifier
  travel in an encrypted cookie that lasts 10 minutes.
- The session cookie is random, `HttpOnly` and `SameSite=Lax`, and lasts 7 days. The database stores
  only its hash. The cookie is `Secure` when `PRISM_PUBLIC_URL` uses HTTPS.
- GitHub tokens are encrypted in the database and never sent to the browser. They are refreshed when
  close to expiry, under a row lock because each refresh token works once.
- Every GitHub request uses the signed-in user's own token, so GitHub decides what they can see.
- State-changing requests from other websites are rejected by their `Origin` header.

## Diffs

- Line numbers come from hunk headers and are checked against the header's line counts. A patch that
  does not add up is marked `malformed` and never guessed at.
- A file without a text diff (binary, too large, or only renamed) is marked `unavailable`.
- PRISM reads at most 300 files per pull request and marks longer ones `truncated`.

## Job queue

- A worker claims the oldest queued job with `FOR UPDATE SKIP LOCKED`, so workers never share a job.
- A partial unique index allows one unfinished job per `dedupe_key`.
- Failed jobs store only the exception type, because messages may contain private code.
- **Known gap:** if a worker dies during a job, the job stays `running`. Recovery is due in M3,
  before the first real job kind exists.

## Analysis pipeline (planned, M3)

1. Fetch the diff and changed files, within size limits.
2. Run Ruff and Semgrep on copies in a temporary folder, using only PRISM's own configuration.
3. Send the changed code and nearby context to the model as untrusted data. The model gets no tools.
4. Check output against a strict schema and drop findings whose quoted code is not at the cited lines.
5. Build the report, labelling static-analysis results and AI hypotheses separately and listing
   anything skipped.

## Data retention

Stored now: the user's GitHub profile, encrypted tokens and sessions. `DELETE /api/auth/me` removes
them and revokes PRISM's access on GitHub. Repositories, pull requests and diffs are not stored.

PRISM will store findings and short evidence snippets, not full source files. Deletion rules will be
defined with the analysis tables in M3.
