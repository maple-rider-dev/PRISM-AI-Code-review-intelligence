# Architecture

One backend codebase runs as two processes, an API and a worker. PostgreSQL stores the data and is
also the job queue. Parts marked *planned* do not exist yet.

```mermaid
flowchart LR
  Web[React app] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  Worker --> DB
  API -. planned .-> GitHub[GitHub API]
  Worker -. planned .-> GitHub
  Worker -. planned .-> LLM[Ollama or API provider]
```

## Backend modules

| Module | Responsibility | Status |
|---|---|---|
| `core` | Settings, logging with redaction, error format | Built |
| `db` | Engine, sessions, model registry | Built |
| `jobs` | Queue and worker | Built |
| `api` | Routes and request middleware | Health checks only |
| `auth`, `github` | Sign-in, tokens, repositories, PRs, diffs | Planned, M2 |
| `analysis`, `ai`, `reports` | Pipeline, providers, validation, export | Planned, M3 |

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

PRISM will store findings and short evidence snippets, not full source files. Deletion rules will be
defined with the analysis tables in M3.
