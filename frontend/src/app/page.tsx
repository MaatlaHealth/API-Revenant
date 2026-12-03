"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { API_URL } from "@/lib/api";

type Backend = "checking" | "ready" | "not_ready" | "unreachable";

const STEPS: [string, string][] = [
  [
    "Collect the evidence",
    "Import what the old API left behind: its specification, the replacement's specification, " +
      "and recorded requests and responses.",
  ],
  [
    "Reconstruct the contract",
    "A rule-based engine pairs endpoints and proposes field, status, error, pagination and " +
      "authentication mappings. Each one cites the evidence it rests on.",
  ],
  [
    "Review what was inferred",
    "Mappings read directly from evidence are marked Observed. Anything deduced is marked " +
      "Inferred and is not used until a person approves it. What no evidence settles stays " +
      "Unknown.",
  ],
  [
    "Compile a declarative adapter",
    "Approved mappings become a versioned document of transformation rules. No code is " +
      "generated and none is executed.",
  ],
  [
    "Verify against the evidence",
    "Offline replay, contract checks and, if you allow it, live traffic to a test target. " +
      "Checks without an oracle are reported as unresolved, not as passes.",
  ],
  [
    "Serve the old API again",
    "The runtime accepts the legacy requests, translates them, calls the replacement, and " +
      "answers in the legacy shape. The client does not change.",
  ],
];

export default function Landing() {
  const [backend, setBackend] = useState<Backend>("checking");

  useEffect(() => {
    let cancelled = false;
    fetch(`${API_URL}/readyz`, { cache: "no-store" })
      .then((response) => {
        if (!cancelled) setBackend(response.ok ? "ready" : "not_ready");
      })
      .catch(() => {
        if (!cancelled) setBackend("unreachable");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const status = {
    checking: "Checking the backend…",
    ready: "Backend ready",
    not_ready: "Backend running, not ready",
    unreachable: "Backend unreachable",
  }[backend];

  return (
    <main className="mx-auto max-w-5xl px-4 pb-24 pt-10 sm:px-8">
      <nav aria-label="Site" className="flex items-center justify-between">
        <span className="font-semibold">API Revenant</span>
        <Link href="/projects" className="text-sm text-accent hover:underline">
          Open the workspace
        </Link>
      </nav>

      <header className="mt-20 max-w-3xl sm:mt-28">
        <h1 className="text-2xl font-semibold sm:text-3xl">
          The API was switched off. Its clients still call it.
        </h1>
        <p className="mt-6 max-w-2xl text-lg text-muted">
          API Revenant rebuilds a discontinued API&apos;s behaviour from the evidence it left
          behind, and answers the old requests by translating them to its replacement. The
          client keeps its code, its hostname and its credentials.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-4">
          <Link
            href="/projects"
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:brightness-110"
          >
            Open the workspace
          </Link>
          <span role="status" className="text-sm text-muted">
            {status} <span className="font-mono text-xs">{API_URL}</span>
          </span>
        </div>
      </header>

      <section aria-labelledby="exchange" className="mt-20">
        <h2 id="exchange" className="text-lg font-medium">
          One request, as the runtime handles it
        </h2>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          A request the runtime traced in the bundled demonstration, shortened. GravePay and
          NovaPay are fictional services made for it.
        </p>
        <div className="mt-5 grid gap-px overflow-hidden rounded border border-line bg-line md:grid-cols-2">
          <pre className="overflow-x-auto bg-surface-1 p-4 font-mono text-xs leading-6">
            {`The unchanged client sends, to GravePay

POST /v1/charges
X-API-Key: (the legacy key)

{ "customer": "C210",
  "amount": 500,
  "currency": "XXX" }

and receives  400
{ "error": {
    "code": "invalid_currency",
    "message": "Currency XXX is not supported." } }`}
          </pre>
          <pre className="overflow-x-auto bg-surface-1 p-4 font-mono text-xs leading-6">
            {`The runtime sends, to NovaPay

POST /payments
Authorization: Bearer (the replacement credential)

{ "customer_id": "C210",
  "transaction": {
    "currency_code": "XXX", "value": 500 } }

and receives  422
{ "code": "CURRENCY_NOT_SUPPORTED",
  "title": "Currency not supported",
  "detail": "Currency XXX is not supported." }`}
          </pre>
        </div>
        <p className="mt-3 max-w-2xl text-sm text-muted">
          The legacy key is checked and then dropped; it never reaches the replacement. Every
          moved field, mapped status and translated error is a rule you approved, and each
          request can be traced rule by rule.
        </p>
      </section>

      <section aria-labelledby="how" className="mt-20">
        <h2 id="how" className="text-lg font-medium">
          How a project moves
        </h2>
        <ol className="mt-5 grid gap-x-10 gap-y-6 sm:grid-cols-2">
          {STEPS.map(([title, text], index) => (
            <li key={title} className="flex gap-4">
              <span aria-hidden="true" className="font-mono text-sm text-accent">
                {index + 1}
              </span>
              <div>
                <h3 className="font-medium">{title}</h3>
                <p className="mt-1 text-sm text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="limits" className="mt-20 max-w-2xl">
        <h2 id="limits" className="text-lg font-medium">
          What it does not claim
        </h2>
        <p className="mt-2 text-muted">
          Verification reports tested behavioural compatibility, not guaranteed equivalence. A
          result always comes with how many behaviours were tested, how many could not be, and
          why. Behaviour that no evidence describes cannot be reconstructed, and the product
          says so instead of guessing.
        </p>
      </section>
    </main>
  );
}
