"use client";

import Link from "next/link";
import type { FormEvent } from "react";
import { useRef, useState } from "react";

import { useProject } from "@/components/ProjectContext";
import {
  ActionError,
  Button,
  Code,
  Confirm,
  Disclosure,
  Empty,
  ErrorState,
  Loading,
  Mono,
  Notice,
  PageHeader,
  Panel,
  Section,
  SelectField,
  StatusTag,
  Table,
  Tabs,
  Tag,
} from "@/components/ui";
import { api } from "@/lib/api";
import { bytes, dateTime, words } from "@/lib/format";
import type {
  Endpoint,
  EvidenceList,
  Fact,
  Fixture,
  MissingEvidence,
  Page,
  Reconstruction,
  Side,
} from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

type Kind = "auto" | "openapi" | "swagger" | "json_schema" | "fixtures" | "markdown";

function Upload({ onDone }: { onDone: () => void }) {
  const { path } = useProject();
  const input = useRef<HTMLInputElement>(null);
  const [side, setSide] = useState<Side>("legacy");
  const [kind, setKind] = useState<Kind>("auto");
  const [chosen, setChosen] = useState<string | null>(null);
  const action = useAction(onDone);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const file = input.current?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.set("file", file);
    form.set("side", side);
    if (kind !== "auto") form.set("kind", kind);
    const ok = await action.run(() => api.upload(path("/evidence"), form));
    if (ok && input.current) {
      input.current.value = "";
      setChosen(null);
    }
  }

  return (
    <Panel>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr_auto] sm:items-end">
        <div className="flex flex-col gap-1">
          <label htmlFor="evidence-file" className="text-sm font-medium">
            Evidence file
          </label>
          <input
            id="evidence-file"
            ref={input}
            type="file"
            required
            accept=".yaml,.yml,.json,.md,.markdown,.txt"
            onChange={(event) => setChosen(event.target.files?.[0]?.name ?? null)}
            className="text-sm file:mr-3 file:rounded file:border file:border-line file:bg-surface-2 file:px-3 file:py-1.5 file:text-sm file:text-text"
          />
        </div>
        <SelectField
          label="Belongs to"
          value={side}
          onChange={setSide}
          options={[
            { value: "legacy", label: "Legacy API" },
            { value: "replacement", label: "Replacement API" },
          ]}
        />
        <SelectField
          label="Kind"
          value={kind}
          onChange={setKind}
          options={[
            { value: "auto", label: "Detect" },
            { value: "openapi", label: "OpenAPI 3" },
            { value: "swagger", label: "Swagger 2" },
            { value: "json_schema", label: "JSON Schema" },
            { value: "fixtures", label: "Fixtures" },
            { value: "markdown", label: "Documentation" },
          ]}
        />
        <Button type="submit" tone="primary" disabled={action.busy || !chosen}>
          {action.busy ? "Importing…" : "Import"}
        </Button>
      </form>
      <p className="mt-3 text-xs text-muted">
        Specifications, JSON Schema, recorded request and response fixtures, and Markdown
        documentation. Credentials found in fixtures are redacted when the file is imported.
      </p>
      <ActionError error={action.error} />
    </Panel>
  );
}

function EndpointFacts({ endpointId }: { endpointId: string }) {
  const { path } = useProject();
  const facts = useApi<Page<Fact>>(path(`/endpoints/${endpointId}/facts`));
  if (facts.loading) return <Loading what="facts" />;
  if (facts.error) return <ErrorState error={facts.error} retry={facts.reload} />;
  if (!facts.data || facts.data.items.length === 0) {
    return <p className="text-sm text-muted">No facts were extracted for this endpoint.</p>;
  }
  return (
    <Table head={["Fact", "Subject", "Basis", "Source"]}>
      {facts.data.items.map((fact) => (
        <tr key={fact.id}>
          <td>{words(fact.fact_type)}</td>
          <td>
            <Mono>{fact.subject}</Mono>
          </td>
          <td>{fact.basis}</td>
          <td className="text-muted">
            {fact.evidence_file.filename} <Mono>{fact.locator}</Mono>
          </td>
        </tr>
      ))}
    </Table>
  );
}

