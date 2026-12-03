"use client";

import Link from "next/link";

import { useProject } from "@/components/ProjectContext";
import {
  Empty,
  ErrorState,
  Facts,
  Loading,
  Mono,
  PageHeader,
  Panel,
  Section,
  StatusTag,
  Table,
} from "@/components/ui";
import { dateTime, pretty } from "@/lib/format";
import type { Activity, Page } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const STEP_SCREEN: Record<string, string> = {
  legacy_specification: "evidence",
  replacement_specification: "evidence",
  fixtures: "evidence",
  reconstruction: "review",
  adapter: "adapter",
  verification: "verification",
  runtime: "runtime",
};

export default function Overview() {
  const { project, path } = useProject();
  const activity = useApi<Page<Activity>>(path("/activity"), { limit: 15 });
  const next = project.workflow.find((step) => !step.complete && step.available);
  const base = `/projects/${project.id}`;

  return (
    <>
      <PageHeader title="Overview" lead={project.description || undefined} />

      <Section title="Next step">
        <Panel>
          {next ? (
            <p>
              <Link
                href={`${base}/${STEP_SCREEN[next.key] ?? ""}`}
                className="font-medium text-accent hover:underline"
              >
                {next.title}
              </Link>
            </p>
          ) : (
            <p>Every workflow step is complete.</p>
          )}
          <ol className="mt-4 grid gap-2 sm:grid-cols-2">
            {project.workflow.map((step, index) => (
              <li key={step.key} className="flex items-baseline gap-3 text-sm">
                <span aria-hidden="true" className="font-mono text-xs text-muted">
                  {index + 1}
                </span>
                <span className="min-w-0 flex-1">{step.title}</span>
                <StatusTag
                  value={step.complete ? "completed" : step.available ? "to_do" : "blocked"}
                />
              </li>
            ))}
          </ol>
        </Panel>
      </Section>

      <Section title="Project">
        <Panel>
          <Facts
            items={[
              ["Status", <StatusTag key="s" value={project.status} />],
              ["Legacy API", project.legacy_name],
              ["Replacement API", project.replacement_name],
              [
                "Replacement base URL",
                project.replacement_base_url ? (
                  <Mono key="u">{project.replacement_base_url}</Mono>
                ) : (
                  "Not set"
                ),
              ],
              ["Evidence version", String(project.evidence_version)],
              [
                "Evidence",
                `${project.evidence.files} files (${project.evidence.legacy_files} legacy, ` +
                  `${project.evidence.replacement_files} replacement, ` +
                  `${project.evidence.failed_files} failed to parse), ` +
                  `${project.evidence.endpoints} endpoints, ${project.evidence.fixtures} fixtures`,
              ],
              ["Created", dateTime(project.created_at)],
            ]}
          />
        </Panel>
      </Section>

      <Section title="Recent activity" note="The audit log of changes made to this project.">
        {activity.loading ? <Loading what="activity" /> : null}
        {activity.error ? <ErrorState error={activity.error} retry={activity.reload} /> : null}
        {activity.data && activity.data.items.length === 0 ? (
          <Empty title="Nothing has happened yet">Import evidence to begin.</Empty>
        ) : null}
        {activity.data && activity.data.items.length > 0 ? (
          <>
            <Table head={["When", "Who", "Action", "Details"]}>
              {activity.data.items.map((item) => (
                <tr key={item.id}>
                  <td className="whitespace-nowrap text-muted">{dateTime(item.created_at)}</td>
                  <td>{item.actor}</td>
                  <td>
                    <Mono>{item.action}</Mono>
                  </td>
                  <td className="text-muted">
                    <Mono>
                      {Object.keys(item.metadata).length ? pretty(item.metadata) : ""}
                    </Mono>
                  </td>
                </tr>
              ))}
            </Table>
            <p className="mt-2 text-xs text-muted">
              Showing {activity.data.items.length} of {activity.data.total} entries.
            </p>
          </>
        ) : null}
      </Section>
    </>
  );
}
