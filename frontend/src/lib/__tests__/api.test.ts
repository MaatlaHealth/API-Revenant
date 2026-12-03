import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, buildUrl, errorFrom, request } from "../api";

function fakeWindow() {
  const store = new Map<string, string>();
  const events: string[] = [];
  vi.stubGlobal("window", {
    sessionStorage: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
      removeItem: (key: string) => void store.delete(key),
    },
    dispatchEvent: (event: Event) => {
      events.push(event.type);
      return true;
    },
  });
  return { store, events };
}

afterEach(() => vi.unstubAllGlobals());

describe("buildUrl", () => {
  it("leaves out empty filters and encodes the rest", () => {
    expect(buildUrl("/api/v1/x", { status: "", limit: 5, kind: null, q: "a b" })).toBe(
      "http://localhost:8000/api/v1/x?limit=5&q=a+b",
    );
  });
});

describe("errorFrom", () => {
  it("reads the backend's error envelope", async () => {
    const response = new Response(
      JSON.stringify({ error: { code: "stale", message: "Reconstruct again.", details: [1] } }),
      { status: 409 },
    );
    const error = await errorFrom(response);
    expect(error).toMatchObject({ status: 409, code: "stale", message: "Reconstruct again." });
    expect(error.details).toEqual([1]);
  });

  it("falls back to the status when the body is not JSON", async () => {
    const error = await errorFrom(new Response("<html>", { status: 502 }));
    expect(error.code).toBe("http_502");
  });
});

describe("request", () => {
  it("sends the stored token as a bearer credential", async () => {
    const { store } = fakeWindow();
    store.set("revenant.adminToken", "test-token");
    const seen: RequestInit[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        seen.push(init);
        return new Response(JSON.stringify({ ok: true }));
      }),
    );
    await expect(request("GET", "/api/v1/projects")).resolves.toEqual({ ok: true });
    expect((seen[0]?.headers as Record<string, string>).Authorization).toBe("Bearer test-token");
  });

  it("names the unreachable state when the network call fails", async () => {
    fakeWindow();
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("failed"))));
    const error = await request("GET", "/api/v1/projects").catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).unreachable).toBe(true);
  });

  it("forgets the token and announces it when the backend answers 401", async () => {
    const { store, events } = fakeWindow();
    store.set("revenant.adminToken", "old");
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ error: { code: "unauthenticated", message: "No." } }), {
            status: 401,
          }),
      ),
    );
    await expect(request("GET", "/api/v1/projects")).rejects.toMatchObject({ status: 401 });
    expect(store.has("revenant.adminToken")).toBe(false);
    expect(events).toEqual(["revenant:unauthenticated"]);
  });

  it("returns nothing for 204", async () => {
    fakeWindow();
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    await expect(request("DELETE", "/api/v1/projects/x")).resolves.toBeUndefined();
  });
});
