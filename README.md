# API Revenant

**The dead shouldn't break the living.**

API Revenant reconstructs a discontinued or breaking API from the evidence it left behind, compiles a declarative compatibility adapter for the service that replaced it, runs that adapter as a proxy so existing clients keep working without a code change, and verifies how much of the old behaviour really came back.

It reconstructs *observable interface behaviour*. It does not recover hidden source code or undocumented business logic. Every reconstructed behaviour is classified as **observed**, **inferred** or **unknown**, and linked to the evidence behind it.

## Status: built and tested locally; not deployed

**The whole workflow runs in the browser against the real backend on a local machine. Nothing has been deployed.** All eight slices have code. The interface (Next.js) covers evidence, comparison and review, the adapter, verification, the runtime and settings, and shows only what the backend returns. Still open: deployment to Render and Netlify and its record (needs the owner's accounts), real Kiro sessions, a lease test between two real processes on PostgreSQL, part of the runtime test tables (task 6.14), and a browser-automation journey. The Docker files have never been built.

| Area | State |
|---|---|
| Architecture, requirements, data model, API contracts, security and testing design | **Written and reviewed** (`docs/`, `.kiro/specs/`) |
| Backend foundation: configuration with production start-up checks, structured request logging without query strings, `/healthz` and `/readyz` | **Implemented and tested** (`backend/revenant`) |
| SSRF-safe outbound HTTP client (resolve at connect, validate every address, connect by IP, hostname-based TLS, no redirects, no environment proxies) | **Implemented and tested** (`backend/revenant/security/outbound.py`), with a mutation check |
| Outbound transport feasibility spike | **Kept as the reference** the application tests are generated from (`spikes/outbound_transport`) |
| CI: lint, type check, tests, mutation checks, server smoke test, specification consistency | **Running** on Linux and Windows (`.github/workflows/ci.yml`) |
| Database layer and first migration (projects, credentials, audit log), verified on SQLite and PostgreSQL | **Implemented and tested** (`backend/revenant/db`, `backend/alembic`) |
| Management API foundation: admin-token authentication, CORS allowlist, common error envelope, single-worker start-up check | **Implemented and tested** |
| Credential storage: legacy-client keys as keyed hashes, replacement credentials encrypted and versioned with rotation and rollback, audit records, log redaction | **Implemented and tested** (`backend/revenant/security`), with a mutation check |
| Projects API: create, list, update, delete, workflow status, activity; replacement URL checked by the outbound guard | **Implemented and tested** |
| Evidence Vault: upload validation, OpenAPI 3.x and Swagger 2.0 parsing, fixture and paired-recording import with credential redaction, provenance for every fact, missing-evidence report, evidence versioning with soft delete | **Implemented and tested** (`backend/revenant/evidence`), with a mutation check |
| Demonstration evidence: GravePay and NovaPay specifications, ten recorded GravePay exchanges and ten paired NovaPay recordings | **Written** (`demo/gravepay`, `demo/novapay`); fictional services, sample data |
| Reconstruction: endpoint pairing, mapping proposals with rule, confidence and evidence, gap detection, legacy-only invariants, behaviour inventory, staleness by evidence fingerprint | **Implemented and tested** (`backend/revenant/reconstruction`), deterministic and rule-based, with a mutation check |
| Mapping review: approve, reject, edit (validated against the rule models), bulk approval of observed mappings only, operation-effect declarations, invariant, gap and scope review, all audited | **Implemented and tested** |
| Transformation engine: a fixed interpreter for eight rule operations, conditions, pagination by computed cursor and error rules; no expressions and no generated code | **Implemented and tested** (`backend/revenant/transform`), with property tests and a mutation check |
| Adapter compilation: approved mappings only, static validation, required-field coverage per route, immutable numbered versions, dry run that sends nothing | **Implemented and tested** (`backend/revenant/adapter`) |
| Compatibility runtime: host dispatch with strict normalisation, path and host entry, legacy-key verification separate from the replacement credential, query-parameter credential removal, one total request lifetime, upstream error mapping, start-up recovery on the pinned adapter version | **Implemented and tested** (`backend/revenant/runtime`), with a mutation check |
| Instance lease: one database row, atomic acquisition, renewal thread, grace and stop deadlines, handover, handover deadline | **Implemented and tested**, including a handover between two live instances. Designed to prevent two processes serving at once under the assumptions in `docs/architecture.md` §4.5; not an unconditional guarantee |
| Trace pipeline: bounded queue, size cap, batched writer with bounded retry, loss counters and loss events, drain on shutdown | **Implemented and tested** |
| Verification: offline fixture replay, contract checks against the legacy specification with a third-party validator, live replay and generated checks through the runtime to a declared test target, three traffic permissions (all off by default) enforced by a planner and again by a dispatcher, five behaviour states, behavioural compatibility and evidence coverage with every denominator, immutable runs | **Implemented and tested** (`backend/revenant/verification`), with a mutation check. Tested against the fictional simulator only |
| Demonstration services: NovaPay simulator (imports no API Revenant code), the unchanged GravePay client with a recorded checksum, `demo/run_demo.py` | **Implemented and tested.** Fictional services, sample data |
| Frontend: landing page, projects, and a workspace per project (evidence, review, adapter, verification, runtime, settings) | **Implemented** (`frontend/`). Lint, type check, 17 unit tests of the formatting and API-client code, and a production build run in CI. Walked through by hand in a browser against the real backend; there are no component tests and no automated browser journey |
| Hosted demonstration: the fictional simulator served by the backend at `/demo/novapay` when `REVENANT_ENABLE_DEMO_SIMULATOR=true` | **Implemented and tested locally**, including the unchanged client running through a backend that uses its own simulator. Not tried on Render |
| Docker Compose demonstration | **Written, never built or run** (Docker is not installed on the development machine). The same demonstration runs without Docker and is exercised by the tests |
| Deployment (Render, Netlify) | **Configuration drafted, never deployed** |
| Kiro project files (`.kiro/`) | **Authored outside Kiro and not yet loaded in it** |

The backend currently does nothing useful to an end user: it starts, validates its configuration, answers two health endpoints, manages projects and their credentials, and imports evidence: it parses the legacy and replacement specifications and recorded exchanges, records where every extracted fact came from, and reports what the evidence does not establish. It then compares the two contracts, proposes mappings (each with the rule that produced it, a confidence and its evidence), records what cannot be established as gaps, and lets a person approve, reject or edit each proposal. Approved mappings compile into a versioned Adapter Document, and a dry run shows the replacement request a legacy request would become, without sending it. Started as a runtime, the adapter serves the legacy interface: it verifies the legacy client's key, translates the request, calls the replacement with its own credential, and translates the response. A verification run then tests the adapter against the evidence and reports two separate figures, tested behavioural compatibility and evidence coverage, each with its denominators, together with what is unresolved and what was not assessed. There is no user interface. Everything under the next heading describes the **planned** product.

## How it is designed to work (planned)

1. **Evidence Vault** — import the legacy specification, the replacement specification and historical request/response fixtures. Every extracted fact records its source.
2. **Reconstruction** — deterministic comparison of the two contracts produces proposed mappings with evidence and a confidence class, plus a list of gaps.
3. **Review** — a human approves, rejects or corrects each mapping.
4. **Adapter** — approved mappings compile into a declarative, versioned Adapter Document. No generated code is executed.
5. **Runtime** — the adapter runs as a proxy mounted inside the backend, exposing the legacy interface in front of the replacement API.
6. **Verification** — three layers (offline fixture replay, independent contract and property tests, live runtime integration) produce two metrics computed from executed checks: tested behavioural compatibility and evidence coverage. Everything that evidence does not establish stays listed as unresolved.

## Planned demonstration

A fictional discontinued payment API (**GravePay**) and a fictional replacement (**NovaPay**). An original GravePay client is intended to fail against NovaPay directly and succeed through the API Revenant runtime, with identical source code. These are demonstration services, not real payment providers. So far the evidence exists (specifications and recorded exchanges, which the Evidence Vault imports) and reconstruction runs on it: 55 proposed mappings (47 observed, 8 inferred), 11 gaps and a 27-behaviour inventory. With the observed mappings and four inferred ones approved, five of the six operations compile into an adapter, and every recorded GravePay request transforms into exactly the recorded NovaPay request (and every recorded NovaPay response into the recorded GravePay response) in tests. The sixth operation, the events list, has no recorded exchange and is left out. The simulator, the client and the runtime now exist: `demo/run_demo.py` shows the unchanged client failing against NovaPay directly and succeeding through the runtime, and the test suite runs it.

**What verification says about the demonstration.** With every traffic permission granted on the simulator, one behaviour fails and the rest of the tested behaviours pass: a request with no credentials gets `401` from the runtime, as GravePay answered, but with the runtime's own error body instead of the GravePay error body recorded in the fixture. This is a real difference and it is reported as a failure, not hidden. Of the 27 behaviours in the inventory, the ones that no evidence establishes (for example the documented `429` response) are reported as unresolved and lower evidence coverage.

## What can be run today

The backend (projects, credential storage, evidence import, reconstruction and mapping review) and its tests, from the `backend` directory:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt
.venv\Scripts\python -m pip install --no-deps -e .
.venv\Scripts\python -m pytest
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn revenant.main:app --port 8000 --workers 1 --no-access-log
```

Then open `http://localhost:8000/healthz`. On Linux or macOS use `.venv/bin/python`.

The mutation checks, which weaken one security control at a time and confirm the tests notice (they temporarily rewrite and then restore source files):

```
.venv\Scripts\python tests/mutation/outbound_mutation_check.py
.venv\Scripts\python tests/mutation/foundation_mutation_check.py
.venv\Scripts\python tests/mutation/evidence_mutation_check.py
.venv\Scripts\python tests/mutation/reconstruction_mutation_check.py
.venv\Scripts\python tests/mutation/adapter_mutation_check.py
.venv\Scripts\python tests/mutation/runtime_mutation_check.py
.venv\Scripts\python tests/mutation/verification_mutation_check.py
```

The demonstration, as real processes on local ports (the simulator, the backend and the unchanged client), from the repository root:

```powershell
backend\.venv\Scripts\python demo\run_demo.py
```

The specification consistency checks, from the repository root:

```
python -m pip install pyyaml
python tools/check_spec.py
python tools/sync_outbound_tests.py --check
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request, on Linux and Windows:

- the backend: lint, type check, tests (including Hypothesis property tests and tests that start real local servers) and a migrate-and-start smoke test, from pinned dependency versions;
- seven mutation checks, each as its own job;
- the backend tests again on a PostgreSQL service, plus migrations run from the command line as deployment does;
- the outbound-transport spike suite and its mutation check;
- the specification and configuration consistency check, including that the application's transport tests are identical to the spike's.

The transport was accepted as an application dependency only after the spike passed on Linux. Results are on the repository's Actions tab; this file does not assert a result.

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Components, runtime design, recovery, concurrency, verification, scoring, decisions |
| [docs/transformation-language.md](docs/transformation-language.md) | The constrained adapter language |
| [docs/data-model.md](docs/data-model.md) | Tables, relationships, constraints |
| [docs/api-contracts.md](docs/api-contracts.md) | Management API and runtime data plane |
| [docs/security.md](docs/security.md) | Threat model and controls |
| [docs/testing-strategy.md](docs/testing-strategy.md) | Verification layers and the project's own test plan |
| [docs/demo-environment.md](docs/demo-environment.md) | GravePay → NovaPay demonstration design |
| [docs/local-development.md](docs/local-development.md) | Running the backend, the demonstration and the frontend locally |
| [docs/deployment.md](docs/deployment.md) | Render and Netlify configuration, deployment record (empty) |
| [docs/kiro-usage.md](docs/kiro-usage.md) | What was generated for Kiro vs. what was done in Kiro |
| [docs/submission.md](docs/submission.md) | Kiroween 2026 checklist: what the rules require, what is still missing, drafts |

The design documents were written before the code. The status table above, and the notes inside each document, say where the implementation differs.

## Kiro

The `.kiro/` directory contains the project spec (`specs/api-revenant`), steering documents, three custom agents and a hooks file. They were written to Kiro's documented formats but **authored outside Kiro and not yet loaded in it**; `docs/kiro-usage.md` records that distinction and is where real Kiro sessions are to be logged. No Kiro usage is claimed.

## Stack

FastAPI · Pydantic · SQLAlchemy · Alembic · HTTPX on httpcore · Hypothesis · Next.js · TypeScript · Tailwind CSS · SQLite (local) · PostgreSQL (production) · Render · Netlify

## Implementation plan

Development proceeds in vertical slices, each ending in something that runs and is tested (`.kiro/specs/api-revenant/tasks.md`).

| Slice | Scope | Status |
|---|---|---|
| — | Architecture, specifications, transport spike, CI definition | Done |
| 1 | Linux CI and transport integration | Implemented |
| 2 | Backend foundation and database migrations | Implemented |
| 3 | Project creation and evidence import | Implemented |
| 4 | Reconstruction and mapping approval | Implemented |
| 5 | Adapter compilation | Implemented |
| 6 | Runtime and unchanged-client demonstration | Implemented (Docker files untested) |
| 7 | Independent verification | Implemented |
| 8 | Frontend and final polish | Frontend and deployment configuration implemented; **not deployed**; tasks 8.9, 8.12 (part), 8.13 and 8.14 open |

## Security

The design treats imported specifications and fixtures as untrusted data, never follows redirects on outbound calls, and keeps credentials out of logs and traces; see [docs/security.md](docs/security.md). The fictional demonstration credentials in `.env.example` (`legacy-demo-key`, `replacement-demo-token`) are placeholders for a simulator that does not exist yet. No real credentials are stored in this repository.

## Licence

[MIT](LICENSE) © 2026 Maatla Health
