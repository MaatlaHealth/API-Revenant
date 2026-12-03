"use client";

import Link from "next/link";
import type { FormEvent, ReactNode } from "react";
import { useEffect, useState } from "react";

import {
  API_URL,
  ApiError,
  clearToken,
  getToken,
  request,
  setToken,
  UNAUTHENTICATED_EVENT,
} from "@/lib/api";

import { Button, TextField } from "./ui";

// Everything behind this gate needs the admin token. The operator types it; it
// is kept in sessionStorage for this tab and is never part of the build.
export function TokenGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<"checking" | "locked" | "open">("checking");
  const [value, setValue] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setState(getToken() ? "open" : "locked");
    const lock = () => {
      setProblem("The backend no longer accepts that token. Enter it again.");
      setState("locked");
    };
    window.addEventListener(UNAUTHENTICATED_EVENT, lock);
    return () => window.removeEventListener(UNAUTHENTICATED_EVENT, lock);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      // Checked against the backend before it is kept.
      await request("GET", "/api/v1/projects", { query: { limit: 1 }, token: value.trim() });
      setToken(value.trim());
      setValue("");
      setState("open");
    } catch (caught: unknown) {
      const error = caught instanceof ApiError ? caught : null;
      if (error?.status === 401) setProblem("The backend rejected that token.");
      else setProblem(error?.message ?? "The token could not be checked.");
    } finally {
      setBusy(false);
    }
  }

  if (state === "checking") return null;
  if (state === "open") return <>{children}</>;
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <h1 className="text-xl font-semibold">Enter the admin token</h1>
      <p className="mt-2 text-muted">
        API Revenant has one operator. The token is the value of{" "}
        <span className="font-mono text-sm">REVENANT_ADMIN_TOKEN</span> on the backend at{" "}
        <span className="break-all font-mono text-sm">{API_URL}</span>. It stays in this browser
        tab and is removed when the tab closes.
      </p>
      <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
        <TextField
          label="Admin token"
          type="password"
          value={value}
          onChange={setValue}
          required
          autoComplete="off"
        />
        {problem ? (
          <p role="alert" className="text-sm text-bad">
            {problem}
          </p>
        ) : null}
        <div className="flex items-center gap-4">
          <Button type="submit" tone="primary" disabled={busy || !value.trim()}>
            {busy ? "Checking…" : "Open the workspace"}
          </Button>
          <Link href="/" className="text-sm text-muted hover:text-text">
            Back to the overview
          </Link>
        </div>
      </form>
    </main>
  );
}

export function SignOut() {
  return (
    <button
      type="button"
      className="text-sm text-muted hover:text-text"
      onClick={() => {
        clearToken();
        window.location.assign("/");
      }}
    >
      Forget token
    </button>
  );
}
