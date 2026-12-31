# Architecture

One backend codebase runs as two processes, an API and a worker. PostgreSQL stores the data and is
also the job queue. Parts marked *planned* do not exist yet.

```mermaid
flowchart LR
  Web[React app] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  Worker --> DB
  API --> GitHub[GitHub API]
  Worker --> GitHub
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
| `analysis` | Pipeline, Ruff, analyses and findings | Built for Python |
| `ai`, `reports` | Model providers, output validation, export | Planned, M3 |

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
- Failed jobs store only an error code or the exception type, because messages may contain private
  code.
- The logs of a failed job hold an error code or the exception type and stack, never its message.
- A running job sends a heartbeat every 15 seconds. After 60 seconds without one, any worker puts it
  back in the queue. A job that loses its worker 3 times fails with `WorkerLost`.
- Each claim has an attempt number. A worker that lost its claim is stopped and cannot change the
  job's result.
- A handler can therefore run more than once. Repeating it must be safe, and it must not block the
  event loop, because that stops the heartbeats.

## Analysis pipeline

Built, for Python files:

1. `POST /api/repositories/{owner}/{repo}/pulls/{number}/analyses` queues a job for the newest
   commit. A user can have one unfinished analysis per pull request.
2. The worker reads the diff and the changed files with that user's token. If the pull request gets
   a new commit first, the analysis fails with `pull_request_changed`.
3. A file is checked only if its content matches the diff line by line.
4. Ruff reads each file through stdin, so repository files are never written to disk. It ignores
   configuration files and `noqa` comments, and does not receive PRISM's environment variables.
5. Findings that touch an added line are stored with the code they quote. Severity is PRISM's own
   rating of each rule, because Ruff has none.
6. Everything not analysed is listed in `skipped` with a reason.

Limits: 300 files per pull request, 500 KB per file, 100 findings per file, 10 lines per snippet.
A problem that a change causes on a line it did not touch is not reported.

Planned:

- Semgrep with PRISM's own rules, and JavaScript/TypeScript.
- A model that gets the changed code and nearby context as untrusted data, and no tools. Its output
  is checked against a strict schema, and findings whose quoted code is not at the cited lines are
  dropped.
- The report, with static-analysis results and AI hypotheses labelled separately.

## Data retention

Stored now: the user's GitHub profile, encrypted tokens and sessions. `DELETE /api/auth/me` removes
them and revokes PRISM's access on GitHub. Pull requests and diffs are not stored.

Rules for stored analyses:

- An analysis stores the repository name, pull request number and title, commit IDs, findings and
  what was skipped. It never stores full source files.
- A finding's evidence is at most 2,000 characters, enforced by the database.
- An analysis belongs to the user who started it. Deleting the account deletes its analyses and
  findings. `DELETE /api/analyses/{id}` deletes one.
- A user can still read their own analyses after losing access to the repository on GitHub.
- Evidence is quoted exactly, so a password written in the code also appears in its finding.
- Job rows are kept after deletion, so a job's payload and `dedupe_key` may hold only IDs.
