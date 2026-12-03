"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { ProjectContext } from "@/components/ProjectContext";
import { ErrorState, Loading, Tag } from "@/components/ui";
import { projectPath } from "@/lib/api";
import type { Project } from "@/lib/types";
import { useApi } from "@/lib/useApi";

// Each workflow step, as the backend reports it, opens the screen where it is done.
const STEP_SCREEN: Record<string, string> = {
  legacy_specification: "evidence",
  replacement_specification: "evidence",
  fixtures: "evidence",
  reconstruction: "review",
  adapter: "adapter",
  verification: "verification",
  runtime: "runtime",
};

const SCREENS: [string, string][] = [
  ["", "Overview"],
  ["evidence", "Evidence vault"],
  ["review", "Comparison and review"],
  ["adapter", "Adapter"],
  ["verification", "Verification"],
  ["runtime", "Runtime"],
  ["settings", "Settings"],
];

export default function Workspace({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const pathname = usePathname();
  const loaded = useApi<Project>(projectPath(id));
  const base = `/projects/${id}`;

  if (loaded.loading && !loaded.data) {
    return (
      <div className="px-6 py-8">
        <Loading what="the project" />
      </div>
    );
  }
  if (loaded.error && !loaded.data) {
    return (
      <div className="mx-auto max-w-2xl px-6 py-8">
        <ErrorState error={loaded.error} retry={loaded.reload} />
        <Link href="/projects" className="text-sm text-accent hover:underline">
          Back to projects
        </Link>
      </div>
    );
  }
  const project = loaded.data;
  if (!project) return null;
  const current = pathname.slice(base.length).split("/")[1] ?? "";

  return (
    <ProjectContext.Provider value={{ project, reload: loaded.reload }}>
      <div className="lg:grid lg:grid-cols-[17rem_1fr]">
        <aside className="border-b border-line px-4 py-5 lg:min-h-[calc(100vh-3.25rem)] lg:border-b-0 lg:border-r">
          <p className="font-medium">{project.name}</p>
          <p className="mt-0.5 text-sm text-muted">
            {project.legacy_name} through {project.replacement_name}
          </p>
          {project.is_demo ? (
            <p className="mt-2">
              <Tag tone="accent">Demo data</Tag>
            </p>
          ) : null}

          <nav aria-label="Workspace" className="mt-5">
            <ul className="flex flex-wrap gap-x-1 gap-y-0.5 lg:flex-col">
              {SCREENS.map(([slug, label]) => {
                const active = slug === current;
                return (
                  <li key={slug}>
                    <Link
                      href={slug ? `${base}/${slug}` : base}
                      aria-current={active ? "page" : undefined}
                      className={`block rounded px-2 py-1.5 text-sm ${
                        active ? "bg-surface-2 text-text" : "text-muted hover:text-text"
                      }`}
                    >
                      {label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>

          <div className="mt-6 hidden lg:block">
            <h2 className="text-xs text-muted">Workflow</h2>
            <ol className="mt-2 space-y-2">
              {project.workflow.map((step, index) => (
                <li key={step.key} className="flex gap-2 text-sm">
                  <span aria-hidden="true" className="w-4 shrink-0 font-mono text-xs leading-5 text-muted">
                    {index + 1}
                  </span>
                  <span className="min-w-0">
                    <Link
                      href={`${base}/${STEP_SCREEN[step.key] ?? ""}`}
                      className={step.available ? "hover:underline" : "text-muted hover:underline"}
                    >
                      {step.title}
                    </Link>
                    <span className="block text-xs text-muted">
                      {step.complete ? "Done" : (step.blocked_by ?? "To do")}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </aside>
        <main className="min-w-0 px-4 py-6 sm:px-8">{children}</main>
      </div>
    </ProjectContext.Provider>
  );
}
