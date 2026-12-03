"use client";

import { useEffect, useState } from "react";

import { useProject } from "@/components/ProjectContext";
import { RunReport } from "@/components/RunReport";
import {
  ActionError,
  Button,
  Disclosure,
  EffectMark,
  Empty,
  ErrorState,
  Loading,
  Mono,
  Notice,
  PageHeader,
  Panel,
  Section,
  StatusTag,
  Switch,
  Table,
  Tag,
  TextField,
} from "@/components/ui";
import { api } from "@/lib/api";
import {
  compatibilityBasis,
  dateTime,
  EFFECT_LABEL,
  percent,
  trafficAllowed,
  words,
} from "@/lib/format";
import type {
  Effect,
  Page,
  Permissions,
  RunBrief,
  RunSummary,
  VerificationPlan,
  VerificationTarget,
} from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

const EFFECTS: Effect[] = ["read_only", "state_changing", "unknown"];
const LAYERS: [string, string, string][] = [
  ["offline", "Offline replay", "Replays recorded exchanges through the adapter. Sends nothing."],
  [
    "independent",
    "Independent oracles",
    "Checks results against the legacy specification and invariants, including generated requests if you allow them.",
  ],
  ["live", "Live integration", "Sends recorded requests through the runtime to the test target."],
];

function Matrix({ permissions, declared }: { permissions: Permissions; declared: boolean }) {
  return (
    <Table head={["With these switches", ...EFFECTS.map((effect) => EFFECT_LABEL[effect])]}>
      {(["recorded", "generated"] as const).map((source) => (
        <tr key={source}>
          <td>{source === "recorded" ? "Recorded requests" : "Generated requests"}</td>
          {EFFECTS.map((effect) => {
            const sent = trafficAllowed(source, effect, permissions, declared);
            return (
              <td key={effect}>
                <Tag tone={sent ? "warn" : "neutral"}>{sent ? "sent" : "not sent"}</Tag>
              </td>
            );
          })}
        </tr>
      ))}
    </Table>
  );
}

function TargetForm({ target, onSaved }: { target: VerificationTarget; onSaved: () => void }) {
  const { project, path } = useProject();
  const [baseUrl, setBaseUrl] = useState(target.base_url ?? project.replacement_base_url ?? "");
  const [label, setLabel] = useState(target.label ?? "");
  const [headers, setHeaders] = useState(
    target.sandbox_headers && Object.keys(target.sandbox_headers).length
      ? JSON.stringify(target.sandbox_headers, null, 2)
      : "",
  );
  const [reset, setReset] = useState(target.reset_request?.path ?? "");
  const [permissions, setPermissions] = useState<Permissions>({
    allow_replay_traffic: target.allow_replay_traffic,
    allow_generated_traffic: target.allow_generated_traffic,
    allow_state_changing_traffic: target.allow_state_changing_traffic,
  });
  const [problem, setProblem] = useState<string | null>(null);
  const action = useAction(onSaved);
  const name = label || baseUrl || "the test target";
  const set = (key: keyof Permissions) => (value: boolean) =>
    setPermissions((current) => ({ ...current, [key]: value }));

  async function save() {
    let parsed: unknown = {};
    if (headers.trim()) {
      try {
        parsed = JSON.parse(headers);
      } catch {
        setProblem("Sandbox headers must be a JSON object of header names and values.");
        return;
      }
    }
    setProblem(null);
    await action.run(() =>
      api.put(path("/verification-target"), {
        base_url: baseUrl.trim(),
        label,
        ...permissions,
        sandbox_headers: parsed,
        reset_request: reset.trim() ? { path: reset.trim() } : null,
      }),
    );
  }

  return (
    <Panel>
      <div className="grid gap-4 md:grid-cols-2">
        <TextField
          label="Test target base URL"
          hint="A sandbox or test instance of the replacement API. Never production."
          type="url"
          value={baseUrl}
          onChange={setBaseUrl}
          mono
          required
        />
        <TextField
          label="Name"
          hint="Shown in every run that sends traffic to it."
          value={label}
          onChange={setLabel}
        />
        <TextField
          label="Sandbox headers (JSON, optional)"
          hint="Added to every verification request, for example a sandbox selector. Not for credentials."
          value={headers}
          onChange={setHeaders}
          rows={3}
          mono
        />
        <TextField
          label="Reset path (optional)"
          hint="Called before a run that may change data, to return the target to a known state."
          value={reset}
          onChange={setReset}
          placeholder="/reset"
          mono
        />
      </div>

      <h3 className="mt-6 font-medium">What verification may send</h3>
      <p className="mb-4 text-sm text-muted">All three are off until you turn them on.</p>
      <div className="grid gap-6 2xl:grid-cols-2">
        <div className="flex flex-col gap-4">
          <Switch
            label="Send recorded requests"
            checked={permissions.allow_replay_traffic}
            onChange={set("allow_replay_traffic")}
            hint="Requests taken from your fixtures, sent through the runtime to the target."
          />
          <Switch
            label="Send generated requests"
            checked={permissions.allow_generated_traffic}
            onChange={set("allow_generated_traffic")}
            hint="Variations of recorded requests, to test invariants."
          />
          <Switch
            label="Allow operations that may change data (applies to both)"
            checked={permissions.allow_state_changing_traffic}
            onChange={set("allow_state_changing_traffic")}
            hint={
              <span className={permissions.allow_state_changing_traffic ? "text-warn" : undefined}>
                Lets the requests above include operations that are state-changing or of unknown
                effect. They can create, change or delete data on {name}. On its own this
                switch sends nothing.
              </span>
            }
          />
        </div>
        <div>
          <Matrix permissions={permissions} declared={baseUrl.trim() !== ""} />
          <p className="mt-2 text-xs text-muted">
            An operation of unknown effect is treated exactly as state-changing.
          </p>
        </div>
      </div>

      {problem ? (
        <p role="alert" className="mt-3 text-sm text-bad">
          {problem}
        </p>
      ) : null}
      <div className="mt-5">
        <Button
          tone="primary"
          disabled={action.busy}
          disabledReason={baseUrl.trim() ? null : "Enter the test target's base URL."}
          onClick={save}
        >
          {action.busy ? "Saving…" : "Save target and permissions"}
        </Button>
      </div>
      <ActionError error={action.error} />
    </Panel>
  );
}

