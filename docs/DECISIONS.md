# Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | GitHub App instead of an OAuth app | OAuth's `repo` scope is broad; an App can have read-only PR and contents access |
| 2 | PostgreSQL as the job queue, no Redis | Enough at this scale, and one less service |
| 3 | Ruff's security rules instead of Bandit | Covers most of the same checks |
| 4 | Our own Semgrep rules | Semgrep's own rules cannot be redistributed or offered as a service |
| 5 | ESLint postponed | A repository's ESLint config is executable code |
| 6 | API and worker share one codebase, no microservices | Simpler to build, test and deploy |
| 7 | `asyncpg` as the database driver | psycopg's async mode does not work with Windows' default event loop |
| 8 | TypeScript 6 | `typescript-eslint` does not support TypeScript 7 yet |
| 9 | Project folder is `D:\prism` | Spaces and parentheses in paths can break Windows scripts and Docker mounts |
| 10 | Fetch repositories and pull requests live, without storing them | GitHub stays the authority on access, and no private data is kept before an analysis needs it. M3 adds the tables |
| 11 | MIT licence | Chosen by the owner |
| 12 | An analysis has no status of its own; it uses its job's | Two copies could disagree, for example after a worker dies |
| 13 | Ruff gets code through stdin and ignores `noqa` | Nothing is written to disk, and the code under review cannot hide findings |
| 14 | The model thinks before it answers, and there is no second pass | On the test set, thinking found more and gave fewer false alarms. Asking the model to confirm each claim more than doubled the time and removed real bugs too. See `EVALUATION.md` |
| 15 | An AI finding stores the file's text, not the model's quote | The quote only proves that the model looked at the right lines |
| 16 | Semgrep's rules are few and strict | A false alarm costs more trust than a missed problem, and the model covers the rest |
| 17 | Request limits are kept in memory | PRISM runs one API process. Several would need a shared store |
| 18 | Browser tests use a simulated GitHub in the API process | The real one needs an account and secrets, which tests must not have |
