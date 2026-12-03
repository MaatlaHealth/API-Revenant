"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useProject } from "@/components/ProjectContext";
import {
  ActionError,
  Button,
  Confirm,
  Empty,
  ErrorState,
  Facts,
  Loading,
  Mono,
  Notice,
  PageHeader,
  Panel,
  Section,
  StatusTag,
  Table,
  TextField,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { InboundKey, OutboundCredential, Page, Runtime } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

function ProjectForm() {
  const { project, path, reload } = useProject();
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);
  const [legacy, setLegacy] = useState(project.legacy_name);
  const [replacement, setReplacement] = useState(project.replacement_name);
  const [url, setUrl] = useState(project.replacement_base_url ?? "");
  const [saved, setSaved] = useState(false);
  const action = useAction(reload);
  return (
    <Panel>
      <div className="grid gap-4 md:grid-cols-2">
        <TextField label="Project name" value={name} onChange={setName} required />
        <TextField
          label="Replacement base URL"
          hint="Checked against the outbound safety rules when saved. Takes effect in the next compiled adapter."
          type="url"
          value={url}
          onChange={setUrl}
          mono
        />
        <TextField label="Legacy API" value={legacy} onChange={setLegacy} required />
        <TextField label="Replacement API" value={replacement} onChange={setReplacement} required />
        <div className="md:col-span-2">
          <TextField label="Description" value={description} onChange={setDescription} rows={2} />
        </div>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button
          tone="primary"
          disabled={action.busy}
          onClick={async () => {
            setSaved(false);
            setSaved(
              await action.run(() =>
                api.patch(path(), {
                  name,
                  description,
                  legacy_name: legacy,
                  replacement_name: replacement,
                  replacement_base_url: url.trim() || null,
                }),
              ),
            );
          }}
        >
          Save changes
        </Button>
        {saved ? (
          <span role="status" className="text-sm text-ok">
            Saved
          </span>
        ) : null}
      </div>
      <ActionError error={action.error} />
    </Panel>
  );
}

function InboundKeys() {
  const { path } = useProject();
  const keys = useApi<Page<InboundKey>>(path("/credentials/inbound"));
  const [label, setLabel] = useState("");
  const [value, setValue] = useState("");
  const [created, setCreated] = useState<InboundKey | null>(null);
  const action = useAction(keys.reload);

  async function add() {
    setCreated(null);
    await action.run(async () => {
      const key = await api.post<InboundKey>(path("/credentials/inbound"), {
        label,
        value: value || null,
      });
      // The value is returned once, only when the server generated it.
      if (key.generated_value) setCreated(key);
      setLabel("");
      setValue("");
    });
  }

  return (
    <>
      {created ? (
        <Notice tone="accent" title={`Key “${created.label}” was created`}>
          <p>Copy it now. It is stored only as a hash and cannot be shown again.</p>
          <p className="mt-2">
            <Mono>{created.generated_value}</Mono>
          </p>
          <div className="mt-2">
            <Button onClick={() => setCreated(null)}>I have copied it</Button>
          </div>
        </Notice>
      ) : null}
      <Panel className="mb-4">
        <div className="grid gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
          <TextField
            label="Label"
            hint="For example the name of the client that will present it."
            value={label}
            onChange={setLabel}
          />
          <TextField
            label="Existing key (optional)"
            hint="Enter the key your legacy clients already send, so they need no change. Leave empty to generate one."
            type="password"
            value={value}
            onChange={setValue}
          />
          <Button
            tone="primary"
            disabled={action.busy}
            disabledReason={label.trim() ? null : "Give the key a label."}
            onClick={add}
          >
            Add key
          </Button>
        </div>
        <ActionError error={action.error} />
      </Panel>
      {keys.loading ? <Loading what="inbound keys" /> : null}
      {keys.error ? <ErrorState error={keys.error} retry={keys.reload} /> : null}
      {keys.data && keys.data.items.length === 0 ? (
        <Empty title="No inbound keys">
          Until a key is added, the runtime rejects every legacy request.
        </Empty>
      ) : null}
      {keys.data && keys.data.items.length > 0 ? (
        <Table head={["Label", "Status", "Added", "Revoked", ""]}>
          {keys.data.items.map((key) => (
            <tr key={key.id}>
              <td>{key.label}</td>
              <td>
                <StatusTag value={key.status} />
              </td>
              <td className="text-muted">{dateTime(key.created_at)}</td>
              <td className="text-muted">{key.revoked_at ? dateTime(key.revoked_at) : ""}</td>
              <td>
                {key.status === "active" ? (
                  <Confirm
                    label="Revoke"
                    question={`Revoke “${key.label}”? Clients using it are rejected from the next request.`}
                    busy={action.busy}
                    onConfirm={() =>
                      action.run(() => api.post(path(`/credentials/inbound/${key.id}/revoke`)))
                    }
                  />
                ) : null}
              </td>
            </tr>
          ))}
        </Table>
      ) : null}
    </>
  );
}

