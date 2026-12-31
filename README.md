# PRISM

AI code review intelligence for GitHub pull requests.

> **Status: early development.** The API can sign users in with GitHub, read repositories,
> pull requests and diffs, and check the Python files in a pull request with Ruff. The web app has
> sign-in only, and AI review is not built yet. See [docs/PROGRESS.md](docs/PROGRESS.md).

PRISM will read a pull request, run static analysis and a language model over the change, and
report possible bugs and security risks with the evidence, the exact lines and a suggested fix.
It will not find every problem, and it will mark AI findings as hypotheses.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), Node.js 22.12 or newer, and Docker.

1. Copy `.env.example` to `.env`. Replace `change-me` in both places with the same password, and
   set `PRISM_ENCRYPTION_KEY` using the command shown in the file.
2. Start the database and create the tables:

   ```
   docker compose up -d --wait
   cd backend
   uv sync
   uv run alembic upgrade head
   ```

3. Start each of these in its own terminal:

   | Process | Folder | Command |
   |---|---|---|
   | API | `backend` | `uv run uvicorn prism.main:create_app --factory --reload` |
   | Worker | `backend` | `uv run python -m prism.jobs.worker` |
   | Web app | `frontend` | `npm install`, then `npm run dev` |

4. Open http://localhost:5173. API docs are at http://localhost:8000/api/docs.

## Connect GitHub

1. On GitHub, open Settings → Developer settings → GitHub Apps → New GitHub App:

   | Setting | Value |
   |---|---|
   | Homepage URL | `http://localhost:5173` |
   | Callback URL | `http://localhost:5173/api/auth/github/callback` |
   | Expire user authorization tokens | On |
   | Webhook → Active | Off |
   | Repository permissions | Contents: read-only. Pull requests: read-only |

2. Generate a client secret. Put it and the client ID in `.env` as `PRISM_GITHUB_CLIENT_SECRET` and
   `PRISM_GITHUB_CLIENT_ID`, then restart the API.
3. Install the app on the repositories PRISM should read.
4. Open http://localhost:5173 and sign in.

## Checks

| Folder | Commands |
|---|---|
| `backend` | `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` |
| `frontend` | `npm test`, `npm run lint`, `npm run format:check`, `npm run build` |

Backend tests need the database running. They recreate a separate `prism_test` database each time
and do not touch your development data.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Decisions](docs/DECISIONS.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md)

## Licence

[MIT](LICENSE)
