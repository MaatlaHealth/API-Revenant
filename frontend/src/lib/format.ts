// Formatting shared by every screen. Nothing here invents a value: an undefined
// metric is a dash, never 0 % or 100 %.

import type { Compatibility, Coverage, Effect, StateCounts } from "./types";

export const DASH = "—";

export function percent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH;
  let shown = Math.round(value * 1000) / 10;
  // Rounding never turns "almost all" into 100 % or "almost none" into 0 %.
  if (shown >= 100 && value < 1) shown = 99.9;
  if (shown <= 0 && value > 0) shown = 0.1;
  return `${shown.toFixed(1)} %`;
}

export function compatibilityBasis(metric: Compatibility): string {
  return (
    `based on ${metric.behaviours_tested} of ${metric.behaviours_total} behaviours; ` +
    `${metric.checks_executed} of ${metric.checks_planned_executable} planned checks executed`
  );
}

export function coverageBasis(metric: Coverage): string {
  return `${metric.numerator} of ${metric.denominator} behaviours`;
}

export interface StateRow {
  key: "verified" | "failed" | "not_executed" | "unresolved" | "not_assessed";
  label: string;
  count: number;
  note: string;
}

export function stateRows(states: StateCounts): StateRow[] {
  return [
    {
      key: "verified",
      label: "Verified",
      count: states.verified.total,
      note: `${states.verified.fully} fully, ${states.verified.partially} partially`,
    },
    { key: "failed", label: "Failed", count: states.failed, note: "at least one check failed" },
    {
      key: "not_executed",
      label: "Not executed",
      count: states.not_executed.total,
      note: `${states.not_executed.skipped} skipped, ${states.not_executed.error} errored`,
    },
    {
      key: "unresolved",
      label: "Unresolved",
      count: states.unresolved,
      note: "no evidence establishes the expected result",
    },
    {
      key: "not_assessed",
      label: "Not assessed",
      count: states.not_assessed,
      note: "out of scope or not analysable",
    },
  ];
}

export function statesSum(states: StateCounts): number {
  return stateRows(states).reduce((sum, row) => sum + row.count, 0);
}

export const EFFECT_LABEL: Record<Effect, string> = {
  read_only: "Read-only",
  state_changing: "State-changing",
  unknown: "Unknown",
};

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

// "Read-only" is never offered for an operation with an unsafe method on either side.
export function canBeReadOnly(legacyMethod: string, replacementMethod: string | null): boolean {
  return (
    SAFE_METHODS.has(legacyMethod.toUpperCase()) &&
    (replacementMethod === null || SAFE_METHODS.has(replacementMethod.toUpperCase()))
  );
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return DASH;
  // The backend stores UTC; some fields omit the zone.
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function bytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} kB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

export function pretty(value: unknown): string {
  if (value === undefined) return "";
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2);
}

export function words(code: string | null | undefined): string {
  return (code ?? "").replace(/_/g, " ");
}

// The permission matrix, as the interface explains it. The backend decides what
// is actually sent; the plan it returns is the authority.
export function trafficAllowed(
  source: "recorded" | "generated",
  effect: Effect,
  permissions: {
    allow_replay_traffic: boolean;
    allow_generated_traffic: boolean;
    allow_state_changing_traffic: boolean;
  },
  targetDeclared: boolean,
): boolean {
  if (!targetDeclared) return false;
  const sourceAllowed =
    source === "recorded" ? permissions.allow_replay_traffic : permissions.allow_generated_traffic;
  if (!sourceAllowed) return false;
  // Unknown is treated exactly as state-changing.
  return effect === "read_only" || permissions.allow_state_changing_traffic;
}
