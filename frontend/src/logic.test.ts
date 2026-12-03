import { describe, expect, test } from "vitest";
import {
  bannerTone,
  canApply,
  changeLabel,
  diffCounts,
  errorHeadline,
  needsReason,
  parseManifestDraft,
  pipelineSteps,
  shortHash,
  summarizeChecks,
} from "./logic";
import type { DiffEntry, NextTransition } from "./types";

describe("release pipeline", () => {
  test("marks the stages before the current one as done and the rest as pending", () => {
    const steps = pipelineSteps("approved");
    expect(steps.map((step) => step.status)).toEqual(["done", "done", "current", "pending", "pending"]);
  });

  test("an unknown state marks nothing as done", () => {
    expect(pipelineSteps("archived").every((step) => step.status === "pending")).toBe(true);
  });

  test("a deprecated version has every earlier stage done", () => {
    const steps = pipelineSteps("deprecated");
    expect(steps.slice(0, 4).every((step) => step.status === "done")).toBe(true);
    expect(steps[4].status).toBe("current");
  });
});

describe("transition controls", () => {
  const move = (overrides: Partial<NextTransition>): NextTransition => ({
    to_state: "draft",
    required_role: "reviewer",
    caller_may_apply: true,
    would_pass: true,
    checks: [],
    ...overrides,
  });

  test("returns and deprecations need a reason before they can be applied", () => {
    expect(needsReason("draft")).toBe(true);
    expect(needsReason("deprecated")).toBe(true);
    expect(needsReason("approved")).toBe(false);
    expect(canApply(move({ to_state: "draft" }), "  ")).toBe(false);
    expect(canApply(move({ to_state: "draft" }), "Needs a rollback plan")).toBe(true);
  });

  test("a caller whose role does not match cannot apply, whatever the reason", () => {
    expect(canApply(move({ to_state: "approved", caller_may_apply: false }), "")).toBe(false);
  });

  test("approval needs no reason", () => {
    expect(canApply(move({ to_state: "approved" }), "")).toBe(true);
  });
});

describe("gate summaries", () => {
  test("counts passed and failed checks and lists the failing ids", () => {
    const summary = summarizeChecks([
      { check: "r01_schema", title: "", passed: true, detail: "" },
      { check: "r08_no_silent_write_escalation", title: "", passed: false, detail: "" },
      { check: "four_eyes", title: "", passed: false, detail: "" },
    ]);
    expect(summary).toEqual({ total: 3, passed: 1, failed: 2, failedIds: ["r08_no_silent_write_escalation", "four_eyes"] });
  });

  test("an empty check list passes trivially", () => {
    expect(summarizeChecks([])).toEqual({ total: 0, passed: 0, failed: 0, failedIds: [] });
  });
});

describe("manifest draft parsing", () => {
  test("accepts an object with a name", () => {
    const parsed = parseManifestDraft('{"name": "docs-helper", "version": "1.0.0"}');
    expect(parsed.ok).toBe(true);
    if (parsed.ok) expect(parsed.name).toBe("docs-helper");
  });

  test("refuses text that is not JSON, arrays, and objects without a name", () => {
    expect(parseManifestDraft("{not json").ok).toBe(false);
    expect(parseManifestDraft("[1, 2]").ok).toBe(false);
    expect(parseManifestDraft('{"version": "1.0.0"}').ok).toBe(false);
    expect(parseManifestDraft("null").ok).toBe(false);
  });
});

describe("display helpers", () => {
  test("short hashes keep twelve characters", () => {
    expect(shortHash("a".repeat(64))).toBe("aaaaaaaaaaaa");
  });

  test("diff counts tally each change kind", () => {
    const changes: DiffEntry[] = [
      { path: "a", change: "added", before: null, after: 1 },
      { path: "b", change: "added", before: null, after: 2 },
      { path: "c", change: "reordered", before: [], after: [] },
    ];
    expect(diffCounts(changes)).toEqual({ added: 2, removed: 0, changed: 0, reordered: 1 });
    expect(changeLabel("changed")).toBe("changed");
  });

  test("only an applied outcome gets the ok tone; every refusal gets the bad tone", () => {
    expect(bannerTone("applied")).toBe("ok");
    expect(bannerTone("gate_failed")).toBe("bad");
  });

  test("unknown error codes fall back to a generic headline", () => {
    expect(errorHeadline("forbidden_role")).toContain("role");
    expect(errorHeadline("something_new")).toBe("The request failed");
  });
});