function OutboundCredentials() {
  const { path } = useProject();
  const credentials = useApi<Page<OutboundCredential>>(path("/credentials/outbound"));
  const [name, setName] = useState("replacement_credential");
  const [value, setValue] = useState("");
  const action = useAction(credentials.reload);
  const names = [...new Set(credentials.data?.items.map((item) => item.name) ?? [])];

  return (
    <>
      <Panel className="mb-4">
        <div className="grid gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
          <TextField
            label="Credential name"
            hint="The name the adapter refers to. The demonstration uses replacement_credential."
            value={name}
            onChange={setName}
            mono
          />
          <TextField
            label="New value"
            hint="Stored encrypted. It cannot be read back here or through the API."
            type="password"
            value={value}
            onChange={setValue}
          />
          <Button
            tone="primary"
            disabled={action.busy}
            disabledReason={name.trim() && value ? null : "Enter a name and a value."}
            onClick={async () => {
              const ok = await action.run(() =>
                api.put(path(`/credentials/outbound/${encodeURIComponent(name.trim())}`), { value }),
              );
              if (ok) setValue("");
            }}
          >
            {names.includes(name.trim()) ? "Rotate" : "Store"}
          </Button>
        </div>
        <p className="mt-3 text-xs text-muted">
          Storing a value for an existing name creates a new version and makes it the active
          one. The previous version is kept so that you can roll back.
        </p>
        <ActionError error={action.error} />
      </Panel>
      {credentials.loading ? <Loading what="outbound credentials" /> : null}
      {credentials.error ? (
        <ErrorState error={credentials.error} retry={credentials.reload} />
      ) : null}
      {credentials.data && credentials.data.items.length === 0 ? (
        <Empty title="No outbound credentials">
          The runtime needs the replacement API&apos;s credential before it can call it.
        </Empty>
      ) : null}
      {credentials.data && credentials.data.items.length > 0 ? (
        <Table head={["Name", "Version", "Status", "Stored", "Retired", ""]}>
          {credentials.data.items.map((item) => (
            <tr key={`${item.name}-${item.version}`}>
              <td>
                <Mono>{item.name}</Mono>
              </td>
              <td>{item.version}</td>
              <td>
                <StatusTag value={item.status} />
              </td>
              <td className="text-muted">{dateTime(item.created_at)}</td>
              <td className="text-muted">{item.retired_at ? dateTime(item.retired_at) : ""}</td>
              <td>
                <span className="flex flex-wrap gap-2">
                  {item.status === "active" && item.version > 1 ? (
                    <Confirm
                      tone="quiet"
                      label="Roll back"
                      question={`Make the previous version of ${item.name} active again?`}
                      busy={action.busy}
                      onConfirm={() =>
                        action.run(() =>
                          api.post(
                            path(`/credentials/outbound/${encodeURIComponent(item.name)}/rollback`),
                          ),
                        )
                      }
                    />
                  ) : null}
                  {item.status !== "active" && !item.retired_at ? (
                    <Confirm
                      label="Retire"
                      question={`Retire version ${item.version}? It can no longer be rolled back to.`}
                      busy={action.busy}
                      onConfirm={() =>
                        action.run(() =>
                          api.post(
                            path(
                              `/credentials/outbound/${encodeURIComponent(item.name)}/versions/${item.version}/retire`,
                            ),
                          ),
                        )
                      }
                    />
                  ) : null}
                </span>
              </td>
            </tr>
          ))}
        </Table>
      ) : null}
    </>
  );
}

function LegacyHosts() {
  const { path } = useProject();
  const runtime = useApi<Runtime>(path("/runtime"));
  const [draft, setDraft] = useState<string | null>(null);
  const action = useAction(() => {
    setDraft(null);
    runtime.reload();
  });
  if (runtime.loading) return <Loading what="runtime configuration" />;
  if (runtime.error) return <ErrorState error={runtime.error} retry={runtime.reload} />;
  const data = runtime.data;
  if (!data) return null;
  const text = draft ?? data.legacy_hosts.join("\n");
  return (
    <Panel>
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <TextField
            label="Legacy hostnames"
            hint="One per line. Requests arriving with one of these Host headers are served as the legacy API, so a client can keep its original hostname once DNS points here."
            value={text}
            onChange={setDraft}
            rows={4}
            mono
          />
          <div className="mt-3">
            <Button
              tone="primary"
              disabled={action.busy || draft === null}
              onClick={() =>
                action.run(() =>
                  api.patch(path("/runtime"), {
                    legacy_hosts: text
                      .split("\n")
                      .map((line) => line.trim())
                      .filter(Boolean),
                  }),
                )
              }
            >
              Save hostnames
            </Button>
          </div>
          <ActionError error={action.error} />
        </div>
        <div>
          <h3 className="mb-2 text-sm font-medium">Runtime configuration</h3>
          <Facts
            items={[
              ["Path entry", <Mono key="p">{data.path_entry}</Mono>],
              ["Request lifetime", `${data.health.requests.lifetime_seconds} s in total`],
              ["Trace queue capacity", String(data.health.traces.queue_capacity)],
            ]}
          />
          <p className="mt-2 text-xs text-muted">
            The request lifetime and trace queue are set for the whole backend through its
            environment. They cannot be changed per project.
          </p>
        </div>
      </div>
    </Panel>
  );
}

export default function Settings() {
  const { project, path } = useProject();
  const router = useRouter();
  const remove = useAction(() => router.push("/projects"));
  return (
    <>
      <PageHeader title="Settings" />
      <Section title="Project">
        <ProjectForm />
      </Section>
      <Section
        title="Inbound keys"
        note="What legacy clients present to the runtime. Keys are stored as hashes; several can be active at once, so rotation needs no downtime."
      >
        <InboundKeys />
      </Section>
      <Section
        title="Outbound credentials"
        note="What the runtime presents to the replacement API. The legacy key is never forwarded."
      >
        <OutboundCredentials />
      </Section>
      <Section title="Legacy hosts and runtime">
        <LegacyHosts />
      </Section>
      <Section title="Delete this project">
        <Panel>
          <p className="mb-3 max-w-2xl text-sm text-muted">
            Removes the project with its evidence, reconstructions, adapters, credentials,
            verification runs and stored events. This cannot be undone.
          </p>
          <Confirm
            label="Delete project"
            question={`Permanently delete “${project.name}”?`}
            busy={remove.busy}
            onConfirm={() => remove.run(() => api.delete(path()))}
          />
          <ActionError error={remove.error} />
        </Panel>
      </Section>
    </>
  );
}
