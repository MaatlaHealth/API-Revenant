"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { canBeReadOnly, EFFECT_LABEL, pretty, words } from "@/lib/format";
import type {
  Behaviour,
  BehaviourList,
  Effect,
  EvidenceRef,
  Gap,
  Invariant,
  Mapping,
  MappingList,
  Operation,
  Page,
} from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

import { useProject } from "./ProjectContext";
import {
  ActionError,
  Button,
  Code,
  ConfidenceMark,
  Disclosure,
  EffectMark,
  Empty,
  ErrorState,
  Loading,
  Mono,
  Notice,
  SelectField,
  StatusTag,
  Table,
  Tag,
  TextField,
} from "./ui";

export function EvidenceRefs({ refs }: { refs: EvidenceRef[] }) {
  if (refs.length === 0) return <p className="text-sm text-muted">No evidence is cited.</p>;
  return (
    <ul className="space-y-1 text-sm">
      {refs.map((ref, index) => (
        <li key={index} className="flex flex-wrap gap-x-2">
          <Tag>{ref.type}</Tag>
          <span>{ref.filename ?? "unknown file"}</span>
          {ref.name ? <span>“{ref.name}”</span> : null}
          {ref.locator ? <Mono>{ref.locator}</Mono> : null}
          {ref.subject ? <Mono>{ref.subject}</Mono> : null}
          {ref.basis ? <span className="text-muted">({ref.basis})</span> : null}
          {ref.file_removed ? <Tag tone="warn">file removed since</Tag> : null}
        </li>
      ))}
    </ul>
  );
}

// ---- mappings ---------------------------------------------------------------------------

function MappingRow({ mapping, onChange }: { mapping: Mapping; onChange: () => void }) {
  const { path } = useProject();
  const action = useAction(onChange);
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => pretty(mapping.transformation));
  const [draftProblem, setDraftProblem] = useState<string | null>(null);
  const decide = (decision: "approve" | "reject") =>
    action.run(() => api.post(path(`/mappings/${mapping.id}/${decision}`), { note }));

  async function save() {
    let parsed: unknown;
    try {
      parsed = JSON.parse(draft);
    } catch {
      setDraftProblem("The transformation is not valid JSON.");
      return;
    }
    setDraftProblem(null);
    const ok = await action.run(() =>
      api.put(path(`/mappings/${mapping.id}`), { transformation: parsed, note }),
    );
    if (ok) setEditing(false);
  }

  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <ConfidenceMark value={mapping.confidence} />
        <Tag>{words(mapping.category)}</Tag>
        <StatusTag value={mapping.status} />
        {mapping.origin !== "engine" ? <Tag tone="accent">edited by a person</Tag> : null}
      </div>
      <p className="mt-1 text-xs text-muted">
        <Mono>{mapping.key}</Mono>
      </p>
      <p className="mt-1.5">
        <Mono>{mapping.legacy_ref ?? "nothing"}</Mono>
        <span className="mx-2 text-muted">maps to</span>
        <Mono>{mapping.replacement_ref ?? "nothing"}</Mono>
      </p>
      <p className="mt-1 max-w-3xl text-sm text-muted">{mapping.rationale}</p>
      <div className="mt-2">
        <Disclosure summary="Rule, evidence and decision">
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              {editing ? (
                <>
                  <TextField
                    label="Transformation (JSON)"
                    hint="Saving creates a new proposed mapping marked as edited by a person. It still needs approval."
                    value={draft}
                    onChange={setDraft}
                    rows={10}
                    mono
                  />
                  {draftProblem ? (
                    <p role="alert" className="mt-1 text-sm text-bad">
                      {draftProblem}
                    </p>
                  ) : null}
                </>
              ) : (
                <Code label="Transformation" value={mapping.transformation} />
              )}
              <p className="mt-2 text-xs text-muted">
                Proposed by rule <Mono>{mapping.rule_name}</Mono>
              </p>
            </div>
            <div>
              <p className="mb-1 text-xs text-muted">Evidence</p>
              <EvidenceRefs refs={mapping.evidence_refs} />
            </div>
          </div>
          {mapping.status === "superseded" ? null : (
            <div className="mt-4 flex max-w-xl flex-col gap-3">
              <TextField label="Note (optional)" value={note} onChange={setNote} />
              <div className="flex flex-wrap gap-2">
                {editing ? (
                  <>
                    <Button tone="primary" disabled={action.busy} onClick={save}>
                      Save as a new proposal
                    </Button>
                    <Button onClick={() => setEditing(false)}>Cancel</Button>
                  </>
                ) : (
                  <>
                    <Button
                      tone="primary"
                      disabled={action.busy}
                      disabledReason={mapping.status === "approved" ? "Already approved." : null}
                      onClick={() => decide("approve")}
                    >
                      Approve
                    </Button>
                    <Button
                      tone="danger"
                      disabled={action.busy}
                      disabledReason={mapping.status === "rejected" ? "Already rejected." : null}
                      onClick={() => decide("reject")}
                    >
                      Reject
                    </Button>
                    <Button onClick={() => setEditing(true)}>Edit the rule</Button>
                  </>
                )}
              </div>
              <ActionError error={action.error} />
            </div>
          )}
        </Disclosure>
      </div>
    </li>
  );
}

