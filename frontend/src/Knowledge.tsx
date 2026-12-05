import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Code2, Layers, ShieldCheck } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import { glossary, tools } from "./knowledge-data";

export const sourceModules = [
  "lifecycle", "lifecycle_types", "gate_approve", "gate_publish", "gate_four_eyes", "gate_hash",
  "rules_engine", "rule_version", "rule_escalation", "manifest_schema", "canonical_hash", "manifest_diff",
  "service", "releases", "resilience", "catalog", "db", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  lifecycle: "The state machine. Only five transitions exist; every other pair is an illegal move. Each transition names its role.",
  lifecycle_types: "The input a gate receives. Gates are pure functions of this context, which is why they are unit-tested directly.",
  gate_approve: "review to approved. Runs every validation rule and the four-eyes check, then records the approved hash.",
  gate_publish: "approved to published. Rechecks the schema and version order, requires the hash to match, then calls the catalog once.",
  gate_four_eyes: "Separation of duties. The approver must be a different caller from the submitter.",
  gate_hash: "Publishing refuses any manifest whose canonical hash differs from the one approved.",
  rules_engine: "Runs the ten rules in a fixed order. A schema failure marks the rest as not evaluated instead of guessing.",
  rule_version: "r03. A new version must be strictly greater than every version of the same agent.",
  rule_escalation: "r08. A write scope that is new against the last approved baseline needs human approval.",
  manifest_schema: "Loads the v1 JSON Schema and reports violations as readable paths.",
  canonical_hash: "Canonical JSON and SHA-256. Key order and whitespace cannot change the digest; list order can.",
  manifest_diff: "Field-level diff. Lists compare as collections, and a pure reorder is reported on its own.",
  service: "Owns tenancy, authorization at the point of change, idempotency, gates, the publish side effect and audit.",
  releases: "Active release selection, atomic publish/deprecation updates, operator rollback, revision checks and immutable target hashes.",
  resilience: "Deadlines, bounded read retries, and a single write attempt that turns a timeout into an unknown outcome.",
  catalog: "The fixture runtime catalog. Its fixture modes simulate a lost acknowledgement and a flaky read.",
  db: "Tables for versions, transition events, idempotency records and catalog rows. Every row carries tenant_id.",
  main: "Routes, the API-key dependency, the error envelope and the operations endpoints.",
};

export function LifecycleInfographic() {
  const stages = ["draft", "review", "approved", "published", "deprecated"];
  return (
    <figure className="card flow-figure" aria-label="Lifecycle with the animated release token">
      <svg viewBox="0 0 940 180" role="img" aria-labelledby="lifecycle-title">
        <title id="lifecycle-title">Five lifecycle states in order. Review can return to draft. Each move passes a gate.</title>
        {stages.map((label, index) => {
          const x = 90 + index * 190;
          return (
            <g key={label}>
              {index < stages.length - 1 && (
                <path className="lane" d={`M${x + 56} 90 H${x + 134}`} markerEnd="url(#arrow)" />
              )}
              <rect x={x - 56} y={62} width={112} height={56} rx={12} className={index === 0 ? "node-step" : "node-plain"} />
              <text x={x} y={96} textAnchor="middle" className="svg-label">{label}</text>
            </g>
          );
        })}
        <path className="return-lane" d="M320 130 C 300 165, 230 165, 210 130" />
        <text x={265} y={168} textAnchor="middle" className="svg-caption">return for changes (reason required)</text>
        <g className="token" aria-hidden="true">
          <circle cx={90} cy={90} r={8} />
        </g>
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0 0 L10 5 L0 10 z" className="arrow-head" />
          </marker>
        </defs>
      </svg>
      <figcaption>Each arrow is a gate. A gate that fails leaves the version where it was and records why.</figcaption>
    </figure>
  );
}

export function RuleStackInfographic() {
  const rules = [
    "r01 schema", "r02 name", "r03 version order", "r04 unique entries", "r05 catalog scopes",
    "r06 write floor", "r07 human approval", "r08 no silent escalation", "r09 budget ceiling", "r10 instruction text",
  ];
  return (
    <figure className="card flow-figure" aria-label="The ten validation rules as an ordered stack">
      <div className="rule-stack">
        {rules.map((rule, index) => (
          <span key={rule} className="rule-chip" style={{ animationDelay: `${index * 70}ms` }}>
            <ShieldCheck size={13} /> {rule}
          </span>
        ))}
      </div>
      <figcaption>Submission and approval run all ten. Publishing re-runs only the schema and version order, because the hash already proves nothing else changed.</figcaption>
    </figure>
  );
}

