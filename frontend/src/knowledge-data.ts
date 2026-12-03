export const glossary: [string, string][] = [
  ["Agent manifest", "A versioned document that describes one agent release: its name, owner, capabilities, tool scopes, risk tier, human-approval flag and budget. It is data, validated by a schema, never executed."],
  ["Semantic version", "MAJOR.MINOR.PATCH, strictly parsed. Pre-release tags are refused in v1 so ordering stays unambiguous. A new version must be greater than every existing one."],
  ["Canonical JSON", "A single text form of a document: keys sorted, no insignificant whitespace, UTF-8. Two documents with the same content produce the same canonical text."],
  ["Manifest hash", "The SHA-256 of canonical JSON. It names exactly what was approved and lets publishing prove the manifest did not change in between."],
  ["Risk tier", "low, medium, high or critical. It sets the write-scope floor, the human-approval requirement and the budget ceiling."],
  ["Tool scope", "A named permission, such as tickets.read, that an agent's tool needs. Scopes must exist in the platform catalog; anything unknown is denied."],
  ["Write-class scope", "A scope that changes state outside the agent, such as tickets.write or email.send. It needs at least medium risk and, when new, human approval."],
  ["Gate", "A set of checks that must all pass before one lifecycle transition may happen. A failed gate refuses the move and records why."],
  ["Gate check", "One named pass or fail inside a gate, such as r08_no_silent_write_escalation. Each check carries a human-readable detail."],
  ["Four-eyes review", "Separation of duties: the person who submitted a version cannot be the one who approves it."],
  ["Lifecycle state", "Where a version sits: draft, review, approved, published or deprecated. Deprecated is terminal."],
  ["Illegal transition", "A move the state machine does not contain, such as draft straight to published. It is refused with 409 and audited."],
  ["Privilege escalation", "A change that widens what an agent may do. It is gated explicitly, so it cannot slip in silently with an ordinary edit."],
  ["Idempotency key", "A caller-chosen key on a write. The same key with the same body replays the stored result; the same key with another body is refused."],
  ["Unknown remote outcome", "A publish whose acknowledgement was lost. The write may have landed, so the registry reports it and does not assume failure."],
  ["Reconciliation", "Comparing the registry's state with the catalog's and acting on the difference. Here it is reading catalog status, then publishing again if needed."],
  ["Tenant scope", "The boundary that keeps one organisation's agents, audit trail and catalog rows out of another's view. It comes from the API key, never from the body."],
  ["Deny by default", "A request is refused unless every check allows it. Unknown scopes, unknown fields and unknown transitions all end in a refusal."],
  ["Prompt-injection heuristic", "A deterministic scan that refuses obvious instruction-like text in a manifest. It is one layer; scopes and roles are enforced by code."],
  ["Audit event", "An append-only record of one attempt: who, which role, from and to state, outcome, check results and the request ID. Refused attempts are recorded too."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "The HTTP layer. Typed routes, dependency-injected API keys, and an OpenAPI document generated from the code.", "Runtime"],
  ["Pydantic v2", "Response contracts and the transition request body. Unknown fields are refused on the models that accept input.", "Contracts"],
  ["jsonschema (Draft 2020-12)", "Validates every manifest against the v1 schema. The schema file is the single source of field rules.", "Validation"],
  ["SQLAlchemy 2 async and asyncpg", "Tenant-scoped reads, row locks for transitions, and the append-only audit table.", "Data"],
  ["PostgreSQL 16", "Durable versions, audit events, idempotency records and catalog rows. Native on port 55466 for local runs.", "Data"],
  ["OpenTelemetry", "Spans around each transition, its gate evaluation and the catalog call. Exported to Jaeger when an OTLP endpoint is set.", "Observability"],
  ["Prometheus client", "Counters for transition outcomes, gate failures per check, catalog retries, unknown outcomes and idempotent replays.", "Observability"],
  ["React 18, Vite and TypeScript", "The registry, the animated release pipeline, the manifest diff and the Knowledge Base.", "Frontend"],
  ["Vitest and Testing Library", "Unit tests for the quiz, the pipeline logic, the diff helpers and the knowledge data.", "Testing"],
  ["nginx (unprivileged)", "Serves the UI and proxies /api to the API on the internal network in Compose.", "Edge"],
  ["Docker Compose", "Brings up the database, API, UI and Jaeger together. The test profile runs the backend and UI suites.", "Packaging"],
];

