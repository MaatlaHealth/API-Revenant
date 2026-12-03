"use client";

import { useState } from "react";

import { useProject } from "@/components/ProjectContext";
import {
  ActionError,
  Button,
  Code,
  Confirm,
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
  SelectField,
  StatusTag,
  Table,
  Tag,
} from "@/components/ui";
import { api, API_URL } from "@/lib/api";
import { dateTime, words } from "@/lib/format";
import type { Adapter, Page, Runtime, RuntimeEvent } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

function Trace({ eventId }: { eventId: string }) {
  const { path } = useProject();
  const event = useApi<RuntimeEvent>(path(`/runtime/events/${eventId}`));
  if (event.loading) return <Loading what="the trace" />;
  if (event.error) {
    if (event.error.status === 404) {
      return <p className="text-sm text-muted">No trace is stored for this event.</p>;
    }
    return <ErrorState error={event.error} retry={event.reload} />;
  }
  const trace = event.data?.trace;
  if (!trace || !("legacy_request" in trace)) {
    return <p className="text-sm text-muted">This event has no request trace.</p>;
  }
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Code label="Legacy request, as received (credentials removed)" value={trace.legacy_request} />
      <Code label="Request sent to the replacement" value={trace.upstream_request} />
      <Code label="Replacement's response" value={trace.upstream_response} />
      <Code label="Response returned to the client" value={trace.legacy_response} />
      <Code label="Rules applied" value={trace.rules} />
      <Code
        label="Authentication and unmapped fields"
        value={{ auth: trace.auth, unmapped_fields: trace.unmapped_fields }}
      />
    </div>
  );
}

type Kind = "" | "request" | "lifecycle" | "error" | "trace_loss";