export function HashInfographic() {
  return (
    <figure className="card flow-figure" aria-label="From manifest to hash">
      <svg viewBox="0 0 940 130" role="img" aria-labelledby="hash-title">
        <title id="hash-title">A manifest is canonicalised to sorted compact JSON and then hashed with SHA-256 to 64 hex characters.</title>
        {["manifest (any key order)", "canonical JSON (sorted, compact)", "SHA-256", "64 hex characters"].map((label, index) => {
          const x = 110 + index * 240;
          return (
            <g key={label}>
              {index < 3 && <path className="lane" d={`M${x + 90} 60 H${x + 150}`} markerEnd="url(#arrow-h)" />}
              <rect x={x - 100} y={34} width={200} height={52} rx={10} className="node-plain" />
              <text x={x} y={65} textAnchor="middle" className="svg-label">{label}</text>
            </g>
          );
        })}
        <defs>
          <marker id="arrow-h" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0 0 L10 5 L0 10 z" className="arrow-head" />
          </marker>
        </defs>
        <text x={470} y={118} textAnchor="middle" className="svg-caption">the digest is stored at draft time, recorded at approval, and recomputed before publishing</text>
      </svg>
      <figcaption>Formatting cannot change the hash. Content, and the order of lists, can.</figcaption>
    </figure>
  );
}

function CodeExplained({ apiKey }: { apiKey: string }) {
  const [module, setModule] = useState<(typeof sourceModules)[number]>("lifecycle");
  const [source, setSource] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!apiKey) return;
    let cancelled = false;
    setError("");
    apiFetch<{ module: string; source: string }>(`/api/v1/code/${module}`, apiKey)
      .then((body) => { if (!cancelled) setSource(body.source); })
      .catch((failure: unknown) => {
        if (!cancelled) setError(failure instanceof ApiFailure ? failure.message : "Could not read the source");
      });
    return () => { cancelled = true; };
  }, [module, apiKey]);

  return (
    <section>
      <div className="code-intro card">
        <Code2 size={24} />
        <div>
          <h2>Code Explained</h2>
          <p>{moduleCaptions[module]}</p>
        </div>
      </div>
      <div className="tabs" aria-label="Source modules">
        {sourceModules.map((name) => (
          <button key={name} className={module === name ? "selected" : ""} aria-pressed={module === name}
            onClick={() => setModule(name)}>{name}</button>
        ))}
      </div>
      {!apiKey && <div className="notice">Connect an API key on the Registry page to read the source through the allowlisted endpoint.</div>}
      {error && <div className="error-banner" role="alert">{error}</div>}
      {apiKey && !error && <pre className="source-code" aria-label={`Source of ${module}`}>{source || "Loading..."}</pre>}
    </section>
  );
}

export default function Knowledge({ page, apiKey }: { page: string; apiKey: string }) {
  if (page === "Code Explained") return <CodeExplained apiKey={apiKey} />;

  if (page === "Tools & Frameworks") {
    return (
      <section className="fade-in">
        <div className="section-heading">
          <span className="eyebrow">KNOWLEDGE BASE / P42</span>
          <h1>Tools & Frameworks</h1>
          <p>The technologies this project uses, and the job each one does in the registry.</p>
        </div>
        <div className="tools-grid">
          {tools.map(([name, why, area]) => (
            <article className="card tool-card" key={name}>
              <span className="tag">{area}</span>
              <Layers size={18} />
              <h2>{name}</h2>
              <p>{why}</p>
            </article>
          ))}
        </div>
      </section>
    );
  }

  if (page === "Term Glossary") {
    return (
      <section className="fade-in">
        <div className="section-heading">
          <span className="eyebrow">KNOWLEDGE BASE / P42</span>
          <h1>Term Glossary</h1>
          <p>The words the registry uses, in the sense this project gives them.</p>
        </div>
        <div className="glossary-grid">
          {glossary.map(([term, meaning], index) => (
            <article className="card" key={term}>
              <span className="term-number">{String(index + 1).padStart(2, "0")}</span>
              <h2>{term}</h2>
              <p>{meaning}</p>
            </article>
          ))}
        </div>
      </section>
    );
  }

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">KNOWLEDGE BASE / P42</span>
        <h1>About this Project</h1>
        <p>
          An agent registry where every agent release is a versioned manifest. A release moves through review, approval
          and publication only when its gates pass, and every attempt is recorded.
        </p>
      </div>
      <LifecycleInfographic />
      <div className="knowledge-grid">
        <article className="card">
          <BookOpen size={20} />
          <h2>The problem</h2>
          <p>Agent capabilities, tool permissions and risk change over time. Without versions, approvals and rollback metadata, nobody can say which permissions were live, who approved them, or what changed.</p>
        </article>
        <article className="card">
          <CheckCircle2 size={20} />
          <h2>What the registry guarantees</h2>
          <p>Only the five legal transitions exist. Each gate is code, not convention. Approvals bind to a canonical hash, so publishing refuses anything edited afterwards. Refusals are audited too.</p>
        </article>
      </div>
      <h2 className="subhead">How a change is judged</h2>
      <div className="knowledge-grid">
        <RuleStackInfographic />
        <HashInfographic />
      </div>
      <h2 className="subhead">Reading guide</h2>
      <ul className="plain-list">
        <li><ArrowRight size={14} /> <code>Registry</code> lists agents and their versions, and creates drafts.</li>
        <li><ArrowRight size={14} /> <code>Release Pipeline</code> animates a version through its stages and shows each gate check.</li>
        <li><ArrowRight size={14} /> <code>Manifest Diff</code> compares two versions field by field.</li>
        <li><ArrowRight size={14} /> <code>Check My Understanding</code> at the foot of the menu tests the material.</li>
      </ul>
    </section>
  );
}
