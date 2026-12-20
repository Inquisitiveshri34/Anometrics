# Local setup: fresh clone to dashboard in three commands

Needs Docker (with Compose), Node 24 and [uv](https://docs.astral.sh/uv/) only if you also want to run tests; the dashboard itself needs Docker alone.

```bash
git clone https://github.com/Inquisitiveshri34/anometrics.git && cd anometrics
cp .env.example .env && sed -i.bak "s/^JWT_SIGNING_KEY=.*/JWT_SIGNING_KEY=$(openssl rand -hex 32)/; s/^DEMO_PASSWORD=.*/DEMO_PASSWORD=demo-password-123/" .env
make up && make migrate && make seed-demo
```

1. **Clone and configure.** The `.env` file is git-ignored; `.env.example` lists only names.
2. **Start the stack** (`make up`) and **create the tables** (`make migrate`): PostgreSQL, API, Angular dev server and Mailpit.
3. **Load demo data** (`make seed-demo`): the synthetic `synthetic_mini` dataset is replayed day by day, so the dashboard has alerts. `make seed-e2e` does the same and adds the extra test users.

Open <http://localhost:4200> and sign in as `sana@example.com` (both demo accounts) or `meera@example.com` (Décor Store only) with `demo-password-123` (local only). Emails go to Mailpit at <http://localhost:8025>. API docs: <http://localhost:8000/api/v1/docs>.

Stop with `make down` (the database volume is kept). Something not working? See [troubleshooting](../operations/troubleshooting.md).

## Developer checks

```bash
make bootstrap   # uv sync and npm ci
make lint        # ruff, mypy, import-linter, ESLint, Prettier
make test        # unit + integration + acceptance, with coverage gates
make e2e         # Playwright on Chromium, Firefox and WebKit (reseeds before each browser)
bash scripts/verify/all.sh   # the full release check
```
