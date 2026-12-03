"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";
import { useId, useState } from "react";

import type { ApiError } from "@/lib/api";
import { EFFECT_LABEL, pretty, words } from "@/lib/format";
import type { Confidence, Effect } from "@/lib/types";

function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

// ---- actions ---------------------------------------------------------------------------

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: "primary" | "quiet" | "danger";
  // Shown under a disabled control, so it is never disabled without a reason.
  disabledReason?: string | null;
}

export function Button({ tone = "quiet", disabledReason, className, ...rest }: ButtonProps) {
  const reasonId = useId();
  const disabled = rest.disabled || Boolean(disabledReason);
  const tones = {
    primary: "bg-accent text-accent-ink hover:brightness-110 font-medium",
    quiet: "border border-line bg-surface-2 text-text hover:border-muted",
    danger: "border border-bad/60 text-bad hover:bg-bad/10",
  } as const;
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <button
        type="button"
        {...rest}
        disabled={disabled}
        aria-describedby={disabledReason ? reasonId : undefined}
        className={cx(
          "inline-flex min-h-9 items-center gap-2 rounded px-3 py-1.5 text-sm transition-colors",
          "disabled:cursor-not-allowed disabled:opacity-50",
          tones[tone],
          className,
        )}
      />
      {disabledReason ? (
        <span id={reasonId} className="max-w-xs text-xs text-muted">
          {disabledReason}
        </span>
      ) : null}
    </span>
  );
}

// ---- status marks: never colour alone --------------------------------------------------

function Glyph({ kind }: { kind: "full" | "half" | "hollow" }) {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" className="shrink-0">
      <rect
        x="0.75"
        y="0.75"
        width="8.5"
        height="8.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeDasharray={kind === "hollow" ? "2 1.5" : undefined}
      />
      {kind === "full" ? <rect x="0" y="0" width="10" height="10" fill="currentColor" /> : null}
      {kind === "half" ? <rect x="0" y="0" width="5" height="10" fill="currentColor" /> : null}
    </svg>
  );
}

export function ConfidenceMark({ value }: { value: Confidence | "unknown" }) {
  const look = {
    observed: { glyph: "full", label: "Observed", colour: "text-text" },
    inferred: { glyph: "half", label: "Inferred", colour: "text-accent" },
    unknown: { glyph: "hollow", label: "Unknown", colour: "text-warn" },
  } as const;
  const item = look[value];
  return (
    <span className={cx("inline-flex items-center gap-1.5 whitespace-nowrap text-xs", item.colour)}>
      <Glyph kind={item.glyph} />
      {item.label}
    </span>
  );
}

export function EffectMark({ value }: { value: Effect | null }) {
  if (value === null) return <span className="text-xs text-muted">no traffic</span>;
  const look = {
    read_only: { glyph: "full", colour: "text-text" },
    state_changing: { glyph: "half", colour: "text-warn" },
    unknown: { glyph: "hollow", colour: "text-warn" },
  } as const;
  return (
    <span
      className={cx("inline-flex items-center gap-1.5 whitespace-nowrap text-xs", look[value].colour)}
    >
      <Glyph kind={look[value].glyph} />
      {EFFECT_LABEL[value]}
    </span>
  );
}

const TONES = {
  neutral: "border-line text-muted",
  ok: "border-ok/50 text-ok",
  bad: "border-bad/60 text-bad",
  warn: "border-warn/60 text-warn",
  accent: "border-accent/50 text-accent",
} as const;
export type Tone = keyof typeof TONES;

