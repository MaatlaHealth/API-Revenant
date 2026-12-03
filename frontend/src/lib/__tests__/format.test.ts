import { describe, expect, it } from "vitest";

import {
  canBeReadOnly,
  compatibilityBasis,
  coverageBasis,
  DASH,
  percent,
  stateRows,
  statesSum,
  trafficAllowed,
} from "../format";
import type { Compatibility, Effect, StateCounts } from "../types";

describe("percent", () => {
  it("shows an undefined metric as a dash, never as 0 % or 100 %", () => {
    expect(percent(null)).toBe(DASH);
    expect(percent(undefined)).toBe(DASH);
    expect(percent(Number.NaN)).toBe(DASH);
  });

  it("rounds to one decimal", () => {
    expect(percent(15 / 27)).toBe("55.6 %");
    expect(percent(0)).toBe("0.0 %");
    expect(percent(1)).toBe("100.0 %");
  });

  it("never rounds an incomplete result up to 100 % or a non-zero one down to 0 %", () => {
    expect(percent(0.99996)).toBe("99.9 %");
    expect(percent(0.00001)).toBe("0.1 %");
  });
});

describe("metric denominators", () => {
  const metric: Compatibility = {
    value: 1,
    value_excluding_evidence_overlap: null,
    behaviours_tested: 8,
    behaviours_total: 27,
    tested_share: 8 / 27,
    checks_executed: 30,
    checks_planned_executable: 52,
    checks_unresolved: 0,
    low_tested_share: true,
  };

  it("names both denominators of behavioural compatibility", () => {
    expect(compatibilityBasis(metric)).toBe(
      "based on 8 of 27 behaviours; 30 of 52 planned checks executed",
    );
  });

  it("names the denominator of evidence coverage", () => {
    expect(coverageBasis({ value: 15 / 27, numerator: 15, denominator: 27 })).toBe(
      "15 of 27 behaviours",
    );
  });
});

describe("behaviour states", () => {
  const states: StateCounts = {
    verified: { total: 8, fully: 0, partially: 8 },
    failed: 0,
    not_executed: { total: 7, skipped: 7, error: 0 },
    unresolved: 11,
    not_assessed: 1,
    total: 27,
  };

  it("lists all five states and they sum to the inventory", () => {
    expect(stateRows(states).map((row) => row.key)).toEqual([
      "verified",
      "failed",
      "not_executed",
      "unresolved",
      "not_assessed",
    ]);
    expect(statesSum(states)).toBe(states.total);
  });

  it("splits verified into fully and partially", () => {
    expect(stateRows(states)[0]?.note).toBe("0 fully, 8 partially");
  });
});

describe("operation effects", () => {
  it("offers read-only only when both methods are safe", () => {
    expect(canBeReadOnly("GET", "GET")).toBe(true);
    expect(canBeReadOnly("get", "HEAD")).toBe(true);
    expect(canBeReadOnly("GET", null)).toBe(true);
    expect(canBeReadOnly("POST", "GET")).toBe(false);
    expect(canBeReadOnly("GET", "DELETE")).toBe(false);
    expect(canBeReadOnly("PUT", "PATCH")).toBe(false);
  });
});

describe("the permission matrix", () => {
  const sources = ["recorded", "generated"] as const;
  const effects: Effect[] = ["read_only", "state_changing", "unknown"];
  const flags = [false, true];

  it("matches the documented matrix for every combination", () => {
    for (const replay of flags) {
      for (const generated of flags) {
        for (const stateChanging of flags) {
          const permissions = {
            allow_replay_traffic: replay,
            allow_generated_traffic: generated,
            allow_state_changing_traffic: stateChanging,
          };
          for (const source of sources) {
            for (const effect of effects) {
              const sourceOn = source === "recorded" ? replay : generated;
              const expected = sourceOn && (effect === "read_only" || stateChanging);
              expect(trafficAllowed(source, effect, permissions, true)).toBe(expected);
              expect(trafficAllowed(source, effect, permissions, false)).toBe(false);
            }
          }
        }
      }
    }
  });

  it("sends nothing with the state-changing switch alone", () => {
    const only = {
      allow_replay_traffic: false,
      allow_generated_traffic: false,
      allow_state_changing_traffic: true,
    };
    for (const source of sources) {
      for (const effect of effects) {
        expect(trafficAllowed(source, effect, only, true)).toBe(false);
      }
    }
  });
});