function Endpoints() {
  const { path } = useProject();
  const endpoints = useApi<Page<Endpoint>>(path("/endpoints"));
  if (endpoints.loading) return <Loading what="endpoints" />;
  if (endpoints.error) return <ErrorState error={endpoints.error} retry={endpoints.reload} />;
  if (!endpoints.data || endpoints.data.items.length === 0) {
    return (
      <Empty title="No endpoints parsed yet">
        Import a specification, or fixtures, for either API.
      </Empty>
    );
  }
  return (
    <ul className="divide-y divide-line rounded border border-line bg-surface-1">
      {endpoints.data.items.map((endpoint) => (
        <li key={endpoint.id} className="px-4 py-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Tag>{endpoint.side}</Tag>
            <Mono>
              {endpoint.method} {endpoint.path_template}
            </Mono>
            <span className="text-sm text-muted">{endpoint.summary}</span>
            {endpoint.from_specification ? null : (
              <Tag tone="warn">seen only in fixtures</Tag>
            )}
          </div>
          <div className="mt-2">
            <Disclosure summary="Facts and where each one comes from">
              <EndpointFacts endpointId={endpoint.id} />
            </Disclosure>
          </div>
        </li>
      ))}
    </ul>
  );
}

function Fixtures() {
  const { path } = useProject();
  const fixtures = useApi<Page<Fixture>>(path("/fixtures"));
  if (fixtures.loading) return <Loading what="fixtures" />;
  if (fixtures.error) return <ErrorState error={fixtures.error} retry={fixtures.reload} />;
  if (!fixtures.data || fixtures.data.items.length === 0) {
    return (
      <Empty title="No fixtures yet">
        Fixtures are recorded requests and responses. They are what offline replay and live
        verification compare against.
      </Empty>
    );
  }
  return (
    <ul className="divide-y divide-line rounded border border-line bg-surface-1">
      {fixtures.data.items.map((fixture) => (
        <li key={fixture.id} className="px-4 py-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Tag>{fixture.side}</Tag>
            <span className="font-medium">{fixture.name}</span>
            <Mono>
              {fixture.request.method} {fixture.request.path}
            </Mono>
            <span className="text-sm text-muted">answered {fixture.expected_response.status}</span>
            {fixture.pair_with_name ? (
              <span className="text-xs text-muted">paired with “{fixture.pair_with_name}”</span>
            ) : null}
          </div>
          <div className="mt-2">
            <Disclosure summary="Recorded request and response">
              <div className="grid gap-3 md:grid-cols-2">
                <Code label="Request" value={fixture.request} />
                <Code label="Response" value={fixture.expected_response} />
              </div>
              {fixture.variable_fields.length ? (
                <p className="mt-2 text-xs text-muted">
                  Fields declared variable, ignored when comparing:{" "}
                  <Mono>{fixture.variable_fields.join(", ")}</Mono>
                </p>
              ) : null}
            </Disclosure>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function EvidenceVault() {
  const { project, path, reload } = useProject();
  const files = useApi<EvidenceList>(path("/evidence"));
  const missing = useApi<Page<MissingEvidence>>(path("/evidence/missing"));
  const latest = useApi<Reconstruction>(path("/reconstructions/latest"));
  const [tab, setTab] = useState<"files" | "endpoints" | "fixtures">("files");
  const [version, setVersion] = useState(0);
  const refresh = () => {
    files.reload();
    missing.reload();
    latest.reload();
    reload();
    setVersion((value) => value + 1);
  };
  const remove = useAction(refresh);

  return (
    <>
      <PageHeader
        title="Evidence vault"
        lead="Everything the reconstruction is allowed to rely on. Nothing is inferred from outside it."
      />

      {latest.data?.stale ? (
        <Notice tone="warn" title="The evidence has changed since the last reconstruction">
          Reconstruction {latest.data.sequence} used evidence version{" "}
          {latest.data.evidence_version}; the vault is now at version {project.evidence_version}.
          Its mappings and any verification results describe the older evidence.{" "}
          <Link href={`/projects/${project.id}/review`} className="text-accent hover:underline">
            Reconstruct again
          </Link>
        </Notice>
      ) : null}

      <Section title="Import evidence">
        <Upload onDone={refresh} />
      </Section>

      <Section
        title="What is in the vault"
        note={
          files.data
            ? `Evidence version ${files.data.evidence_version}. It increases every time a file is added or removed.`
            : undefined
        }
      >
        <Tabs
          label="Evidence views"
          value={tab}
          onChange={setTab}
          tabs={[
            { value: "files", label: "Files", count: files.data?.total },
            { value: "endpoints", label: "Parsed endpoints", count: project.evidence.endpoints },
            { value: "fixtures", label: "Fixtures", count: project.evidence.fixtures },
          ]}
        />
        {tab === "files" ? (
          <>
            {files.loading ? <Loading what="evidence files" /> : null}
            {files.error ? <ErrorState error={files.error} retry={files.reload} /> : null}
            {files.data && files.data.items.length === 0 ? (
              <Empty title="The vault is empty">
                Start with the legacy API&apos;s specification, then the replacement&apos;s, then
                any recorded requests and responses you have.
              </Empty>
            ) : null}
            {files.data && files.data.items.length > 0 ? (
              <Table head={["File", "Side", "Kind", "Parsed", "Facts", "Size", "Imported", ""]}>
                {files.data.items.map((file) => (
                  <tr key={file.id}>
                    <td>
                      <span className="font-medium">{file.filename}</span>
                      <span className="block text-xs text-muted">
                        sha256 <Mono>{file.sha256.slice(0, 16)}…</Mono>
                      </span>
                      {(file.parse_report.problems?.length ?? 0) +
                        (file.parse_report.warnings?.length ?? 0) >
                      0 ? (
                        <Disclosure summary="Parse report">
                          <Code value={file.parse_report} />
                        </Disclosure>
                      ) : null}
                    </td>
                    <td>{file.side}</td>
                    <td>{words(file.kind)}</td>
                    <td>
                      <StatusTag value={file.parse_status} />
                    </td>
                    <td>{file.fact_count}</td>
                    <td className="whitespace-nowrap">{bytes(file.size_bytes)}</td>
                    <td className="whitespace-nowrap text-muted">{dateTime(file.created_at)}</td>
                    <td>
                      <Confirm
                        label="Remove"
                        question={`Remove ${file.filename}? Reconstructions that used it become stale.`}
                        busy={remove.busy}
                        onConfirm={() => remove.run(() => api.delete(path(`/evidence/${file.id}`)))}
                      />
                    </td>
                  </tr>
                ))}
              </Table>
            ) : null}
            <ActionError error={remove.error} />
          </>
        ) : null}
        {tab === "endpoints" ? <Endpoints key={version} /> : null}
        {tab === "fixtures" ? <Fixtures key={version} /> : null}
      </Section>

      <Section
        title="Missing evidence"
        note="Behaviour the specifications mention but nothing demonstrates. These stay unresolved in verification until evidence is added."
      >
        {missing.loading ? <Loading what="missing evidence" /> : null}
        {missing.error ? <ErrorState error={missing.error} retry={missing.reload} /> : null}
        {missing.data && missing.data.items.length === 0 ? (
          <Empty title="Nothing is reported missing">
            {project.evidence.files === 0
              ? "Import evidence first."
              : "Every documented status has at least one recorded example."}
          </Empty>
        ) : null}
        {missing.data && missing.data.items.length > 0 ? (
          <ul className="divide-y divide-line rounded border border-line bg-surface-1 text-sm">
            {missing.data.items.map((item, index) => (
              <li key={`${item.code}-${index}`} className="flex flex-wrap gap-x-3 px-4 py-2">
                <Tag tone="warn">{words(item.code)}</Tag>
                <span>{item.message}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </Section>
    </>
  );
}
