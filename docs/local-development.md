# Local Development

> Status: the backend, the demonstration and the frontend sections are runnable today. The Docker commands are written but have never been run.

## Prerequisites

- Python 3.12+
- Node.js 20+ and npm
- Git
- Optional: Docker Desktop (required only for the hostname-routed demonstration)

No PostgreSQL installation is needed locally; SQLite is used by default.

## Configuration

```powershell
Copy-Item .env.example .env
```

Generate the two required values and paste them into `.env`:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

`.env` is ignored by Git. Never commit it.

## Backend

Slices 1 to 7 are implemented: the backend starts, checks its configuration, serves `/healthz` and `/readyz`, authenticates the management API, stores credentials, manages projects, imports evidence, runs reconstruction, records mapping review, compiles adapters, dry-runs them, serves them as a compatibility runtime and verifies them against the evidence. SQLite is used locally; no PostgreSQL installation is needed.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock.txt
pip install --no-deps -e .
alembic upgrade head
uvicorn revenant.main:app --reload --port 8000 --no-access-log
```

- Liveness: http://localhost:8000/healthz
- Readiness: http://localhost:8000/readyz (reports `not_ready` until `alembic upgrade head` has been run)
- API documentation: http://localhost:8000/api/v1/docs (projects, evidence, reconstruction, mappings, adapters, runtime, verification and credentials)

Checks:

```powershell
ruff check .
mypy
pytest
python tests/mutation/outbound_mutation_check.py
python tests/mutation/foundation_mutation_check.py
python tests/mutation/evidence_mutation_check.py
python tests/mutation/reconstruction_mutation_check.py
python tests/mutation/adapter_mutation_check.py
python tests/mutation/runtime_mutation_check.py
python tests/mutation/verification_mutation_check.py
```

The demonstration, from the repository root: `python demo/run_demo.py`.

Tests create a fresh SQLite database per test from the real migrations. To run them against PostgreSQL instead, set `TEST_DATABASE_URL`; the database it names is emptied for every test, so never point it at one you care about.

Rotating the master key: set `REVENANT_SECRET_KEY` to the new key and `REVENANT_SECRET_KEY_PREVIOUS` to the old one, then run `python -m revenant.maintenance rotate-master-key`.

## Frontend

The quickest way to see the interface with data in it is the stack runner. From the repository root it starts the NovaPay simulator (port 8101) and the backend (port 8000) with a temporary database, and with `--seed` it also prepares the demonstration project and runs the legacy client once, so every screen has something real to show:

```powershell
python demo/run_stack.py --seed
```

It prints the admin token it is using (set `REVENANT_ADMIN_TOKEN` first to choose your own). Leave it running, and in a second terminal:

```powershell
cd frontend
```

```powershell
npm ci
```

```powershell
npm run dev
```

Open http://localhost:3000 and paste the admin token when asked. The token is kept in the browser tab's session storage and is never part of the build. The backend address comes from `NEXT_PUBLIC_API_URL` (`frontend/.env.example`), default `http://localhost:8000`.

Checks, from `frontend`: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

## Demonstration (Stage 3)

Without Docker — runs the NovaPay simulator, the backend and the unchanged legacy client on localhost:

```powershell
python demo/run_demo.py
```

With Docker — demonstrates the original hostname being preserved:

```powershell
docker compose --profile before run --rm legacy-client-before
```

```powershell
docker compose --profile after run --rm legacy-client-after
```

## Database

- Local database file: `backend/revenant.db` (ignored by Git). Delete it to reset.
- New migration: `alembic revision --autogenerate -m "message"`, then review the generated file by hand. Migrations must run on both SQLite and PostgreSQL.

## Troubleshooting

| Symptom | Cause |
|---|---|
| Backend refuses to start: "example secret" | `.env` still contains placeholder values |
| `unsafe_url` when setting a localhost replacement URL | Set `REVENANT_ALLOW_PRIVATE_UPSTREAMS=true` for local work only |
| Frontend shows "Backend unreachable" | Backend not running, or `NEXT_PUBLIC_API_URL` wrong, or origin missing from `REVENANT_CORS_ORIGINS` |
