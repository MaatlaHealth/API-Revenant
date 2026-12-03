# Kiroween 2026 submission kit

Deadline: **Friday 4 December 2026, 2:00 PM Pacific** (Saturday 5 December, 00:00 GMT+2). Category: **Resurrection**.

This file is a working checklist and a set of drafts. Nothing in it is a claim about what has happened: the status column says what is true today, and the drafts have marked gaps that must be filled from real events before they are pasted anywhere.

## 1. What the rules require, and where this project stands

| Requirement | Status |
|---|---|
| Working application that **uses Kiro** | **Not met yet.** No work has been done inside Kiro (`docs/kiro-usage.md`). This is the one item that can disqualify the entry, and it is also a whole judging criterion. See section 2. |
| Built during 30 October to 4 December 2026 | Met. First commit 24 November 2026. |
| Public GitHub repository with all source and instructions | Met. |
| Open-source licence detected on the repository page | Met. GitHub reports MIT. |
| `/.kiro` at the repository root, not ignored | Met: specs, steering, three agents, one hooks file. Authored outside Kiro; not yet loaded by Kiro. |
| URL to the working app | **Not met.** Nothing is deployed. See section 3. |
| Text description | Draft in section 4. |
| Demo video, under three minutes, public on YouTube | **Not made.** Script in section 5. |
| Write-up on how Kiro was used | **Cannot be written until section 2 is done.** Outline in section 6. |
| Repository "About" description and website link | Empty. Add a one-line description and the Netlify URL after deploying. |

## 2. Kiro work to do, for real, before submitting

The honest position today is that Kiro has not been used. The fix is to use it, on work that is still open, and to record each session as it happens. The open tasks below were left undone on purpose so that they can be done in Kiro. Each one exercises a different Kiro feature the judges ask about.

Do them in this order; stop when time runs out. After each, add a row to the table in `docs/kiro-usage.md` (date, Kiro surface and version, task, what Kiro produced, what you changed by hand, commit hash) and commit.

| # | Kiro feature | What to do | Why it is worth showing |
|---|---|---|---|
| 1 | Steering and specs | Open the repository in Kiro. Confirm the seven steering files load and the `api-revenant` spec is recognised with its tasks. Fix whatever Kiro rejects (the three unverified format details are listed in `docs/kiro-usage.md`). | Turns "written to the documented format" into "loaded and used". Record exactly what needed changing. |
| 2 | Spec-driven development | From the spec's task list, run task **8.9** (Playwright journey over the real backend: load the demonstration, approve observed mappings, compile, verify, start the runtime). | A real spec task executed by Kiro against 166 acceptance criteria. Compare it in the write-up with how the earlier slices were built. |
| 3 | Property-based testing | Run the open part of task **6.14**: the randomised mutual-exclusion test for the instance lease (Hypothesis), and the tests that demonstrate the lease's documented limits. | The rules ask specifically whether PBT caught anything. Report truthfully whether it did. |
| 4 | Custom agents | Use the `verification-engineer` agent to write the frontend component test that `docs/testing-strategy.md` describes (the compatibility figure cannot render without both denominators). | Shows an agent with a narrow brief, and closes a documented gap. |
| 5 | Agent hooks | Enable `.kiro/hooks/quality-guards.json`, then make the edits in tasks 2 to 4 with it active. Note every time a hook fired and what it stopped. | The rules ask which workflows hooks automated. Only report firings that happened. |
| 6 | Spec task | Task **8.12**, remaining part: the lease test between two real processes on PostgreSQL. | Optional if time allows. |
| 7 | MCP or powers | Only if there is a genuine use, for example a browser MCP server driving the deployed app for the journey in task 2. | Do not add one for show. |

If something Kiro produces is wrong, keep that in the record. Judges are asked whether there was experimentation and a thoughtful strategy; an honest account of what was kept and what was rewritten is stronger than a clean one.

## 3. Deployment, in order

Budget about an hour. Full detail is in `docs/deployment.md`.

1. Render: **New → Blueprint**, pick the repository. Set `REVENANT_SECRET_KEY` (a Fernet key), `REVENANT_ADMIN_TOKEN` (long random string), `REVENANT_PUBLIC_HOSTS` (the `onrender.com` hostname). Leave `REVENANT_CORS_ORIGINS` until step 3.
2. Netlify: import the repository, set `NEXT_PUBLIC_API_URL` to the Render URL, deploy.
3. Back on Render: set `REVENANT_CORS_ORIGINS` to the Netlify URL and redeploy.
4. In the app: paste the admin token, **Load the demonstration**, then in Settings set the replacement URL to `https://<render-host>/demo/novapay`, store `NOVAPAY_TOKEN` (from the Render dashboard) as `replacement_credential`, and add a legacy client key.
5. Review, compile, verify, start the runtime. Run the unchanged client, `demo/legacy-client/gravepay_client.py`, with `GRAVEPAY_BASE_URL=https://<render-host>/runtime/gravepay-demo` and `GRAVEPAY_API_KEY` set to the legacy key you added.
6. Work through the checklist in `docs/deployment.md` and fill in the deployment record with the commit and date.

