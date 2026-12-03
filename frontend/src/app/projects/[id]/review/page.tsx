"use client";

import { useState } from "react";

import { useProject } from "@/components/ProjectContext";
import { Behaviours, Gaps, Invariants, Mappings, Operations } from "@/components/review";
import {
  ActionError,
  Button,
  Code,
  ConfidenceMark,
  Disclosure,
  Empty,
  ErrorState,
  Facts,
  Loading,
  Mono,
  Notice,
  PageHeader,
  Panel,
  Section,
  Table,
  Tabs,
  Tag,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, pretty, words } from "@/lib/format";
import type { Comparison, ContractSide, Difference, Reconstruction } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

function show(value: unknown): string {
  return typeof value === "string" || typeof value === "number" ? String(value) : pretty(value);
}

function Contract({ title, side }: { title: string; side: ContractSide }) {
  return (
    <div className="min-w-0 bg-surface-1 p-4">
      <p className="text-xs text-muted">{title}</p>
      <p className="mt-1">
        <Mono>
          {side.method} {side.path}
        </Mono>
      </p>
      <p className="text-sm text-muted">{side.summary}</p>
      <div className="mt-3">
        <Facts
          items={[
            ["Statuses", side.status_codes.join(", ") || "none documented"],
            [
              "Parameters",
              side.parameters.map((item) => `${String(item.name)} (${String(item.in)})`).join(", ") ||
                "none",
            ],
            ["Request fields", side.request_fields.map((item) => String(item.path)).join(", ") || "none"],
            ["Authentication", side.auth.map((item) => String(item.scheme)).join(", ") || "none"],
            ["Fixtures", String(side.fixtures)],
          ]}
        />
      </div>
      <div className="mt-3">
        <Disclosure summary="Response fields by status">
          <Code value={side.responses} />
        </Disclosure>
      </div>
    </div>
  );
}

function Differences({ items }: { items: Difference[] }) {
  if (items.length === 0) return <p className="text-sm text-muted">No differences found.</p>;
  return (
    <Table head={["What", "Legacy", "Replacement", "How they differ"]}>
      {items.map((item, index) => (
        <tr key={`${item.mapping_key ?? "difference"}-${index}`}>
          <td className="whitespace-nowrap">
            {words(item.category)}
            {item.direction ? <span className="text-muted"> ({item.direction})</span> : null}
          </td>
          <td>
            <Mono>{show(item.legacy)}</Mono>
          </td>
          <td>
            <Mono>{show(item.replacement)}</Mono>
          </td>
          <td>{item.differences.map(words).join(", ")}</td>
        </tr>
      ))}
    </Table>
  );
}