type StatusFilter = "" | "proposed" | "approved" | "rejected" | "superseded";
type ConfidenceFilter = "" | "observed" | "inferred";

export function Mappings({ onChange }: { onChange: () => void }) {
  const { path } = useProject();
  const [status, setStatus] = useState<StatusFilter>("");
  const [confidence, setConfidence] = useState<ConfidenceFilter>("");
  const mappings = useApi<MappingList>(path("/mappings"), { limit: 200, status, confidence });
  const changed = () => {
    mappings.reload();
    onChange();
  };
  const bulk = useAction(changed);

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div className="w-44">
          <SelectField
            label="Status"
            value={status}
            onChange={setStatus}
            options={[
              { value: "", label: "All" },
              { value: "proposed", label: "Proposed" },
              { value: "approved", label: "Approved" },
              { value: "rejected", label: "Rejected" },
              { value: "superseded", label: "Superseded" },
            ]}
          />
        </div>
        <div className="w-44">
          <SelectField
            label="Confidence"
            value={confidence}
            onChange={setConfidence}
            options={[
              { value: "", label: "All" },
              { value: "observed", label: "Observed" },
              { value: "inferred", label: "Inferred" },
            ]}
          />
        </div>
        <Button
          disabled={bulk.busy}
          onClick={() =>
            bulk.run(() =>
              api.post(path("/mappings/bulk-approve"), { filter: { confidence: "observed" } }),
            )
          }
        >
          Approve every observed mapping
        </Button>
      </div>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Observed mappings are read directly from evidence. Inferred mappings were deduced and
        can only be approved one at a time. Only approved mappings are compiled into an adapter.
      </p>
      <ActionError error={bulk.error} />
      {mappings.loading ? <Loading what="mappings" /> : null}
      {mappings.error ? <ErrorState error={mappings.error} retry={mappings.reload} /> : null}
      {mappings.data && mappings.data.items.length === 0 ? (
        <Empty title="No mappings match">
          {status || confidence ? "Change the filters." : "Run a reconstruction first."}
        </Empty>
      ) : null}
      {mappings.data && mappings.data.items.length > 0 ? (
        <>
          <ul className="divide-y divide-line rounded border border-line bg-surface-1">
            {mappings.data.items.map((mapping) => (
              <MappingRow key={mapping.id} mapping={mapping} onChange={changed} />
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted">
            Showing {mappings.data.items.length} of {mappings.data.total}.
          </p>
        </>
      ) : null}
    </>
  );
}

// ---- operation effects ------------------------------------------------------------------

function OperationRow({ operation, onChange }: { operation: Operation; onChange: () => void }) {
  const { path } = useProject();
  const action = useAction(onChange);
  const readOnlyAllowed = canBeReadOnly(
    operation.legacy.method,
    operation.replacement?.method ?? null,
  );
  const [effect, setEffect] = useState<Effect>(
    operation.declared_effect ?? (readOnlyAllowed ? "unknown" : "state_changing"),
  );
  const [note, setNote] = useState("");
  const options: { value: Effect; label: string }[] = [
    ...(readOnlyAllowed ? [{ value: "read_only" as const, label: EFFECT_LABEL.read_only }] : []),
    { value: "state_changing", label: EFFECT_LABEL.state_changing },
    { value: "unknown", label: EFFECT_LABEL.unknown },
  ];

  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <Mono>
          {operation.legacy.method} {operation.legacy.path}
        </Mono>
        <span className="text-sm text-muted">
          calls{" "}
          <Mono>
            {operation.replacement
              ? `${operation.replacement.method} ${operation.replacement.path}`
              : "nothing (unpaired)"}
          </Mono>
        </span>
        <EffectMark value={operation.effective_effect} />
        {operation.effective_effect === "unknown" ? (
          <Tag tone="warn">needs a decision; treated as state-changing</Tag>
        ) : null}
      </div>
      <p className="mt-1 text-sm text-muted">
        {operation.declared_by
          ? `Declared ${EFFECT_LABEL[operation.declared_effect ?? "unknown"]} by ${operation.declared_by}.`
          : "Nobody has declared this operation's effect."}{" "}
        {operation.rationale}
      </p>
      {operation.evidence_markers.length ? (
        <p className="mt-1 text-sm text-warn">
          The evidence marks{" "}
          {operation.evidence_markers
            .map((marker) => `${marker.endpoint} as ${words(marker.effect)}`)
            .join("; ")}
          .
        </p>
      ) : null}
      <div className="mt-2">
        <Disclosure summary="Declare the effect">
          <div className="grid max-w-2xl gap-3 sm:grid-cols-[12rem_1fr_auto] sm:items-end">
            <SelectField
              label="Effect"
              value={effect}
              onChange={setEffect}
              options={options}
              hint={
                readOnlyAllowed
                  ? undefined
                  : "Read-only is not offered: a method here can change data."
              }
            />
            <TextField
              label="Why (required)"
              value={note}
              onChange={setNote}
              placeholder="How you know"
            />
            <Button
              tone="primary"
              disabled={action.busy}
              disabledReason={note.trim() ? null : "Say how you know."}
              onClick={() =>
                action.run(() =>
                  api.put(path(`/operations/${operation.id}/effect`), { effect, note }),
                )
              }
            >
              Declare
            </Button>
          </div>
          <ActionError error={action.error} />
        </Disclosure>
      </div>
    </li>
  );
}

export function Operations({ onChange }: { onChange: () => void }) {
  const { path } = useProject();
  const operations = useApi<Page<Operation>>(path("/operations"));
  const changed = () => {
    operations.reload();
    onChange();
  };
  if (operations.loading) return <Loading what="operations" />;
  if (operations.error) return <ErrorState error={operations.error} retry={operations.reload} />;
  if (!operations.data || operations.data.items.length === 0) {
    return <Empty title="No operations yet">Run a reconstruction first.</Empty>;
  }
  const undecided = operations.data.items.filter((item) => item.effective_effect === "unknown");
  return (
    <>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Whether calling an operation can change data on the replacement. Verification sends an
        operation that is state-changing or unknown only when you allow state-changing traffic.
        A safe HTTP method is not proof that an operation reads only.
      </p>
      {undecided.length ? (
        <Notice tone="warn" title={`${undecided.length} operations need a decision`}>
          Until someone declares them, they are treated as state-changing.
        </Notice>
      ) : null}
      <ul className="divide-y divide-line rounded border border-line bg-surface-1">
        {operations.data.items.map((operation) => (
          <OperationRow key={operation.id} operation={operation} onChange={changed} />
        ))}
      </ul>
    </>
  );
}

// ---- invariants -------------------------------------------------------------------------

export function Invariants() {
  const { path } = useProject();
  const invariants = useApi<Page<Invariant>>(path("/invariants"), { limit: 200 });
  const action = useAction(invariants.reload);
  if (invariants.loading) return <Loading what="invariants" />;
  if (invariants.error) return <ErrorState error={invariants.error} retry={invariants.reload} />;
  if (!invariants.data || invariants.data.items.length === 0) {
    return <Empty title="No invariants yet">Run a reconstruction first.</Empty>;
  }
  return (
    <>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Properties of the legacy API that hold across its evidence, used as oracles for
        generated checks. An inferred invariant is used only once you approve it.
      </p>
      <ActionError error={action.error} />
      <Table head={["Confidence", "Kind", "Endpoint", "Definition", "Status", ""]}>
        {invariants.data.items.map((invariant) => (
          <tr key={invariant.id}>
            <td>
              <ConfidenceMark value={invariant.confidence} />
            </td>
            <td>{words(invariant.kind)}</td>
            <td>
              <Mono>{invariant.endpoint ?? "project"}</Mono>
            </td>
            <td>
              <Disclosure summary="Definition and evidence">
                <Code value={invariant.definition} />
                <div className="mt-2">
                  <EvidenceRefs refs={invariant.evidence_refs} />
                </div>
              </Disclosure>
            </td>
            <td>
              <StatusTag value={invariant.status} />
            </td>
            <td>
              {invariant.confidence === "inferred" ? (
                <span className="flex gap-2">
                  <Button
                    disabled={action.busy || invariant.status === "active"}
                    onClick={() =>
                      action.run(() => api.post(path(`/invariants/${invariant.id}/approve`)))
                    }
                  >
                    Approve
                  </Button>
                  <Button
                    tone="danger"
                    disabled={action.busy || invariant.status === "rejected"}
                    onClick={() =>
                      action.run(() => api.post(path(`/invariants/${invariant.id}/reject`)))
                    }
                  >
                    Reject
                  </Button>
                </span>
              ) : null}
            </td>
          </tr>
        ))}
      </Table>
    </>
  );
}

// ---- gaps -------------------------------------------------------------------------------

function GapRow({ gap, onChange }: { gap: Gap; onChange: () => void }) {
  const { path } = useProject();
  const action = useAction(onChange);
  const [note, setNote] = useState(gap.resolution_note);
  const accepted = gap.resolution === "accepted_risk";
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <ConfidenceMark value="unknown" />
        <StatusTag value={gap.severity} />
        <Tag>{words(gap.category)}</Tag>
        <StatusTag value={gap.resolution} />
      </div>
      <p className="mt-1.5 font-medium">{gap.title}</p>
      <p className="mt-1 max-w-3xl text-sm text-muted">{gap.description}</p>
      <p className="mt-1 max-w-3xl text-sm">
        <span className="text-muted">What would settle it: </span>
        {gap.missing}
      </p>
      <div className="mt-2">
        <Disclosure summary="Evidence and resolution">
          <EvidenceRefs refs={gap.evidence_refs} />
          <div className="mt-3 flex max-w-xl flex-col gap-3">
            <TextField label="Note" value={note} onChange={setNote} />
            <div>
              <Button
                disabled={action.busy}
                onClick={() =>
                  action.run(() =>
                    api.patch(path(`/gaps/${gap.id}`), {
                      resolution: accepted ? "open" : "accepted_risk",
                      note,
                    }),
                  )
                }
              >
                {accepted ? "Reopen" : "Accept the risk"}
              </Button>
            </div>
            <p className="text-xs text-muted">
              Accepting a risk records your decision. It does not make the behaviour verified:
              it stays unresolved in every verification run.
            </p>
            <ActionError error={action.error} />
          </div>
        </Disclosure>
      </div>
    </li>
  );
}

