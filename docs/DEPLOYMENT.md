# Deployment

Docker Compose runs PRISM on one machine: a web server, the API, the worker and PostgreSQL. The
containers have no root rights, and only the web server is reachable, from this machine only.

## Start

1. Copy `.env.example` to `.env` and fill it in as described in the README. Use only letters and
   digits in `POSTGRES_PASSWORD`, because it becomes part of a URL.
2. Run this from the project folder. Use the same command to update to a new version:

   ```
   docker compose --profile app up -d --build --wait
   ```

3. Open http://localhost:5173. Set `PRISM_WEB_PORT` in `.env` to use another port, and change
   `PRISM_PUBLIC_URL` and the GitHub App's callback URL to match.

Database migrations run first, and the API and worker start only if they succeed. Everything
restarts by itself after a crash or reboot.

| Task | Command |
|---|---|
| See the state | `docker compose --profile app ps` |
| Read the logs | `docker compose --profile app logs -f api worker` |
| Stop, keeping the data | `docker compose --profile app down` |

## The AI model

The worker reaches Ollama on the same machine through `http://host.docker.internal:11434`. With
Docker Desktop this works without changes. On Linux, Ollama must also listen on Docker's network:
set `OLLAMA_HOST` for the Ollama service, and block port 11434 from outside in the firewall, because
Ollama has no password. Set `PRISM_DOCKER_OLLAMA_URL` to use another machine. Changed code is sent
there without encryption unless the address starts with `https`.

Without a model, analyses still run and say that AI review is missing.

## HTTPS

Never open PRISM to a network without HTTPS. Keep the port on loopback and put a proxy in front of
it. With [Caddy](https://caddyserver.com), which gets certificates by itself, this is enough:

```
prism.example.com {
    reverse_proxy 127.0.0.1:5173
}
```

Then set `PRISM_PUBLIC_URL=https://prism.example.com`, so that cookies are sent only over HTTPS,
change the GitHub App's homepage and callback URL to the same address, and run the start command
again. The proxy must set `X-Forwarded-For`, as Caddy does. Without it, all visitors share one
request limit.

## Secrets

- `.env` holds every secret. Only the account that runs Docker should be able to read it.
- `PRISM_ENCRYPTION_KEY` protects the stored GitHub tokens. If it changes, every user has to sign in
  again. Keep a copy apart from the database backups: together they give access to the tokens.
- To replace the GitHub client secret, create a new one on GitHub, change `.env`, run the start
  command, and delete the old one on GitHub.

## Backup and restore

Backups contain encrypted tokens and quoted code, so store them safely. Run these in a shell that
passes files through unchanged, such as Bash. PowerShell's `>` can damage the file.

```
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > prism.dump
```

Restoring replaces the current data:

```
docker compose --profile app stop api worker
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < prism.dump
docker compose --profile app up -d --wait
```

## Limits

- Request limits are counted inside one API process. Do not run several copies of the API without
  adding a limit in the proxy.
- One worker runs one analysis at a time. More workers are safe:
  `docker compose --profile app up -d --scale worker=2`.