export const trackNames = [
  "Manifests and hashing",
  "Validation gates",
  "Release lifecycle",
  "Access, failures and operations",
] as const;

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Manifests and hashing": [
    {
      prompt: "Before any validation rule judges a manifest, what must hold?",
      options: ["It must be signed by a reviewer", "It must validate against the v1 JSON Schema", "It must list at least five tool scopes", "Its version must be below 1.0.0"],
      correct: 1,
      explanation: "The schema is the first rule (r01). If it fails, the other rules are reported as not evaluated, because they assume a well-formed manifest.",
    },
    {
      prompt: "Two manifests differ only in key order and whitespace. What happens to their hashes?",
      options: ["They differ, because the text differs", "They are identical, because canonical JSON sorts keys and drops insignificant whitespace", "They differ only if the version differs", "The hash is random for each save"],
      correct: 1,
      explanation: "The hash is taken over canonical JSON, so formatting and key order cannot change it. Only content changes the digest.",
    },
    {
      prompt: "One manifest lists capabilities as [search, summarise]. Another lists [summarise, search]. What follows?",
      options: ["Their hashes match, because they hold the same words", "Their hashes differ, because list order is part of what gets approved", "The schema refuses one of them", "The diff reports nothing, so they are equal"],
      correct: 1,
      explanation: "Lists keep their order in the canonical form, so reordering changes the hash. The diff reports this as a reordered change.",
    },
    {
      prompt: "Why does the schema set additionalProperties to false?",
      options: ["To make files smaller", "So an unreviewed field cannot carry authority or data past the review", "Because JSON Schema requires it", "To speed up hashing"],
      correct: 1,
      explanation: "An unknown field is refused, so nothing can ride along outside what reviewers see and the hash covers.",
    },
    {
      prompt: "A scope is written as tickets.*. What does the schema do?",
      options: ["Expands it to every ticket scope", "Refuses it, because the scope pattern does not allow wildcards", "Accepts it with a warning", "Replaces it with tickets.read"],
      correct: 1,
      explanation: "The pattern for a scope is a dotted name with no wildcard characters. A wildcard would grant more than anyone reviewed.",
    },
    {
      prompt: "How does a reviewer see what changed between 1.1.0 and 1.2.0?",
      options: ["By reading the git log", "By the manifest diff, which lists added, removed, changed and reordered paths", "By comparing hashes only", "The registry does not show changes"],
      correct: 1,
      explanation: "The diff endpoint compares the two stored manifests field by field and reports each path with its before and after values.",
    },
    {
      prompt: "What does the golden-hash test protect against?",
      options: ["A slow database", "An accidental change to canonicalisation that would silently invalidate existing approvals", "A missing Docker image", "Expired API keys"],
      correct: 1,
      explanation: "If the canonical form changed, every stored approval hash would stop matching. The test fails loudly before that can ship.",
    },
  ],
  "Validation gates": [
    {
      prompt: "A version is 1.2.0 and a draft of 1.1.0 is created. What happens?",
      options: ["It is accepted, because 1.1.0 is a valid semver", "It is refused, because a new version must be greater than every existing version", "It replaces 1.2.0", "It is stored as a branch"],
      correct: 1,
      explanation: "Rule r03 requires strict increase over every version of the same agent in the tenant. Versions are never reused or reordered.",
    },
    {
      prompt: "A write-class scope is declared at risk tier low. Which rule refuses it?",
      options: ["r02, the name rule", "r06, the write-scope risk floor", "r10, the instruction heuristic", "r04, the uniqueness rule"],
      correct: 1,
      explanation: "A write scope needs at least medium risk. r06 checks exactly that floor.",
    },
    {
      prompt: "A high-risk manifest sets human_approval_required to false. Which rule fails?",
      options: ["r07, high and critical risk require human approval", "r09, the budget ceiling", "r05, the scope catalog", "r01, the schema"],
      correct: 0,
      explanation: "r07 keeps a human in the loop for the risk tiers where a mistake is expensive.",
    },
    {
      prompt: "A published 1.1.0 reads tickets only. A new 1.2.0 adds email.send without approval. What is refused?",
      options: ["Nothing; scopes are additive", "r08, no silent write escalation", "r03, the version order", "r09, the budget"],
      correct: 1,
      explanation: "r08 compares write access with the last approved or published baseline. A new write scope needs a human approval flag.",
    },
    {
      prompt: "The critical budget ceiling is 25 tool calls and 120 seconds. Which request fails?",
      options: ["25 calls and 120 seconds", "26 calls and 120 seconds", "10 calls and 60 seconds", "1 call and 1 second"],
      correct: 1,
      explanation: "The ceilings are inclusive. One call above the limit, or one second above the timeout, fails r09.",
    },
    {
      prompt: "Why is the instruction heuristic (r10) described as one layer rather than a full defence?",
      options: ["It runs only in production", "It is a text heuristic; the decisive controls, scopes and roles, are enforced in code", "It never matches anything", "It is disabled in fixture mode"],
      correct: 1,
      explanation: "Free text is data. A pattern scan catches obvious cases, but authority comes from the scope catalog and the role check, which do not depend on wording.",
    },
    {
      prompt: "When a schema check fails, what happens to the other rules in the report?",
      options: ["They run anyway and pass", "They are reported as not evaluated", "They are removed from the report", "They run against a default manifest"],
      correct: 1,
      explanation: "The engine stops judging a malformed document. Each remaining rule is listed as not evaluated, so the report stays complete and honest.",
    },
  ],
  "Release lifecycle": [
    {
      prompt: "Which move is legal directly from draft?",
      options: ["draft to approved", "draft to published", "draft to review", "draft to deprecated"],
      correct: 2,
      explanation: "A draft is submitted for review. There is no shortcut past review.",
    },
    {
      prompt: "A draft is moved straight to published. What does the registry return?",
      options: ["It publishes and logs a warning", "409 illegal_transition, with the allowed next states", "202 accepted for later", "A silent no-op"],
      correct: 1,
      explanation: "Only the five listed transitions exist. Any other pair is refused and recorded in the audit trail.",
    },
    {
      prompt: "A reviewer returns a version to draft without a reason. What happens?",
      options: ["It is returned anyway", "It is refused by the reason check, because a return needs a written reason", "It is published by default", "The reason is generated automatically"],
      correct: 1,
      explanation: "Returns and deprecations are explained in writing, so the author and the audit trail both know why.",
    },
    {
      prompt: "Why does approval record the approved hash?",
      options: ["For billing", "So publishing can prove the manifest is byte-for-byte what was approved", "To rename the agent", "To enable caching"],
      correct: 1,
      explanation: "hash_unchanged compares the current canonical hash with the approved one. Any edit after approval makes publishing refuse until it is approved again.",
    },
    {
      prompt: "What is the status of a deprecated version?",
      options: ["Draft again", "Terminal: no transition leaves it", "Approved for publish", "Hidden from the audit trail"],
      correct: 1,
      explanation: "Deprecated is terminal. It stays visible with its reason, so consumers can see the retirement.",
    },
    {
      prompt: "Which role may publish an approved version?",
      options: ["author", "reviewer", "operator", "reader"],
      correct: 2,
      explanation: "Publishing is an operator action. The reviewer decides the content; the operator releases it to the runtime catalog.",
    },
    {
      prompt: "A refused attempt returned an error to the caller. What else happened?",
      options: ["Nothing; errors are not stored", "It was written to the audit trail with its outcome and check results", "The version was deleted", "The caller was blocked for a day"],
      correct: 1,
      explanation: "Refusals matter as evidence. The audit table records every attempt, applied or not, with the request ID that produced it.",
    },
  ],
  "Access, failures and operations": [
    {
      prompt: "The author who submitted a version also holds a reviewer key. They try to approve it. What happens?",
      options: ["Approved, because they hold the role", "Refused by the four-eyes check: the submitter cannot approve", "Approved with a warning", "The version moves to published"],
      correct: 1,
      explanation: "Separation of duties is a gate check, so it holds even when one person holds two keys.",
    },
    {
      prompt: "A caller puts \"role\": \"operator\" in the request body. What happens?",
      options: ["The caller becomes an operator for that request", "It is refused: the role comes from the key, and unknown fields fail the schema", "It is ignored silently", "The tenant changes"],
      correct: 1,
      explanation: "Identity and role never come from the body. An unknown field also fails the manifest schema.",
    },
    {
      prompt: "A publish call times out after the catalog write landed. What is the outcome?",
      options: ["Retried automatically until it succeeds", "unknown_remote_outcome: the state stays approved, and catalog status shows what landed", "Marked published without evidence", "Deleted from the catalog"],
      correct: 1,
      explanation: "A timed-out write is never retried silently. The response names the unknown outcome; the version view shows catalog status so the operator can reconcile.",
    },
    {
      prompt: "Why are catalog reads retried, but the publish write is attempted once?",
      options: ["Reads cost less", "A read can be repeated safely; a timed-out write may already have happened", "Writes are not allowed to retry in Python", "Retries are a security risk for reads only"],
      correct: 1,
      explanation: "Repeating a read changes nothing. Repeating a write without knowing its outcome could register the same version twice or hide a conflict.",
    },
    {
      prompt: "An Idempotency-Key is reused with a different manifest body. What is returned?",
      options: ["The first response again", "409 idempotency_key_reused", "A new draft is created", "A 500 error"],
      correct: 1,
      explanation: "The same key with the same request replays the stored result. The same key with a different request is a conflict, so a retry can never change meaning.",
    },
    {
      prompt: "Which value chooses the tenant for a request?",
      options: ["The X-Tenant-ID header", "The tenant_id field in the manifest", "The tenant mapped to the X-API-Key", "The database host name"],
      correct: 2,
      explanation: "Tenant identity comes from the key mapping. Headers and body fields that claim a tenant are ignored.",
    },
    {
      prompt: "An approved version shows catalog status registered, but its state is still approved. What does that mean?",
      options: ["The catalog is empty", "A publish write landed but the registry never recorded it: an unknown outcome to reconcile", "The version was deprecated", "Two versions share a hash"],
      correct: 1,
      explanation: "This is the signature of a lost acknowledgement. Publishing again is safe because catalog registration is idempotent for the same hash.",
    },
  ],
};
