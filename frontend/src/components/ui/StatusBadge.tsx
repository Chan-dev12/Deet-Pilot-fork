// Status is ALWAYS shown as icon + text, never colour alone (AGENTS.md §8).
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  CircleDashed,
  CircleDot,
  Clock,
  FileCheck2,
  HelpCircle,
  Loader2,
  Lock,
  MinusCircle,
  Send,
  ShieldCheck,
  Undo2,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { humanize } from "@/lib/format";
import { Badge, type Tone } from "./Badge";

interface StatusDef {
  tone: Tone;
  icon: LucideIcon;
  label: string;
  spin?: boolean;
}

const s = (tone: Tone, icon: LucideIcon, label: string, spin = false): StatusDef => ({
  tone,
  icon,
  label,
  spin,
});

/** Known status vocabularies from api.md. Unknown values fall back to a neutral humanised label. */
export const STATUS_KINDS = {
  classification: {
    compliant: s("ok", CheckCircle2, "Compliant"),
    deviating: s("bad", XCircle, "Deviating"),
    unclear: s("warn", HelpCircle, "Unclear"),
    missing: s("neutral", MinusCircle, "Missing"),
  },
  workflow: {
    completed: s("ok", CheckCircle2, "Completed"),
    active: s("accent", CircleDot, "Active"),
    pending: s("neutral", CircleDashed, "Pending"),
    blocked: s("bad", Ban, "Blocked"),
  },
  document: {
    uploaded: s("neutral", Clock, "Uploaded"),
    processing: s("accent", Loader2, "Processing", true),
    processed: s("ok", CheckCircle2, "Processed"),
    failed: s("bad", XCircle, "Failed"),
    replaced: s("neutral", Undo2, "Replaced"),
    deleted: s("neutral", MinusCircle, "Removed"),
  },
  job: {
    queued: s("neutral", Clock, "Queued"),
    running: s("accent", Loader2, "Running", true),
    succeeded: s("ok", CheckCircle2, "Succeeded"),
    failed: s("bad", XCircle, "Failed"),
  },
  revision: {
    draft: s("warn", CircleDashed, "Draft"),
    in_review: s("accent", Send, "In review"),
    approved: s("ok", ShieldCheck, "Engineer approved"),
    superseded: s("neutral", Undo2, "Superseded"),
    discarded: s("neutral", MinusCircle, "Discarded"),
  },
  review: {
    unreviewed: s("warn", CircleDashed, "Unreviewed"),
    confirmed: s("ok", CheckCircle2, "Confirmed"),
    overridden: s("accent", AlertTriangle, "Overridden"),
  },
  conflict: {
    open: s("warn", AlertTriangle, "Open"),
    resolved: s("ok", CheckCircle2, "Resolved"),
  },
  clarification: {
    draft: s("neutral", CircleDashed, "Draft"),
    issued: s("accent", Send, "Issued"),
    closed: s("ok", CheckCircle2, "Closed"),
  },
  deviation: {
    open: s("bad", AlertTriangle, "Open"),
    withdrawn: s("neutral", MinusCircle, "Withdrawn"),
  },
  severity: {
    minor: s("neutral", CircleDot, "Minor"),
    major: s("warn", AlertTriangle, "Major"),
    critical: s("bad", XCircle, "Critical"),
  },
  tbe: {
    draft: s("warn", CircleDashed, "Draft"),
    submitted: s("accent", Send, "Submitted"),
    approved: s("ok", ShieldCheck, "Approved"),
  },
  /** MDS field value status. */
  field: {
    populated: s("ok", CheckCircle2, "Populated"),
    missing: s("bad", MinusCircle, "Missing"),
    not_applicable: s("neutral", Ban, "N/A"),
    conflict: s("warn", AlertTriangle, "Conflict"),
  },
  /** Validation rule outcome. */
  outcome: {
    pass: s("ok", CheckCircle2, "Pass"),
    fail: s("bad", XCircle, "Fail"),
    not_evaluable: s("neutral", HelpCircle, "Not evaluable"),
  },
  /** Validation rule severity. */
  rule_severity: {
    error: s("bad", XCircle, "Error"),
    warning: s("warn", AlertTriangle, "Warning"),
    info: s("neutral", CircleDot, "Info"),
  },
  /** Derivation proposal decision. */
  decision: {
    pending: s("warn", CircleDashed, "Pending decision"),
    accepted: s("ok", CheckCircle2, "Accepted"),
    rejected: s("neutral", XCircle, "Rejected"),
  },
  approval: {
    system_check: s("ok", FileCheck2, "System check"),
    demo_assumption: s("warn", AlertTriangle, "Demo assumption"),
    mentor_approved: s("ok", ShieldCheck, "Mentor approved"),
    proposed: s("neutral", Lock, "Proposed (does not run)"),
  },
} satisfies Record<string, Record<string, StatusDef>>;

export type StatusKind = keyof typeof STATUS_KINDS;

export function StatusBadge({
  kind,
  value,
  label,
  className,
}: {
  kind: StatusKind;
  value: string | null | undefined;
  /** Overrides the default label (e.g. an API-provided "Revision 1 (Engineer Approved)"). */
  label?: string;
  className?: string;
}) {
  if (!value) {
    return (
      <Badge tone="neutral" className={className}>
        <MinusCircle aria-hidden className="size-3.5" />
        {label ?? "None"}
      </Badge>
    );
  }
  const table = STATUS_KINDS[kind] as Record<string, StatusDef>;
  const def = table[value] ?? s("neutral", CircleDot, humanize(value));
  const Icon = def.icon;
  return (
    <Badge tone={def.tone} className={className}>
      <Icon aria-hidden className={cn("size-3.5", def.spin && "animate-spin")} />
      {label ?? def.label}
    </Badge>
  );
}
