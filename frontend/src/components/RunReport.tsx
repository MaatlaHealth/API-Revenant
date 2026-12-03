"use client";

import { useState } from "react";

import {
  compatibilityBasis,
  coverageBasis,
  dateTime,
  EFFECT_LABEL,
  percent,
  stateRows,
  statesSum,
  words,
} from "@/lib/format";
import type { CheckResult, Effect, Page, RunSummary, SentCounts } from "@/lib/types";
import { useApi } from "@/lib/useApi";

import { useProject } from "./ProjectContext";
import {
  Code,
  Disclosure,
  EffectMark,
  Empty,
  ErrorState,
  Facts,
  Loading,
  Mono,
  Notice,
  Panel,
  Section,
  SelectField,
  StatusTag,
  Table,
  Tag,
} from "./ui";

const EFFECTS: Effect[] = ["read_only", "state_changing", "unknown"];

// The only way a verification result is shown. It takes a whole run summary, so
// neither metric can be rendered without the other, their denominators, the
// five states, the lists and the statement.
export function MetricsReport({ run }: { run: RunSummary }) {
  const compatibility = run.behavioural_compatibility;
  const coverage = run.evidence_coverage;
  const states = run.behaviour_states;
  const rows = stateRows(states);
  return (
    <Panel>
      {run.provenance.evidence_changed_since_run ? (
        <Notice tone="warn" title="The evidence has changed since this run">
          These figures describe evidence version {run.provenance.evidence_version}. They are
          a record of that run, not the current state of the project.
        </Notice>
      ) : null}
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="text-sm text-muted">Tested behavioural compatibility</h3>
          <p className="mt-1 text-2xl font-semibold">{percent(compatibility.value)}</p>
          <p className="mt-1 text-sm">{compatibilityBasis(compatibility)}</p>
          <p className="mt-1 text-sm text-muted">
            Excluding checks whose evidence also produced the mapping:{" "}
            {percent(compatibility.value_excluding_evidence_overlap)}.{" "}
            {compatibility.checks_unresolved} checks unresolved.
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {run.incomplete ? <Tag tone="warn">incomplete: some checks errored</Tag> : null}
            {compatibility.low_tested_share ? (
              <Tag tone="warn">low tested share: {percent(compatibility.tested_share)} of behaviours</Tag>
            ) : null}
          </div>
        </div>
        <div>
          <h3 className="text-sm text-muted">Evidence coverage</h3>
          <p className="mt-1 text-2xl font-semibold">{percent(coverage.value)}</p>
          <p className="mt-1 text-sm">{coverageBasis(coverage)}</p>
          <p className="mt-1 text-sm text-muted">
            The share of behaviours for which evidence establishes what the legacy API did.
          </p>
        </div>
      </div>

      <h3 className="mt-6 text-sm text-muted">
        All {states.total} behaviours, by state (sums to {statesSum(states)})
      </h3>
      <div
        className="mt-2 flex h-2 overflow-hidden rounded-sm bg-surface-2"
        aria-hidden="true"
      >
        {rows.map((row) =>
          row.count ? (
            <span
              key={row.key}
              style={{ width: `${(row.count / Math.max(states.total, 1)) * 100}%` }}
              className={
                {
                  verified: "bg-ok",
                  failed: "bg-bad",
                  not_executed: "bg-warn",
                  unresolved: "bg-muted",
                  not_assessed: "bg-line",
                }[row.key]
              }
            />
          ) : null,
        )}
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-5">
        {rows.map((row) => (
          <div key={row.key}>
            <dt className="text-sm">
              <StatusTag value={row.key} />
            </dt>
            <dd>
              <span className="text-lg font-medium">{row.count}</span>
              <span className="block text-xs text-muted">{row.note}</span>
            </dd>
          </div>
        ))}
      </dl>

      <p className="mt-6 border-t border-line pt-4 text-sm">{run.statement}</p>
      <p className="mt-1 text-xs text-muted">
        Formula version {run.formula_version}. Category weights:{" "}
        {Object.entries(run.weights)
          .map(([name, weight]) => `${words(name)} ${weight}`)
          .join(", ")}
        .
      </p>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <div>
          <h3 className="mb-2 text-sm font-medium">
            Partially verified ({run.partially_verified.length})
          </h3>
          {run.partially_verified.length === 0 ? (
            <p className="text-sm text-muted">None.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {run.partially_verified.map((item) => (
                <li key={item.behaviour}>
                  <Mono>{item.behaviour}</Mono>
                  <span className="block text-xs text-muted">
                    {item.checks_executed} of {item.checks_planned_executable} checks ran
                  </span>
                  <Disclosure summary="Checks that did not run">
                    <ul className="space-y-1 text-xs">
                      {item.not_run.map((check) => (
                        <li key={check.check}>
                          {check.check}: {check.outcome}, {words(check.reason)}
                        </li>
                      ))}
                    </ul>
                  </Disclosure>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div>
          <h3 className="mb-2 text-sm font-medium">Unresolved ({run.unresolved.length})</h3>
          {run.unresolved.length === 0 ? (
            <p className="text-sm text-muted">None.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {run.unresolved.map((item) => (
                <li key={item.behaviour}>
                  <Mono>{item.behaviour}</Mono>
                  <span className="block text-xs text-muted">{item.reason}</span>
                  {item.evidence_needed ? (
                    <span className="block text-xs">Needed: {item.evidence_needed}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </div>
        <div>
          <h3 className="mb-2 text-sm font-medium">Not assessed ({run.not_assessed.length})</h3>
          {run.not_assessed.length === 0 ? (
            <p className="text-sm text-muted">None.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {run.not_assessed.map((item) => (
                <li key={item.behaviour}>
                  <Mono>{item.behaviour}</Mono>
                  <span className="block text-xs text-muted">{item.reason}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Panel>
  );
}

function sentTotal(counts: SentCounts): number {
  return counts.read_only + counts.state_changing + counts.unknown;
}

function TrafficDisclosure({ run }: { run: RunSummary }) {
  const traffic = run.state_changing_traffic;
  const sent = sentTotal(traffic.requests_sent.recorded) + sentTotal(traffic.requests_sent.generated);
  const blocked = Object.entries(traffic.checks_blocked);
  return (
    <Panel>
      <p className="font-medium">
        State-changing traffic was {traffic.enabled ? "enabled" : "not enabled"} for this run.{" "}
        {run.target
          ? `${sent} requests were sent to ${run.target.label || "the test target"}.`
          : "No test target was declared, so nothing was sent."}
      </p>
      <div className="mt-3 grid gap-5 lg:grid-cols-2">
        <Table head={["Requests sent", ...EFFECTS.map((effect) => EFFECT_LABEL[effect])]}>
          {(["recorded", "generated"] as const).map((source) => (
            <tr key={source}>
              <td>{source === "recorded" ? "Recorded" : "Generated"}</td>
              {EFFECTS.map((effect) => (
                <td key={effect}>{traffic.requests_sent[source][effect]}</td>
              ))}
            </tr>
          ))}
        </Table>
        <Facts
          items={[
            [
              "Permissions at the start",
              run.target
                ? [
                    `recorded ${run.target.allow_replay_traffic ? "on" : "off"}`,
                    `generated ${run.target.allow_generated_traffic ? "on" : "off"}`,
                    `state-changing ${run.target.allow_state_changing_traffic ? "on" : "off"}`,
                  ].join(", ")
                : "no target",
            ],
            [
              "Checks blocked",
              blocked.length
                ? blocked.map(([effect, count]) => `${count} ${words(effect)}`).join(", ")
                : "none",
            ],
            [
              "Target reset",
              traffic.target_reset.declared
                ? traffic.target_reset.performed
                  ? `performed: ${traffic.target_reset.outcome ?? "no outcome"}`
                  : "declared, not performed"
                : "not declared",
            ],
          ]}
        />
      </div>
      {traffic.unknown_operations.length ? (
        <div className="mt-4">
          <h3 className="text-sm font-medium">
            Operations with an unknown effect ({traffic.unknown_operations.length})
          </h3>
          <ul className="mt-1 space-y-1 text-sm">
            {traffic.unknown_operations.map((operation) => (
              <li key={operation.legacy}>
                <Mono>{operation.legacy}</Mono>{" "}
                <span className="text-muted">
                  calls <Mono>{operation.replacement}</Mono>: {operation.reason}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Panel>
  );
}

interface FieldDifference {
  path?: unknown;
  kind?: unknown;
  expected?: unknown;
  actual?: unknown;
}

function Detail({ result }: { result: CheckResult }) {
  const differences = Array.isArray(result.detail.differences)
    ? (result.detail.differences as FieldDifference[])
    : [];
  return (
    <>
      {differences.length ? (
        <div className="mb-2">
          <Table head={["Path", "Difference", "Expected", "Actual"]}>
            {differences.map((difference, index) => (
              <tr key={index}>
                <td>
                  <Mono>{String(difference.path ?? "")}</Mono>
                </td>
                <td>{words(String(difference.kind ?? ""))}</td>
                <td>
                  <Mono>{JSON.stringify(difference.expected)}</Mono>
                </td>
                <td>
                  <Mono>{JSON.stringify(difference.actual)}</Mono>
                </td>
              </tr>
            ))}
          </Table>
        </div>
      ) : null}
      <Code value={result.detail} />
    </>
  );
}

type Outcome = "" | CheckResult["outcome"];
type Category = "" | "replay_offline" | "contract" | "property" | "integration";

function Results({ runId }: { runId: string }) {
  const { path } = useProject();
  const [outcome, setOutcome] = useState<Outcome>("");
  const [category, setCategory] = useState<Category>("");
  const results = useApi<Page<CheckResult>>(path(`/verification-runs/${runId}/results`), {
    limit: 500,
    outcome,
    category,
  });
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-4">
        <div className="w-44">
          <SelectField
            label="Outcome"
            value={outcome}
            onChange={setOutcome}
            options={[
              { value: "", label: "All" },
              { value: "passed", label: "Passed" },
              { value: "failed", label: "Failed" },
              { value: "unresolved", label: "Unresolved" },
              { value: "skipped", label: "Skipped" },
              { value: "error", label: "Error" },
            ]}
          />
        </div>
        <div className="w-52">
          <SelectField
            label="Layer"
            value={category}
            onChange={setCategory}
            options={[
              { value: "", label: "All" },
              { value: "replay_offline", label: "Offline replay" },
              { value: "contract", label: "Contract" },
              { value: "property", label: "Generated properties" },
              { value: "integration", label: "Live integration" },
            ]}
          />
        </div>
      </div>
      {results.loading ? <Loading what="check results" /> : null}
      {results.error ? <ErrorState error={results.error} retry={results.reload} /> : null}
      {results.data && results.data.items.length === 0 ? (
        <Empty title="No checks match">Change the filters.</Empty>
      ) : null}
      {results.data && results.data.items.length > 0 ? (
        <>
          <Table head={["Check", "Outcome", "Layer", "Traffic", "Effect", "Oracle", "Detail"]}>
            {results.data.items.map((result) => (
              <tr key={result.id}>
                <td>
                  {result.name}
                  <span className="block text-xs text-muted">
                    <Mono>{result.behaviour}</Mono>
                  </span>
                  {result.evidence_overlap ? (
                    <Tag tone="warn">same evidence produced the mapping</Tag>
                  ) : null}
                </td>
                <td>
                  <StatusTag value={result.outcome} />
                  {typeof result.detail.reason === "string" ? (
                    <span className="block text-xs text-muted">{words(result.detail.reason)}</span>
                  ) : null}
                </td>
                <td>{words(result.category)}</td>
                <td>{result.traffic_source ?? "none"}</td>
                <td>
                  <EffectMark value={result.effect} />
                </td>
                <td>{words(result.oracle)}</td>
                <td>
                  <Disclosure summary="Show">
                    <Detail result={result} />
                    {result.ignored_fields ? (
                      <p className="mt-1 text-xs text-muted">
                        {result.ignored_fields} fields ignored by declared normalisation.
                      </p>
                    ) : null}
                  </Disclosure>
                </td>
              </tr>
            ))}
          </Table>
          <p className="mt-2 text-xs text-muted">{results.data.total} checks.</p>
        </>
      ) : null}
    </>
  );
}

export function RunReport({ run }: { run: RunSummary }) {
  return (
    <>
      <Section
        title={`Run ${run.sequence}`}
        note={
          `Adapter version ${run.adapter_version}, evidence version ` +
          `${run.provenance.evidence_version}, ${run.provenance.inventory_size} behaviours. ` +
          `Finished ${dateTime(run.finished_at)}. Layers: ${run.layers.join(", ")}. ` +
          "A completed run is never changed."
        }
      >
        <MetricsReport run={run} />
      </Section>

      <Section title="What was sent">
        <TrafficDisclosure run={run} />
      </Section>

      <Section title="By layer" note="One row per kind of check, with every outcome.">
        <Table head={["Layer", "Passed", "Failed", "Unresolved", "Skipped", "Error"]}>
          {Object.entries(run.by_category).map(([name, totals]) => (
            <tr key={name}>
              <td>{words(name)}</td>
              <td>{totals.passed}</td>
              <td>{totals.failed}</td>
              <td>{totals.unresolved}</td>
              <td>{totals.skipped}</td>
              <td>{totals.error}</td>
            </tr>
          ))}
        </Table>
      </Section>

      <Section title="By endpoint">
        <Table head={["Endpoint", "Compatibility", "Behaviours", "Passed", "Failed", "Not run"]}>
          {run.by_group.map((group) => (
            <tr key={group.endpoint ?? group.group}>
              <td>
                <Mono>{group.endpoint ?? "Whole project"}</Mono>
              </td>
              <td>{percent(group.behavioural_compatibility)}</td>
              <td>{group.behaviours}</td>
              <td>{group.check_totals.passed}</td>
              <td>{group.check_totals.failed}</td>
              <td>
                {group.check_totals.skipped + group.check_totals.error + group.check_totals.unresolved}
              </td>
            </tr>
          ))}
        </Table>
      </Section>

      <Section title="Every check">
        <Results runId={run.id} />
      </Section>
    </>
  );
}