export function Gaps() {
  const { path } = useProject();
  const gaps = useApi<Page<Gap>>(path("/gaps"), { limit: 200 });
  if (gaps.loading) return <Loading what="gaps" />;
  if (gaps.error) return <ErrorState error={gaps.error} retry={gaps.reload} />;
  if (!gaps.data || gaps.data.items.length === 0) {
    return (
      <Empty title="No gaps were found">
        Either nothing has been reconstructed yet, or the evidence settles every behaviour the
        specifications describe.
      </Empty>
    );
  }
  return (
    <>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Behaviour the evidence does not settle. The reconstruction does not guess at these.
      </p>
      <ul className="divide-y divide-line rounded border border-line bg-surface-1">
        {gaps.data.items.map((gap) => (
          <GapRow key={gap.id} gap={gap} onChange={gaps.reload} />
        ))}
      </ul>
    </>
  );
}

// ---- behaviour inventory ----------------------------------------------------------------

function BehaviourRow({ behaviour, onChange }: { behaviour: Behaviour; onChange: () => void }) {
  const { path } = useProject();
  const action = useAction(onChange);
  const [note, setNote] = useState(behaviour.scope_note);
  const inScope = behaviour.scope === "in_scope";
  return (
    <tr>
      <td>
        <Mono>{behaviour.key}</Mono>
        <span className="block text-sm text-muted">{behaviour.description}</span>
        {behaviour.unsupported_reason ? (
          <span className="block text-sm text-warn">{behaviour.unsupported_reason}</span>
        ) : null}
      </td>
      <td>{words(behaviour.kind)}</td>
      <td>{behaviour.has_evidence ? "Yes" : "No"}</td>
      <td>
        <StatusTag value={behaviour.state} />
        {behaviour.partially_verified ? (
          <span className="block text-xs text-muted">
            partially: {behaviour.checks_executed} of {behaviour.checks_planned_executable} checks
          </span>
        ) : null}
        <span className="block text-xs text-muted">{behaviour.state_reason}</span>
      </td>
      <td>
        <Disclosure summary={inScope ? "In scope" : "Out of scope"}>
          <div className="flex w-56 flex-col gap-2">
            <TextField label="Why" value={note} onChange={setNote} />
            <Button
              disabled={action.busy}
              onClick={() =>
                action.run(() =>
                  api.patch(path(`/behaviours/${behaviour.id}`), {
                    scope: inScope ? "out_of_scope" : "in_scope",
                    note,
                  }),
                )
              }
            >
              {inScope ? "Mark out of scope" : "Bring into scope"}
            </Button>
            <ActionError error={action.error} />
          </div>
        </Disclosure>
      </td>
    </tr>
  );
}

export function Behaviours() {
  const { path } = useProject();
  const behaviours = useApi<BehaviourList>(path("/behaviours"), { limit: 200 });
  if (behaviours.loading) return <Loading what="the behaviour inventory" />;
  if (behaviours.error) return <ErrorState error={behaviours.error} retry={behaviours.reload} />;
  if (!behaviours.data || behaviours.data.items.length === 0) {
    return <Empty title="The inventory is empty">Run a reconstruction first.</Empty>;
  }
  return (
    <>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Every behaviour the evidence describes: {behaviours.data.inventory_size} in total. This
        list is the denominator of both verification metrics. A behaviour marked out of scope
        stays in the list and is reported as not assessed.{" "}
        {behaviours.data.verification_run_id
          ? "States come from the latest completed verification run on this inventory."
          : "No verification run has been completed on this inventory, so nothing is assessed yet."}
      </p>
      <Table head={["Behaviour", "Kind", "Evidence", "State", "Scope"]}>
        {behaviours.data.items.map((behaviour) => (
          <BehaviourRow key={behaviour.id} behaviour={behaviour} onChange={behaviours.reload} />
        ))}
      </Table>
    </>
  );
}