function Plan({ version }: { version: number }) {
  const { path } = useProject();
  const plan = useApi<VerificationPlan>(path("/verification-plan"));
  useEffect(() => {
    if (version > 0) plan.reload();
    // Reload when the target or permissions were saved.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);
  if (plan.loading) return <Loading what="the plan" />;
  if (plan.error) return <ErrorState error={plan.error} retry={plan.reload} />;
  const data = plan.data;
  if (!data) return null;
  const live = data.items.filter(
    (item) => item.traffic_source === "recorded" || item.traffic_source === "generated",
  );
  const count = (source: string, effect: Effect, wouldRun: boolean) =>
    live.filter(
      (item) =>
        item.traffic_source === source && item.effect === effect && item.would_run === wouldRun,
    ).length;
  return (
    <Panel>
      <p>
        {data.would_run} of {data.total} planned checks would run against adapter version{" "}
        {data.adapter_version}.{" "}
        {data.target_declared ? "" : "No test target is declared, so nothing would be sent."}
      </p>
      <div className="mt-3">
        <Table head={["Checks that send requests", ...EFFECTS.map((effect) => EFFECT_LABEL[effect])]}>
          {(["recorded", "generated"] as const).map((source) => (
            <tr key={source}>
              <td>{source === "recorded" ? "Recorded" : "Generated"}</td>
              {EFFECTS.map((effect) => (
                <td key={effect}>
                  {count(source, effect, true)} would be sent
                  <span className="block text-xs text-muted">
                    {count(source, effect, false)} would not
                  </span>
                </td>
              ))}
            </tr>
          ))}
        </Table>
      </div>
      {data.unknown_operations.length ? (
        <div className="mt-4">
          <Notice
            tone="warn"
            title={`${data.unknown_operations.length} operations have an unknown effect`}
          >
            <ul className="space-y-1">
              {data.unknown_operations.map((operation) => (
                <li key={operation.legacy}>
                  <Mono>{operation.legacy}</Mono>: {operation.reason}
                </li>
              ))}
            </ul>
            <p className="mt-1 text-muted">
              Declare them on the review screen, or they are sent only with state-changing
              traffic allowed.
            </p>
          </Notice>
        </div>
      ) : null}
      <div className="mt-3">
        <Disclosure summary={`All ${data.total} planned checks`}>
          <Table head={["Check", "Layer", "Traffic", "Effect", "Would run"]}>
            {data.items.map((item, index) => (
              <tr key={`${item.name}-${index}`}>
                <td>
                  {item.name}
                  <span className="block text-xs text-muted">
                    <Mono>{item.behaviour}</Mono>
                  </span>
                </td>
                <td>{words(item.category)}</td>
                <td>{item.traffic_source ?? "none"}</td>
                <td>
                  <EffectMark value={item.effect} />
                </td>
                <td>
                  {item.would_run ? (
                    "Yes"
                  ) : (
                    <>
                      <StatusTag value={item.outcome_if_not_run} />
                      <span className="block text-xs text-muted">{words(item.reason)}</span>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </Table>
        </Disclosure>
      </div>
    </Panel>
  );
}

export default function Verification() {
  const { project, path, reload } = useProject();
  const target = useApi<VerificationTarget>(path("/verification-target"));
  const [layers, setLayers] = useState<string[]>(LAYERS.map(([key]) => key));
  const [saved, setSaved] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [polling, setPolling] = useState(false);
  const runs = useApi<Page<RunBrief>>(path("/verification-runs"), { limit: 50 }, polling ? 1500 : undefined);
  const step = project.workflow.find((item) => item.key === "verification");

  const active = runs.data?.items.some((run) => run.status === "queued" || run.status === "running");
  useEffect(() => {
    setPolling(Boolean(active));
    if (active === false) reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const latestCompleted = runs.data?.items.find((run) => run.status === "completed");
  const shownId = selected ?? latestCompleted?.id ?? null;
  const shown = useApi<RunSummary>(shownId ? path(`/verification-runs/${shownId}`) : null);

  const start = useAction(() => {
    setSelected(null);
    setPolling(true);
    runs.reload();
  });

  return (
    <>
      <PageHeader
        title="Verification"
        lead="Tests the compiled adapter against the evidence. It reports tested compatibility, not guaranteed equivalence."
      />
      {step && !step.available ? (
        <Notice tone="warn" title="Verification is not available yet">
          {step.blocked_by}
        </Notice>
      ) : null}

      <Section
        title="Test target and traffic permissions"
        note="Offline checks need no target. Live and generated checks send requests through the runtime to the target you declare here."
      >
        {target.loading ? <Loading what="the test target" /> : null}
        {target.error ? <ErrorState error={target.error} retry={target.reload} /> : null}
        {target.data ? (
          <TargetForm
            key={target.data.updated_at ?? "new"}
            target={target.data}
            onSaved={() => {
              target.reload();
              setSaved((value) => value + 1);
            }}
          />
        ) : null}
      </Section>

      {step?.available ? (
        <Section
          title="What a run would do now"
          note="Computed by the backend from the saved target and permissions, before anything is sent."
        >
          <Plan version={saved} />
        </Section>
      ) : null}

      <Section title="Run verification">
        <Panel>
          <fieldset>
            <legend className="text-sm font-medium">Layers</legend>
            <div className="mt-2 flex flex-col gap-2">
              {LAYERS.map(([key, label, text]) => (
                <label key={key} className="flex items-start gap-3 text-sm">
                  <input
                    type="checkbox"
                    className="mt-1 accent-[var(--accent)]"
                    checked={layers.includes(key)}
                    onChange={(event) =>
                      setLayers((current) =>
                        event.target.checked
                          ? [...current, key]
                          : current.filter((item) => item !== key),
                      )
                    }
                  />
                  <span>
                    {label}
                    <span className="block text-xs text-muted">{text}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-4">
            <Button
              tone="primary"
              disabled={start.busy}
              disabledReason={
                !step?.available
                  ? (step?.blocked_by ?? "Not available yet.")
                  : active
                    ? "A run is in progress."
                    : layers.length === 0
                      ? "Choose at least one layer."
                      : null
              }
              onClick={() => start.run(() => api.post(path("/verification-runs"), { layers }))}
            >
              {start.busy ? "Starting…" : "Start a run"}
            </Button>
          </div>
          <ActionError error={start.error} />
        </Panel>
      </Section>

      <Section title="Runs" note="Each run is a permanent record of what was tested, with which evidence.">
        {runs.loading ? <Loading what="runs" /> : null}
        {runs.error ? <ErrorState error={runs.error} retry={runs.reload} /> : null}
        {runs.data && runs.data.items.length === 0 ? (
          <Empty title="No verification has been run">
            Start a run above. With no test target it runs the offline and contract checks only.
          </Empty>
        ) : null}
        {runs.data && runs.data.items.length > 0 ? (
          <Table head={["Run", "Status", "Started", "Evidence", "Compatibility", "Coverage", ""]}>
            {runs.data.items.map((run) => (
              <tr key={run.id}>
                <td>{run.sequence}</td>
                <td>
                  <StatusTag value={run.status} />
                  {run.error ? <span className="block text-xs text-bad">{words(run.error)}</span> : null}
                  {run.incomplete ? <span className="block text-xs text-warn">incomplete</span> : null}
                </td>
                <td className="whitespace-nowrap text-muted">{dateTime(run.created_at)}</td>
                <td>
                  version {run.evidence_version}
                  {run.evidence_changed_since_run ? (
                    <span className="block">
                      <Tag tone="warn">evidence has changed since this run</Tag>
                    </span>
                  ) : null}
                </td>
                <td>
                  {run.behavioural_compatibility ? (
                    <>
                      {percent(run.behavioural_compatibility.value)}
                      <span className="block text-xs text-muted">
                        {compatibilityBasis(run.behavioural_compatibility)}
                      </span>
                    </>
                  ) : (
                    <span className="text-muted">no result</span>
                  )}
                </td>
                <td>
                  {run.evidence_coverage ? (
                    <>
                      {percent(run.evidence_coverage.value)}
                      <span className="block text-xs text-muted">
                        {run.evidence_coverage.numerator} of {run.evidence_coverage.denominator}{" "}
                        behaviours
                      </span>
                    </>
                  ) : (
                    <span className="text-muted">no result</span>
                  )}
                </td>
                <td>
                  <Button
                    onClick={() => setSelected(run.id)}
                    disabled={run.status !== "completed" || run.id === shownId}
                  >
                    {run.id === shownId ? "Shown below" : "Show"}
                  </Button>
                </td>
              </tr>
            ))}
          </Table>
        ) : null}
      </Section>

      {shown.loading ? <Loading what="the run" /> : null}
      {shown.error ? <ErrorState error={shown.error} retry={shown.reload} /> : null}
      {shown.data && shown.data.status === "completed" ? <RunReport run={shown.data} /> : null}
    </>
  );
}