function ComparisonView() {
  const { path } = useProject();
  const comparison = useApi<Comparison>(path("/comparison"));
  if (comparison.loading) return <Loading what="the comparison" />;
  if (comparison.error) {
    if (comparison.error.status === 404) {
      return <Empty title="Nothing to compare yet">Run a reconstruction first.</Empty>;
    }
    return <ErrorState error={comparison.error} retry={comparison.reload} />;
  }
  const data = comparison.data;
  if (!data) return null;
  return (
    <>
      {data.project.length ? (
        <div className="mb-6">
          <h3 className="mb-2 font-medium">Across the whole API</h3>
          <Differences items={data.project} />
        </div>
      ) : null}
      {data.pairs.length === 0 ? (
        <Empty title="No endpoints were paired">
          The engine found no replacement endpoint that corresponds to a legacy one.
        </Empty>
      ) : null}
      <ul className="space-y-6">
        {data.pairs.map((pair) => (
          <li key={pair.legacy.endpoint_id}>
            <div className="mb-2 flex flex-wrap items-center gap-3">
              <ConfidenceMark value={pair.confidence} />
              <span className="text-sm text-muted">
                pairing score {pair.score.toFixed(2)}, {pair.paired_recordings} paired recordings
              </span>
            </div>
            <div className="grid gap-px overflow-hidden rounded border border-line bg-line md:grid-cols-2">
              <Contract title="Legacy" side={pair.legacy} />
              <Contract title="Replacement" side={pair.replacement} />
            </div>
            <div className="mt-2">
              <Disclosure summary={`${pair.differences.length} differences`}>
                <Differences items={pair.differences} />
              </Disclosure>
            </div>
          </li>
        ))}
      </ul>
      {[
        ["Legacy endpoints with no counterpart", data.unpaired_legacy] as const,
        ["Replacement endpoints with no counterpart", data.unpaired_replacement] as const,
      ].map(([title, sides]) =>
        sides.length ? (
          <div key={title} className="mt-6">
            <h3 className="mb-2 font-medium">{title}</h3>
            <ul className="rounded border border-line bg-surface-1 px-4 py-2 text-sm">
              {sides.map((side) => (
                <li key={side.endpoint_id} className="flex items-center gap-3 py-1">
                  <ConfidenceMark value="unknown" />
                  <Mono>
                    {side.method} {side.path}
                  </Mono>
                </li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
    </>
  );
}

type Tab = "comparison" | "mappings" | "operations" | "invariants" | "gaps" | "behaviours";

export default function Review() {
  const { project, path, reload } = useProject();
  const latest = useApi<Reconstruction>(path("/reconstructions/latest"));
  const [tab, setTab] = useState<Tab>("comparison");
  const [version, setVersion] = useState(0);
  const run = useAction(() => {
    latest.reload();
    reload();
    setVersion((value) => value + 1);
  });
  const step = project.workflow.find((item) => item.key === "reconstruction");
  const none = latest.error?.status === 404;
  const data = latest.data;
  const diff = data?.inventory_diff;

  return (
    <>
      <PageHeader
        title="Comparison and review"
        lead="The reconstructed contract, set against the replacement, and every decision the engine could not make alone."
        actions={
          <Button
            tone="primary"
            disabled={run.busy}
            disabledReason={step?.available ? null : (step?.blocked_by ?? "Not available yet.")}
            onClick={() => run.run(() => api.post(path("/reconstructions")))}
          >
            {run.busy ? "Reconstructing…" : data ? "Reconstruct again" : "Reconstruct"}
          </Button>
        }
      />
      <ActionError error={run.error} />

      {latest.loading ? <Loading what="the reconstruction" /> : null}
      {latest.error && !none ? <ErrorState error={latest.error} retry={latest.reload} /> : null}
      {none ? (
        <Empty title="Nothing has been reconstructed yet">
          {step?.available
            ? "Reconstruct to pair the endpoints and propose mappings from the evidence."
            : (step?.blocked_by ?? "Import evidence first.")}
        </Empty>
      ) : null}

      {data ? (
        <>
          {data.stale ? (
            <Notice tone="warn" title="This reconstruction is stale">
              It used evidence version {data.evidence_version}; the vault is at version{" "}
              {project.evidence_version}. Reconstruct again before compiling or verifying.
              Decisions are not carried across reconstructions.
            </Notice>
          ) : null}
          {data.evidence_files_not_analysed > 0 ? (
            <Notice tone="warn" title={`${data.evidence_files_not_analysed} evidence files were not analysed`}>
              They are stored but the engine cannot read their kind. See the behaviour inventory.
            </Notice>
          ) : null}
          <Section title={`Reconstruction ${data.sequence}`}>
            <Panel>
              <Facts
                items={[
                  ["Made", `${dateTime(data.created_at)} by ${data.created_by}`],
                  ["Evidence version", String(data.evidence_version)],
                  [
                    "Endpoints",
                    `${data.summary.endpoints.paired} paired of ${data.summary.endpoints.legacy} legacy; ` +
                      `${data.summary.endpoints.unpaired_legacy} legacy unpaired`,
                  ],
                  [
                    "Mappings",
                    `${data.summary.mappings.total}: ${data.summary.mappings.observed} observed, ` +
                      `${data.summary.mappings.inferred} inferred`,
                  ],
                  [
                    "Gaps",
                    `${data.summary.gaps.total}: ${data.summary.gaps.blocking} blocking, ` +
                      `${data.summary.gaps.advisory} advisory`,
                  ],
                  [
                    "Behaviour inventory",
                    `${data.inventory_size} behaviours, ${data.summary.behaviours.with_evidence} with evidence`,
                  ],
                  [
                    "Inventory change",
                    diff && diff.previous_size !== null ? (
                      <span key="d">
                        {diff.previous_size} before, {diff.size} now{" "}
                        <Tag>{diff.added.length} added</Tag> <Tag>{diff.removed.length} removed</Tag>
                      </span>
                    ) : (
                      "First reconstruction; nothing to compare with"
                    ),
                  ],
                ]}
              />
              {diff && diff.added.length + diff.removed.length > 0 ? (
                <div className="mt-3">
                  <Disclosure summary="Behaviours added and removed since the previous reconstruction">
                    <div className="grid gap-3 md:grid-cols-2">
                      <Code label="Added" value={diff.added} />
                      <Code label="Removed" value={diff.removed} />
                    </div>
                  </Disclosure>
                </div>
              ) : null}
            </Panel>
          </Section>

          <Tabs
            label="Review views"
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "comparison", label: "Comparison" },
              { value: "mappings", label: "Mappings", count: data.summary.mappings.total },
              { value: "operations", label: "Operation effects" },
              { value: "invariants", label: "Invariants", count: data.summary.invariants.total },
              { value: "gaps", label: "Gaps", count: data.summary.gaps.total },
              { value: "behaviours", label: "Behaviour inventory", count: data.inventory_size },
            ]}
          />
          <div key={version}>
            {tab === "comparison" ? <ComparisonView /> : null}
            {tab === "mappings" ? <Mappings onChange={reload} /> : null}
            {tab === "operations" ? <Operations onChange={reload} /> : null}
            {tab === "invariants" ? <Invariants /> : null}
            {tab === "gaps" ? <Gaps /> : null}
            {tab === "behaviours" ? <Behaviours /> : null}
          </div>
        </>
      ) : null}
    </>
  );
}