function Events() {
  const { path } = useProject();
  const [kind, setKind] = useState<Kind>("");
  const events = useApi<Page<RuntimeEvent>>(path("/runtime/events"), { kind, limit: 100 }, 5000);
  return (
    <>
      <div className="mb-3 w-48">
        <SelectField
          label="Kind"
          value={kind}
          onChange={setKind}
          options={[
            { value: "", label: "All" },
            { value: "request", label: "Requests" },
            { value: "lifecycle", label: "Lifecycle" },
            { value: "error", label: "Errors" },
            { value: "trace_loss", label: "Trace loss" },
          ]}
        />
      </div>
      {events.loading ? <Loading what="events" /> : null}
      {events.error ? <ErrorState error={events.error} retry={events.reload} /> : null}
      {events.data && events.data.items.length === 0 ? (
        <Empty title="No events are stored">
          {kind
            ? "Nothing of this kind has been recorded."
            : "Start the runtime and send a legacy request to its entry point."}
        </Empty>
      ) : null}
      {events.data && events.data.items.length > 0 ? (
        <>
          <Table head={["When", "Request", "Sent to", "Status", "Outcome", "Time", "Trace"]}>
            {events.data.items.map((event) => (
              <tr key={event.id}>
                <td className="whitespace-nowrap text-muted">{dateTime(event.created_at)}</td>
                <td>
                  {event.kind === "request" ? (
                    <>
                      <Mono>
                        {event.method} {event.legacy_path}
                        {event.legacy_query ? `?${event.legacy_query}` : ""}
                      </Mono>
                      <span className="block text-xs text-muted">
                        {event.entry} entry, host {event.original_host}
                        {event.query_credential_removed ? ", credential removed from query" : ""}
                      </span>
                    </>
                  ) : (
                    <Tag>{words(event.kind)}</Tag>
                  )}
                </td>
                <td>
                  {event.upstream_path ? (
                    <Mono>{event.upstream_path}</Mono>
                  ) : event.kind === "request" ? (
                    "not sent"
                  ) : (
                    ""
                  )}
                </td>
                <td className="whitespace-nowrap">
                  {event.legacy_status ?? (event.kind === "request" ? "none" : "")}
                  {event.upstream_status ? (
                    <span className="text-muted"> (upstream {event.upstream_status})</span>
                  ) : null}
                </td>
                <td>
                  <StatusTag value={event.outcome} />
                </td>
                <td className="whitespace-nowrap">
                  {event.duration_ms === null ? "" : `${event.duration_ms} ms`}
                </td>
                <td>
                  {event.kind === "request" ? (
                    <Disclosure summary="Show">
                      <Trace eventId={event.id} />
                    </Disclosure>
                  ) : (
                    <Disclosure summary="Details">
                      <Code value={event.trace} />
                    </Disclosure>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          <p className="mt-2 text-xs text-muted">
            Showing {events.data.items.length} of {events.data.total} stored events, newest
            first. Only events that were written to the database appear here.
          </p>
        </>
      ) : null}
    </>
  );
}

export default function RuntimePage() {
  const { project, path, reload } = useProject();
  const runtime = useApi<Runtime>(path("/runtime"), undefined, 5000);
  const adapters = useApi<Page<Adapter>>(path("/adapters"));
  const [version, setVersion] = useState("");
  const action = useAction(() => {
    runtime.reload();
    reload();
  });
  const step = project.workflow.find((item) => item.key === "runtime");
  const data = runtime.data;
  const versions = adapters.data?.items.map((item) => item.version) ?? [];
  const chosen = version || (versions[0] !== undefined ? String(versions[0]) : "");
  const dropped = data
    ? data.health.traces.dropped.queue_full +
      data.health.traces.dropped.persist_failed +
      data.health.traces.dropped.shutdown
    : 0;

  return (
    <>
      <PageHeader
        title="Runtime"
        lead="Serves the legacy API by translating each request to the replacement with the chosen adapter version."
      />
      {runtime.loading ? <Loading what="the runtime" /> : null}
      {runtime.error ? <ErrorState error={runtime.error} retry={runtime.reload} /> : null}

      {data ? (
        <>
          {data.last_error ? (
            <Notice tone="bad" title="The runtime reported an error">
              {data.last_error}
            </Notice>
          ) : null}
          <Section title="Controls">
            <Panel>
              <div className="flex flex-wrap items-end gap-4">
                <StatusTag value={data.status} />
                <div className="w-44">
                  <SelectField
                    label="Adapter version"
                    value={chosen}
                    onChange={setVersion}
                    options={
                      versions.length
                        ? versions.map((item) => ({ value: String(item), label: `Version ${item}` }))
                        : [{ value: "", label: "None compiled" }]
                    }
                  />
                </div>
                <Button
                  tone="primary"
                  disabled={action.busy}
                  disabledReason={
                    step?.available ? null : (step?.blocked_by ?? "Compile an adapter first.")
                  }
                  onClick={() =>
                    action.run(() =>
                      api.post(path("/runtime/start"), {
                        adapter_version: chosen ? Number(chosen) : null,
                      }),
                    )
                  }
                >
                  {data.status === "running" ? "Load this version" : "Start"}
                </Button>
                <Confirm
                  label="Stop"
                  question="Stop serving legacy requests for this project?"
                  busy={action.busy || data.status !== "running"}
                  onConfirm={() => action.run(() => api.post(path("/runtime/stop")))}
                />
              </div>
              <ActionError error={action.error} />
              <div className="mt-4">
                <Facts
                  items={[
                    [
                      "Path entry",
                      <Mono key="p">
                        {API_URL}
                        {data.path_entry}
                      </Mono>,
                    ],
                    [
                      "Legacy hosts",
                      data.legacy_hosts.length ? (
                        <Mono key="h">{data.legacy_hosts.join(", ")}</Mono>
                      ) : (
                        "None. Add one in Settings to preserve the original hostname."
                      ),
                    ],
                    [
                      "Loaded adapter",
                      data.health.adapter.loaded
                        ? `version ${data.health.adapter.version}, generation ${data.health.adapter.generation}`
                        : "none",
                    ],
                    ["Last loaded", dateTime(data.last_loaded_at)],
                  ]}
                />
              </div>
            </Panel>
          </Section>

          <Section title="Health" note="Refreshed every five seconds.">
            <div className="grid gap-4 lg:grid-cols-2">
              <Panel>
                <h3 className="mb-2 text-sm font-medium">Serving</h3>
                <Facts
                  items={[
                    ["Overall", <StatusTag key="o" value={data.health.status} />],
                    ["Database", <StatusTag key="d" value={data.health.database} />],
                    ["Accepting requests", data.health.requests.accepting ? "Yes" : "No"],
                    ["Requests in flight", String(data.health.requests.in_flight)],
                    ["Request lifetime", `${data.health.requests.lifetime_seconds} s in total`],
                    [
                      "Last upstream call",
                      data.health.upstream.last_outcome
                        ? `${words(data.health.upstream.last_outcome)} at ${dateTime(data.health.upstream.last_checked_at)}`
                        : "none yet",
                    ],
                  ]}
                />
              </Panel>
              <Panel>
                <h3 className="mb-2 text-sm font-medium">Instance lease</h3>
                <Facts
                  items={[
                    ["State", <StatusTag key="s" value={data.health.lease.state} />],
                    ["Detail", words(data.health.lease.detail)],
                    ["Epoch", String(data.health.lease.epoch ?? "none")],
                    ["Last renewed", dateTime(data.health.lease.last_renewed_at)],
                    [
                      "Valid for",
                      data.health.lease.valid_for_seconds === null
                        ? "not held"
                        : `${data.health.lease.valid_for_seconds} s`,
                    ],
                  ]}
                />
                <p className="mt-2 text-xs text-muted">
                  Only the process that holds the lease serves legacy requests.
                </p>
              </Panel>
            </div>
          </Section>

          <Section
            title="Traces"
            note="A trace is stored after its request is answered. If storing fails or the queue is full, the trace is dropped and counted here; the request itself is not affected."
          >
            {dropped > 0 ? (
              <Notice tone="warn" title={`${dropped} traces were dropped`}>
                The list below is missing those requests.
              </Notice>
            ) : null}
            <Panel>
              <Facts
                items={[
                  ["Writer", <StatusTag key="w" value={data.health.traces.writer} />],
                  ["Generated", String(data.health.traces.generated)],
                  ["Accepted", String(data.health.traces.accepted)],
                  ["Stored", String(data.health.traces.persisted)],
                  [
                    "Dropped",
                    `${data.health.traces.dropped.queue_full} queue full, ` +
                      `${data.health.traces.dropped.persist_failed} failed to store, ` +
                      `${data.health.traces.dropped.shutdown} at shutdown`,
                  ],
                  [
                    "Queue",
                    `${data.health.traces.queue_depth} of ${data.health.traces.queue_capacity}, ` +
                      `${data.health.traces.in_flight} being written`,
                  ],
                  ["Writer restarts", String(data.health.traces.writer_restarts)],
                  ["Last storage error", data.health.traces.last_persist_error ?? "none"],
                ]}
              />
            </Panel>
          </Section>

          <Section title="Stored events">
            <Events />
          </Section>
        </>
      ) : null}
    </>
  );
}
