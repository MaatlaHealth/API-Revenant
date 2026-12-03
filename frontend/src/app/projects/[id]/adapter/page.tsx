"use client";

import { useState } from "react";

import { useProject } from "@/components/ProjectContext";
import {
  ActionError,
  Button,
  Code,
  Disclosure,
  Empty,
  ErrorState,
  Loading,
  Mono,
  PageHeader,
  Panel,
  Section,
  SelectField,
  Table,
  TextField,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Adapter, Page } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

function Document({ version }: { version: number }) {
  const { path } = useProject();
  const adapter = useApi<Adapter>(path(`/adapters/${version}`));
  if (adapter.loading) return <Loading what="the adapter document" />;
  if (adapter.error) return <ErrorState error={adapter.error} retry={adapter.reload} />;
  return <Code value={adapter.data?.document} />;
}

function DryRun({ versions }: { versions: number[] }) {
  const { path } = useProject();
  const [version, setVersion] = useState(String(versions[0]));
  const [method, setMethod] = useState<Method>("GET");
  const [requestPath, setRequestPath] = useState("/");
  const [body, setBody] = useState("");
  const [result, setResult] = useState<unknown>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const action = useAction();

  async function run() {
    let parsed: unknown;
    if (body.trim()) {
      try {
        parsed = JSON.parse(body);
      } catch {
        setProblem("The body is not valid JSON.");
        return;
      }
    }
    setProblem(null);
    setResult(null);
    await action.run(async () => {
      setResult(
        await api.post(path(`/adapters/${version}/dry-run`), {
          method,
          path: requestPath,
          body: parsed,
        }),
      );
    });
  }

  return (
    <Panel>
      <div className="grid gap-4 sm:grid-cols-[8rem_8rem_1fr]">
        <SelectField
          label="Adapter version"
          value={version}
          onChange={setVersion}
          options={versions.map((item) => ({ value: String(item), label: `Version ${item}` }))}
        />
        <SelectField
          label="Method"
          value={method}
          onChange={setMethod}
          options={(["GET", "POST", "PUT", "PATCH", "DELETE"] as const).map((item) => ({
            value: item,
            label: item,
          }))}
        />
        <TextField label="Legacy path" value={requestPath} onChange={setRequestPath} mono />
        <div className="sm:col-span-3">
          <TextField
            label="Legacy request body (JSON, optional)"
            value={body}
            onChange={setBody}
            rows={4}
            mono
          />
        </div>
      </div>
      {problem ? (
        <p role="alert" className="mt-2 text-sm text-bad">
          {problem}
        </p>
      ) : null}
      <div className="mt-4">
        <Button tone="primary" disabled={action.busy} onClick={run}>
          {action.busy ? "Translating…" : "Translate without sending"}
        </Button>
      </div>
      <ActionError error={action.error} />
      {result !== null ? (
        <div className="mt-4">
          <Code label="What the runtime would send upstream, and the rules applied" value={result} />
        </div>
      ) : null}
    </Panel>
  );
}

export default function AdapterPage() {
  const { project, path, reload } = useProject();
  const adapters = useApi<Page<Adapter>>(path("/adapters"));
  const [notes, setNotes] = useState("");
  const compile = useAction(() => {
    adapters.reload();
    reload();
    setNotes("");
  });
  const step = project.workflow.find((item) => item.key === "adapter");

  return (
    <>
      <PageHeader
        title="Adapter"
        lead="The approved mappings, compiled into a versioned document of declarative rules. The runtime interprets it; no code is generated or executed."
      />

      <Section title="Compile">
        <Panel>
          <div className="grid max-w-2xl gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
            <TextField label="Notes for this version (optional)" value={notes} onChange={setNotes} />
            <Button
              tone="primary"
              disabled={compile.busy}
              disabledReason={step?.available ? null : (step?.blocked_by ?? "Not available yet.")}
              onClick={() => compile.run(() => api.post(path("/adapters"), { notes }))}
            >
              {compile.busy ? "Compiling…" : "Compile a new version"}
            </Button>
          </div>
          <p className="mt-3 max-w-2xl text-xs text-muted">
            Only approved mappings from the current reconstruction are compiled. A route that
            lacks a mapping for a required field is left out and reported below. Versions are
            never changed after they are compiled.
          </p>
          <ActionError error={compile.error} />
        </Panel>
      </Section>

      <Section title="Versions">
        {adapters.loading ? <Loading what="adapter versions" /> : null}
        {adapters.error ? <ErrorState error={adapters.error} retry={adapters.reload} /> : null}
        {adapters.data && adapters.data.items.length === 0 ? (
          <Empty title="No adapter has been compiled">
            Approve the mappings you trust on the review screen, then compile.
          </Empty>
        ) : null}
        {adapters.data && adapters.data.items.length > 0 ? (
          <Table head={["Version", "Compiled", "Routes", "Mappings", "Left out and warnings", "Document"]}>
            {adapters.data.items.map((adapter) => (
              <tr key={adapter.id}>
                <td>
                  {adapter.version}
                  {adapter.notes ? (
                    <span className="block text-xs text-muted">{adapter.notes}</span>
                  ) : null}
                </td>
                <td className="whitespace-nowrap text-muted">
                  {dateTime(adapter.created_at)}
                  <span className="block">by {adapter.compiled_by}</span>
                </td>
                <td>{adapter.routes}</td>
                <td>{adapter.mapping_count}</td>
                <td>
                  {adapter.excluded_routes.length + adapter.warnings.length === 0 ? (
                    <span className="text-muted">None</span>
                  ) : (
                    <Disclosure
                      summary={`${adapter.excluded_routes.length} routes left out, ${adapter.warnings.length} warnings`}
                    >
                      {adapter.excluded_routes.length ? (
                        <Code label="Routes left out" value={adapter.excluded_routes} />
                      ) : null}
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                        {adapter.warnings.map((warning) => (
                          <li key={warning}>{warning}</li>
                        ))}
                      </ul>
                    </Disclosure>
                  )}
                </td>
                <td>
                  <Disclosure summary="Show">
                    <p className="mb-2 text-xs text-muted">
                      sha256 <Mono>{adapter.document_sha256}</Mono>
                    </p>
                    <Document version={adapter.version} />
                  </Disclosure>
                </td>
              </tr>
            ))}
          </Table>
        ) : null}
      </Section>

      {adapters.data && adapters.data.items.length > 0 ? (
        <Section
          title="Dry run"
          note="Translate one legacy request with a compiled version. Nothing is sent to the replacement."
        >
          <DryRun
            key={adapters.data.items[0]?.version}
            versions={adapters.data.items.map((item) => item.version)}
          />
        </Section>
      ) : null}
    </>
  );
}
