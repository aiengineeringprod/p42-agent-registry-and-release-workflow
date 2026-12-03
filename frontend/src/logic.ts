import type { CheckView, DiffEntry, NextTransition, Role } from "./types";

/** The lifecycle in order. The server enforces it; the UI mirrors it only to draw the pipeline and gate hints. */
export const STATES = ["draft", "review", "approved", "published", "deprecated"] as const;
export type LifecycleState = (typeof STATES)[number];

export const TRANSITIONS: { name: string; from: LifecycleState; to: LifecycleState; role: Role }[] = [
  { name: "submit_for_review", from: "draft", to: "review", role: "author" },
  { name: "return_for_changes", from: "review", to: "draft", role: "reviewer" },
  { name: "approve", from: "review", to: "approved", role: "reviewer" },
  { name: "publish", from: "approved", to: "published", role: "operator" },
  { name: "deprecate", from: "published", to: "deprecated", role: "operator" },
];

export type StepStatus = "done" | "current" | "pending";

/** Each lifecycle stage with its status relative to the current state. An unknown state marks nothing done. */
export function pipelineSteps(state: string): { state: LifecycleState; status: StepStatus }[] {
  const index = (STATES as readonly string[]).indexOf(state);
  return STATES.map((name, position) => ({
    state: name,
    status: index < 0 ? "pending" : position < index ? "done" : position === index ? "current" : "pending",
  }));
}

/** Target states that must carry a written reason. */
export function needsReason(toState: string): boolean {
  return toState === "draft" || toState === "deprecated";
}

/** Whether the Apply button for one legal next move should be enabled for this caller. */
export function canApply(transition: NextTransition, reason: string): boolean {
  if (!transition.caller_may_apply) return false;
  return !needsReason(transition.to_state) || reason.trim().length > 0;
}

export interface CheckSummary {
  total: number;
  passed: number;
  failed: number;
  failedIds: string[];
}

export function summarizeChecks(checks: CheckView[]): CheckSummary {
  const failed = checks.filter((check) => !check.passed);
  return {
    total: checks.length,
    passed: checks.length - failed.length,
    failed: failed.length,
    failedIds: failed.map((check) => check.check),
  };
}

export function shortHash(hash: string): string {
  return hash.slice(0, 12);
}

export function changeLabel(change: DiffEntry["change"]): string {
  switch (change) {
    case "added":
      return "added";
    case "removed":
      return "removed";
    case "changed":
      return "changed";
    case "reordered":
      return "reordered";
  }
}

export function diffCounts(changes: DiffEntry[]): Record<DiffEntry["change"], number> {
  const counts: Record<DiffEntry["change"], number> = { added: 0, removed: 0, changed: 0, reordered: 0 };
  for (const change of changes) counts[change.change] += 1;
  return counts;
}

export type DraftParse =
  | { ok: true; name: string; manifest: Record<string, unknown> }
  | { ok: false; error: string };

/** Parse the manifest text typed in the draft form. Structural checks only; the API runs the rules. */
export function parseManifestDraft(text: string): DraftParse {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return { ok: false, error: "The manifest is not valid JSON" };
  }
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return { ok: false, error: "The manifest must be a JSON object" };
  }
  const manifest = value as Record<string, unknown>;
  if (typeof manifest.name !== "string" || manifest.name.length === 0) {
    return { ok: false, error: "The manifest needs a name" };
  }
  return { ok: true, name: manifest.name, manifest };
}

export function bannerTone(outcome: string): "ok" | "bad" {
  return outcome === "applied" ? "ok" : "bad";
}

/** Human wording for an error code shown in the UI. Codes match the API's error taxonomy. */
export function errorHeadline(code: string): string {
  const headlines: Record<string, string> = {
    authentication_required: "The key was not accepted",
    forbidden_role: "This key's role cannot make that change",
    illegal_transition: "That move is not part of the lifecycle",
    gate_failed: "A gate check refused the transition",
    validation_error: "The manifest did not pass validation",
    version_conflict: "That version already exists",
    unknown_remote_outcome: "The catalog did not confirm the publish",
    idempotency_key_reused: "That idempotency key was used for another request",
    not_found: "Nothing matches in this tenant",
    network_error: "The API could not be reached",
  };
  return headlines[code] ?? "The request failed";
}