export function Tag({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  return (
    <span
      className={cx("inline-block whitespace-nowrap rounded-sm border px-1.5 text-xs", TONES[tone])}
    >
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, Tone> = {
  passed: "ok",
  approved: "ok",
  active: "ok",
  verified: "ok",
  completed: "ok",
  running: "ok",
  parsed: "ok",
  ok: "ok",
  held: "ok",
  ready: "ok",
  failed: "bad",
  rejected: "bad",
  errored: "bad",
  error: "bad",
  blocking: "bad",
  proposed: "accent",
  queued: "accent",
  unresolved: "warn",
  skipped: "warn",
  not_executed: "warn",
  stale: "warn",
  advisory: "warn",
  accepted_risk: "warn",
};

export function StatusTag({ value }: { value: string | null | undefined }) {
  if (!value) return <Tag>none</Tag>;
  return <Tag tone={STATUS_TONE[value] ?? "neutral"}>{words(value)}</Tag>;
}

// ---- layout ----------------------------------------------------------------------------

export function PageHeader({
  title,
  lead,
  actions,
}: {
  title: string;
  lead?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-xl font-semibold">{title}</h1>
        {lead ? <p className="mt-1 text-muted">{lead}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-start gap-2">{actions}</div> : null}
    </header>
  );
}

export function Section({
  title,
  note,
  actions,
  children,
}: {
  title: string;
  note?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="mb-8">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-2xl">
          <h2 className="text-lg font-medium">{title}</h2>
          {note ? <p className="text-sm text-muted">{note}</p> : null}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Panel({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cx("rounded border border-line bg-surface-1 p-4", className)}>{children}</div>
  );
}

export function Notice({
  tone = "neutral",
  title,
  children,
}: {
  tone?: Tone;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className={cx("mb-4 rounded border-l-2 bg-surface-1 px-4 py-3 text-sm", TONES[tone])}
    >
      <p className="font-medium">{title}</p>
      {children ? <div className="mt-1 text-text">{children}</div> : null}
    </div>
  );
}

// ---- the four states of a data view -----------------------------------------------------

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="py-6 text-sm text-muted">
      Loading {what}…
    </p>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded border border-dashed border-line px-4 py-6 text-sm">
      <p className="font-medium">{title}</p>
      {children ? <div className="mt-1 text-muted">{children}</div> : null}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: ApiError; retry?: () => void }) {
  return (
    <Notice tone="bad" title={error.unreachable ? "Backend unreachable" : "Request failed"}>
      <p>{error.message}</p>
      <p className="mt-1 font-mono text-xs text-muted">
        {error.code}
        {error.status ? ` (HTTP ${error.status})` : ""}
      </p>
      {retry ? (
        <div className="mt-2">
          <Button onClick={retry}>Try again</Button>
        </div>
      ) : null}
    </Notice>
  );
}

export function ActionError({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="mt-2 text-sm text-bad">
      {error.message} <span className="font-mono text-xs text-muted">{error.code}</span>
    </p>
  );
}

// ---- data ------------------------------------------------------------------------------

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded border border-line">
      <table className="w-full border-collapse text-left text-sm">
        <thead className="bg-surface-2 text-xs text-muted">
          <tr>
            {head.map((label) => (
              <th key={label} scope="col" className="whitespace-nowrap px-3 py-2 font-medium">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line bg-surface-1 [&_td]:px-3 [&_td]:py-2 [&_td]:align-top">
          {children}
        </tbody>
      </table>
    </div>
  );
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono text-[0.8125rem] [overflow-wrap:break-word]">{children}</span>;
}

// Evidence content is always rendered as text inside <pre>, never as HTML.
export function Code({ value, label }: { value: unknown; label?: string }) {
  return (
    <figure className="min-w-0">
      {label ? <figcaption className="mb-1 text-xs text-muted">{label}</figcaption> : null}
      <pre className="max-h-80 overflow-auto rounded border border-line bg-ink p-3 font-mono text-xs leading-5">
        {pretty(value)}
      </pre>
    </figure>
  );
}

export function Disclosure({ summary, children }: { summary: ReactNode; children: ReactNode }) {
  return (
    <details className="group">
      <summary className="cursor-pointer text-sm text-accent hover:underline">{summary}</summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(8rem,auto)_1fr] gap-x-4 gap-y-1 text-sm">
      {items.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-muted">{name}</dt>
          <dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// ---- forms -----------------------------------------------------------------------------

const INPUT =
  "w-full rounded border border-line bg-ink px-2.5 py-1.5 text-sm placeholder:text-muted/70";

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string, hintId: string | undefined) => ReactNode;
}) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children(id, hintId)}
      {hint ? (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

interface TextProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  hint?: string;
  type?: "text" | "password" | "url";
  required?: boolean;
  placeholder?: string;
  mono?: boolean;
  rows?: number;
  autoComplete?: string;
}

export function TextField({ label, value, onChange, hint, rows, mono, ...rest }: TextProps) {
  return (
    <Field label={label} hint={hint}>
      {(id, hintId) =>
        rows ? (
          <textarea
            id={id}
            aria-describedby={hintId}
            rows={rows}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            required={rest.required}
            placeholder={rest.placeholder}
            spellCheck={false}
            className={cx(INPUT, mono && "font-mono text-xs")}
          />
        ) : (
          <input
            id={id}
            aria-describedby={hintId}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            type={rest.type ?? "text"}
            required={rest.required}
            placeholder={rest.placeholder}
            autoComplete={rest.autoComplete ?? "off"}
            spellCheck={false}
            className={cx(INPUT, mono && "font-mono")}
          />
        )
      }
    </Field>
  );
}

export function SelectField<T extends string>({
  label,
  value,
  onChange,
  options,
  hint,
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  hint?: string;
}) {
  return (
    <Field label={label} hint={hint}>
      {(id, hintId) => (
        <select
          id={id}
          aria-describedby={hintId}
          value={value}
          onChange={(event) => onChange(event.target.value as T)}
          className={INPUT}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

export function Switch({
  label,
  checked,
  onChange,
  hint,
  disabled,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  hint?: ReactNode;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-describedby={hint ? `${id}-hint` : undefined}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cx(
          "relative mt-0.5 h-5 w-9 shrink-0 rounded-full border transition-colors",
          "disabled:cursor-not-allowed disabled:opacity-50",
          checked ? "border-accent bg-accent" : "border-muted bg-ink",
        )}
      >
        <span
          className={cx(
            "absolute top-0.5 h-3.5 w-3.5 rounded-full transition-all",
            checked ? "left-[1.125rem] bg-accent-ink" : "left-0.5 bg-muted",
          )}
        />
      </button>
      <div>
        <label htmlFor={id} className="text-sm font-medium">
          {label} <span className="font-normal text-muted">({checked ? "on" : "off"})</span>
        </label>
        {hint ? (
          <div id={`${id}-hint`} className="text-xs text-muted">
            {hint}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function Tabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
}: {
  label: string;
  tabs: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="tablist" aria-label={label} className="mb-5 flex flex-wrap gap-1 border-b border-line">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          type="button"
          role="tab"
          aria-selected={tab.value === value}
          onClick={() => onChange(tab.value)}
          className={cx(
            "-mb-px border-b-2 px-3 py-2 text-sm",
            tab.value === value
              ? "border-accent text-text"
              : "border-transparent text-muted hover:text-text",
          )}
        >
          {tab.label}
          {tab.count !== undefined ? <span className="ml-1.5 text-xs">{tab.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

// A destructive or consequential action asks once, inline, before it runs.
export function Confirm({
  label,
  question,
  onConfirm,
  tone = "danger",
  busy,
}: {
  label: string;
  question: string;
  onConfirm: () => void;
  tone?: "danger" | "quiet" | "primary";
  busy?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button tone={tone} onClick={() => setAsking(true)} disabled={busy}>
        {label}
      </Button>
    );
  }
  return (
    <span className="inline-flex flex-wrap items-center gap-2 text-sm">
      <span>{question}</span>
      <Button
        tone={tone}
        disabled={busy}
        onClick={() => {
          setAsking(false);
          onConfirm();
        }}
      >
        {label}
      </Button>
      <Button onClick={() => setAsking(false)}>Cancel</Button>
    </span>
  );
}
