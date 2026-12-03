# Frontend

The API Revenant interface: Next.js (app router), TypeScript, Tailwind CSS. Design rules are in `.kiro/steering/frontend.md`.

Every screen shows what the backend returns. There is no sample data in this directory: the demonstration project is created by the backend and labelled "Demo data".

```
src/app/                    landing page, projects, and one workspace per project
src/app/projects/[id]/      overview, evidence, review, adapter, verification, runtime, settings
src/components/             shared parts, the review tables, the verification report
src/lib/                    typed API client, response types, formatting, data hooks
```

Run it: see `docs/local-development.md`. Commands: `npm run dev`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

Two rules worth knowing before changing anything:

- The admin token is typed by the operator and kept in the tab's session storage. The only value built into the bundle is `NEXT_PUBLIC_API_URL`; CI fails if another `NEXT_PUBLIC_` variable appears.
- Compatibility and coverage are always rendered together, each with its denominators, from one run summary. Do not add a place that shows one figure alone.

Not written: component tests and the Playwright journey (task 8.9).
