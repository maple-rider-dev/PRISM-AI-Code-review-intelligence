# PRISM

AI code review intelligence for GitHub pull requests.

PRISM reads a pull request, checks the lines it adds, and reports possible bugs and security risks.
Each finding quotes the exact lines and explains the problem. Findings from fixed rules and
hypotheses from a language model are always labelled separately.

> **Status: early development.** The whole workflow works in the browser with a simulated GitHub.
> Sign-in with a real GitHub App is not tested yet. See [docs/PROGRESS.md](docs/PROGRESS.md).

## What it does

- Signs you in with GitHub and lists your repositories and open pull requests.
- Checks Python with [Ruff](https://docs.astral.sh/ruff/), and Python, JavaScript and TypeScript
  with [Semgrep](https://semgrep.dev), using PRISM's own rules, and with a language model that runs on your own computer through [Ollama](https://ollama.com).
- Shows the findings next to the diff, with filters, history, and JSON and Markdown export.
- Lists every file it could not fully check, and why.

## What it does not do

- It does not find every problem. No findings does not mean the change is correct.
- AI findings can be wrong. [docs/EVALUATION.md](docs/EVALUATION.md) shows how often the default
  model was right on a small test set.
- It looks only at added lines and the code near them, so it misses problems that a change causes in
  other files or in lines it did not touch.
- It never writes to GitHub: no comments, approvals or commits.

![An analysis with one static finding and one AI hypothesis](docs/images/analysis.png)

This screenshot shows the real model on a simulated pull request.

## Privacy

- PRISM asks GitHub for read-only access and uses your own permissions.
- Changed code goes from GitHub to your PRISM server and to the Ollama address you set. By default
  both are on your own computer.
- PRISM stores your GitHub profile, encrypted tokens, and your analyses. An analysis contains the
  pull request's title, findings and short code quotes, never whole files. A quote is exact, so a
  password written in the code also appears in its finding.
- In the web app you can delete an analysis, or your account with all its analyses and PRISM's access
  on GitHub.

## Run it with Docker

You need Docker, and [Ollama](https://ollama.com) for AI review.

1. Copy `.env.example` to `.env`. Replace `change-me` in both places with the same password, made of
   letters and digits only. Set `PRISM_ENCRYPTION_KEY` using a command shown in the file.
2. Get the model, about 3.3 GB: `ollama pull qwen3.5:4b`. To run without AI review, set
   `PRISM_AI_PROVIDER=none` instead.
3. [Connect GitHub](#connect-github).
4. Start PRISM from the project folder:

   ```
   docker compose --profile app up -d --build --wait
   ```

5. Open http://localhost:5173.

[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers HTTPS, updates, backups and servers.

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
   `PRISM_GITHUB_CLIENT_ID`, then start or restart PRISM.
3. Install the app on the repositories PRISM should read.
4. Open http://localhost:5173 and sign in.

## Develop

You need [uv](https://docs.astral.sh/uv/), Node.js 22.12 or newer, and Docker. Set up `.env` as
above, then:

```
docker compose up -d --wait
cd backend
uv sync
uv run alembic upgrade head
```

Start each of these in its own terminal:

| Process | Folder | Command |
|---|---|---|
| API | `backend` | `uv run uvicorn prism.main:create_app --factory --reload` |
| Worker | `backend` | `uv run python -m prism.jobs.worker` |
| Web app | `frontend` | `npm install`, then `npm run dev` |

Open http://localhost:5173. API docs are at http://localhost:8000/api/docs.

To try PRISM without a GitHub App, run `uv run python -m tests.e2e_server` in `backend` instead of
the API and worker. It simulates GitHub and the model. Start the web app with the environment
variable `PRISM_API_URL` set to `http://127.0.0.1:8001`. Add `--real-model` to use Ollama.

### Checks

| Folder | Commands |
|---|---|
| `backend` | `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` |
| `frontend` | `npm test`, `npm run lint`, `npm run format:check`, `npm run build`, `npm run test:e2e` |

Backend tests need the database running. They recreate a separate `prism_test` database each time
and do not touch your development data. `npm run test:e2e` runs the whole app in Google Chrome with
a simulated GitHub and model, in its own `prism_e2e` database. `uv run python -m evals.run --show` measures the model.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Decisions](docs/DECISIONS.md) ·
[Deployment](docs/DEPLOYMENT.md) · [Evaluation](docs/EVALUATION.md) · [Roadmap](docs/ROADMAP.md) ·
[Progress](docs/PROGRESS.md)

## Licence

[MIT](LICENSE)