Known risks, none yet observed either way: a free Render instance calling its own public URL; cold starts of about a minute after idling (open the app a few minutes before recording, and say so in the judges' notes); the free database's limited lifetime.

For the Devpost form, which is private to judges: give the app URL and the admin token, and say that the first request after idling is slow.

## 4. Description (draft)

**API Revenant: bring a discontinued API back from the dead, and prove how alive it is.**

When a provider retires an API or ships a breaking version, every client that depended on it dies with it. The usual answer is to rewrite each client. API Revenant takes the other route: it rebuilds the dead API in front of its replacement, so the old clients keep working unchanged.

It works from what the dead API left behind: its specification, recorded requests and responses, and notes. From that evidence it

- reconstructs the legacy contract and compares it with the replacement's, marking every proposed mapping as observed, inferred or unknown, with the evidence behind it;
- asks a person to approve anything it could not observe, and never guesses silently;
- compiles the approved mappings into a declarative, versioned adapter. No code is generated or executed;
- runs that adapter as a compatibility runtime that answers on the legacy API's paths, or on its original hostname;
- verifies the result three ways (replaying recorded exchanges offline, checking responses against the legacy contract, and sending live and generated traffic to a declared test target) and reports two numbers that are always shown together with their denominators: how much of the tested behaviour matches, and how much of the known behaviour was tested at all.

That last point is the part we care most about. A resurrected API that claims 100 % compatibility is not credible. In the bundled demonstration, verification reports one real failure (the runtime's own `401` body differs from the recorded one) and lists the behaviours no evidence can settle, instead of hiding either.

The demonstration uses two fictional services, GravePay (discontinued) and NovaPay (its replacement). An original GravePay client fails against NovaPay directly and succeeds through the runtime, byte-for-byte unchanged.

Safety is built in: outbound requests go through an SSRF guard, legacy credentials are never forwarded upstream or written to traces, verification traffic that changes state needs an explicit permission, and the management API is not reachable on a legacy hostname.

Built with FastAPI, SQLAlchemy, HTTPX, Hypothesis, Next.js, TypeScript and Tailwind. Backend on Render, frontend on Netlify.

*Who it is for:* teams that depend on an API they do not control and cannot rewrite every consumer on the provider's schedule: internal platform teams, integrators, and anyone holding firmware or partner software that will never be updated.

## 5. Video script (under three minutes)

Record at 1080p with the app already warm. Speak plainly; no music is needed.

| Time | On screen | Say |
|---|---|---|
| 0:00 to 0:20 | Terminal: run the legacy client against NovaPay. It fails. | "This client was written for GravePay. GravePay is gone. Pointed at the replacement, it fails. The usual fix is to rewrite the client. We bring the API back instead." |
| 0:20 to 0:45 | Evidence vault: the five imported files, endpoints and fixtures. | "API Revenant starts from what the dead API left behind: its specification and recorded traffic." |
| 0:45 to 1:20 | Comparison and review: side-by-side contracts; Observed, Inferred and Unknown marks; approve the observed mappings; open one gap. | "It reconstructs the contract and proposes mappings. Each one says whether it was observed in evidence or inferred, and nothing inferred is used until a person approves it. What the evidence cannot settle is listed as a gap, not guessed." |
| 1:20 to 1:35 | Adapter: compile; show the document and a dry run. | "Approved mappings compile into a declarative adapter. No generated code runs." |
| 1:35 to 2:15 | Verification: the permission switches and matrix, the plan, then the report with both figures, the denominators and the failing check's diff. | "Verification shows two numbers together: how much tested behaviour matches, and how much was tested at all. Here it found a real difference and says so." |
| 2:15 to 2:45 | Runtime: start it. Terminal: the same client, now against the runtime, succeeds. Back to the stored events and one trace. | "Start the runtime, and the same client, unchanged, works. Every request is traced, with credentials removed." |
| 2:45 to 2:58 | Kiro: the spec, steering and a recorded session. | One sentence on how Kiro was used, taken from `docs/kiro-usage.md`. |

## 6. Kiro write-up (outline; fill from `docs/kiro-usage.md` only)

State both halves plainly, because the repository already does:

1. **What was prepared for Kiro.** The spec (12 requirements, 166 acceptance criteria in EARS form, design, eight slices of tasks), seven steering files, three custom agents and a hooks file. These were authored outside Kiro. Say so.
2. **What Kiro did.** One short paragraph per recorded session: the feature used, the task, what Kiro produced, what was kept and what was changed, with the commit.
3. **Spec-driven versus not.** What the spec made possible: every task traces to acceptance criteria, `tools/check_spec.py` fails CI on a dangling or uncovered criterion, and each slice ended runnable.
4. **Steering.** Which rule mattered most in practice (candidates: "never report an unpersisted trace as persisted", "both metrics always together", "no fake data on any screen"), and one example of it changing an outcome.
5. **Hooks, agents, PBT, MCP.** Only what was actually run, including anything that did not help.

## 7. Bonus prizes worth a few minutes each

- **Bonus Blog Prize:** a public post on a third-party platform, written during the submission period, that says it is part of Kiroween 2026. Sections 4 and 6 are most of it.
- **Social Blitz:** one post that begins with `#KiroweenHackathon26` and says what Kiro changed about how you work. It has to be your own view.
- **Best Startup Project:** only if you are a founder of the startup; needs your LinkedIn profile and the startup's website.
- **Best Demo:** automatic.
