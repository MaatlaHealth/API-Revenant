"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { useState } from "react";

import {
  ActionError,
  Button,
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Panel,
  StatusTag,
  Tag,
  TextField,
} from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Page, Project } from "@/lib/types";
import { useAction, useApi } from "@/lib/useApi";

function CreateProject({ onDone }: { onDone: (project: Project) => void }) {
  const [name, setName] = useState("");
  const [legacy, setLegacy] = useState("");
  const [replacement, setReplacement] = useState("");
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const action = useAction();

  async function submit(event: FormEvent) {
    event.preventDefault();
    await action.run(async () => {
      const created = await api.post<Project>("/api/v1/projects", {
        name,
        legacy_name: legacy,
        replacement_name: replacement,
        description,
        replacement_base_url: url.trim() || null,
      });
      onDone(created);
    });
  }

  return (
    <Panel>
      <h2 className="text-lg font-medium">New project</h2>
      <form onSubmit={submit} className="mt-4 grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <TextField label="Project name" value={name} onChange={setName} required />
        </div>
        <TextField
          label="Legacy API"
          hint="The API that was discontinued or changed."
          value={legacy}
          onChange={setLegacy}
          required
        />
        <TextField
          label="Replacement API"
          hint="The API that requests will be translated to."
          value={replacement}
          onChange={setReplacement}
          required
        />
        <div className="sm:col-span-2">
          <TextField
            label="Replacement base URL (optional)"
            hint="Where the runtime will send translated requests. You can set it later."
            type="url"
            placeholder="https://api.example.com"
            value={url}
            onChange={setUrl}
            mono
          />
        </div>
        <div className="sm:col-span-2">
          <TextField
            label="Description (optional)"
            value={description}
            onChange={setDescription}
            rows={2}
          />
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" tone="primary" disabled={action.busy}>
            {action.busy ? "Creating…" : "Create project"}
          </Button>
          <ActionError error={action.error} />
        </div>
      </form>
    </Panel>
  );
}

export default function Projects() {
  const router = useRouter();
  const projects = useApi<Page<Project>>("/api/v1/projects", { limit: 200 });
  const [creating, setCreating] = useState(false);
  const seed = useAction();
  const open = (project: Project) => router.push(`/projects/${project.id}`);
  const hasDemo = projects.data?.items.some((item) => item.is_demo) ?? false;

  return (
    <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <PageHeader
        title="Projects"
        lead="One project is one legacy API being served through one replacement."
        actions={
          <>
            <Button tone="primary" onClick={() => setCreating((value) => !value)}>
              {creating ? "Close the form" : "New project"}
            </Button>
            <Button
              disabled={seed.busy || projects.loading}
              disabledReason={hasDemo ? "The demonstration project already exists." : null}
              onClick={() =>
                seed.run(async () => open(await api.post<Project>("/api/v1/demo/seed")))
              }
            >
              {seed.busy ? "Loading…" : "Load the demonstration"}
            </Button>
          </>
        }
      />
      <ActionError error={seed.error} />
      {creating ? (
        <div className="mb-8">
          <CreateProject onDone={open} />
        </div>
      ) : null}

      {projects.loading ? <Loading what="projects" /> : null}
      {projects.error ? <ErrorState error={projects.error} retry={projects.reload} /> : null}
      {projects.data && projects.data.items.length === 0 ? (
        <Empty title="No projects yet">
          Create a project and import its evidence, or load the demonstration: a fictional
          payments API (GravePay) served through its fictional replacement (NovaPay).
        </Empty>
      ) : null}
      {projects.data && projects.data.items.length > 0 ? (
        <ul className="divide-y divide-line rounded border border-line bg-surface-1">
          {projects.data.items.map((project) => {
            const done = project.workflow.filter((step) => step.complete).length;
            return (
              <li key={project.id}>
                <Link
                  href={`/projects/${project.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-surface-2"
                >
                  <span className="min-w-0">
                    <span className="flex flex-wrap items-center gap-2 font-medium">
                      {project.name}
                      {project.is_demo ? <Tag tone="accent">Demo data</Tag> : null}
                    </span>
                    <span className="block text-sm text-muted">
                      {project.legacy_name} served through {project.replacement_name}
                    </span>
                  </span>
                  <span className="flex items-center gap-4 text-sm text-muted">
                    <span>
                      {done} of {project.workflow.length} steps
                    </span>
                    <StatusTag value={project.status} />
                    <span className="hidden sm:inline">{dateTime(project.updated_at)}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      ) : null}
    </main>
  );
}
