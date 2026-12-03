import { useEffect, useState } from "react";
import { Database, Plus, RefreshCw, Workflow } from "lucide-react";
import { apiFetch, ApiFailure, newIdempotencyKey } from "./api";
import { errorHeadline, parseManifestDraft, shortHash } from "./logic";
import type { AgentSummary, MeView, SeedResult, VersionSummary } from "./types";
import type { Selection } from "./App";

const exampleDraft = {
  schema_version: "1",
  name: "docs-summarizer",
  version: "1.0.0",
  owner: "team-knowledge",
  description: "Summarises an approved internal document for the requesting employee.",
  capabilities: ["summarise_document"],
  tool_scopes: [{ tool: "fetch_document", scope: "docs.read" }],
  risk_tier: "low",
  human_approval_required: false,
  budget: { max_tool_calls: 3, timeout_seconds: 20 },
};

interface Props {
  apiKey: string;
  me: MeView;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
  onOpenPipeline: (selection: Selection) => void;
}

export default function Registry({ apiKey, me, selection, onSelect, onOpenPipeline }: Props) {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [draft, setDraft] = useState(JSON.stringify(exampleDraft, null, 2));
  const [error, setError] = useState<{ code: string; message: string; checks: { check: string; title: string; detail: string }[] } | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);

  const loadAgents = async () => {
    try {
      setAgents(await apiFetch<AgentSummary[]>("/api/v1/registry/agents", apiKey));
    } catch (failure) {
      setError({ code: failure instanceof ApiFailure ? failure.code : "network_error", message: failure instanceof Error ? failure.message : "Could not load agents", checks: [] });
    }
  };

  useEffect(() => { void loadAgents(); }, [reloadToken]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!selection) { setVersions([]); return; }
    apiFetch<VersionSummary[]>(`/api/v1/registry/agents/${selection.agent}/versions`, apiKey)
      .then(setVersions)
      .catch((failure: unknown) => setError({ code: failure instanceof ApiFailure ? failure.code : "network_error", message: failure instanceof Error ? failure.message : "Could not load versions", checks: [] }));
  }, [selection?.agent, apiKey, reloadToken]); // eslint-disable-line react-hooks/exhaustive-deps

  const createDraft = async () => {
    setError(null);
    setNotice("");
    const parsed = parseManifestDraft(draft);
    if (!parsed.ok) {
      setError({ code: "validation_error", message: parsed.error, checks: [] });
      return;
    }
    setBusy(true);
    try {
      const created = await apiFetch<VersionSummary>(`/api/v1/registry/agents/${parsed.name}/versions`, apiKey, {
        method: "POST", body: parsed.manifest, idempotencyKey: newIdempotencyKey(),
      });
      setNotice(`Draft ${created.version} of ${created.agent} stored with hash ${shortHash(created.manifest_hash)}.`);
      onSelect({ agent: created.agent, version: created.version });
      setReloadToken((value) => value + 1);
    } catch (failure) {
      if (failure instanceof ApiFailure) {
        const checks = (failure.details?.checks ?? []) as { check: string; title: string; detail: string; passed: boolean }[];
        setError({ code: failure.code, message: failure.message, checks: checks.filter((check) => !check.passed) });
      } else {
        setError({ code: "network_error", message: "The request failed", checks: [] });
      }
    } finally {
      setBusy(false);
    }
  };

  const seed = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await apiFetch<SeedResult>("/api/v1/fixtures/seed", apiKey, { method: "POST" });
      setNotice(result.seeded ? `Loaded ${result.versions} versions of ${result.agents} agents.` : "The demo registry is already loaded.");
      setReloadToken((value) => value + 1);
    } catch (failure) {
      setError({ code: failure instanceof ApiFailure ? failure.code : "network_error", message: failure instanceof Error ? failure.message : "Seed failed", checks: [] });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / {me.tenant_id.toUpperCase()}</span>
        <h1>Registry</h1>
        <p>Agents in your tenant, their versions, and the drafts waiting for review. Your role is <strong>{me.role}</strong>.</p>
      </div>
      {error && (
        <div className="error-banner" role="alert">
          <div>
            <strong>{errorHeadline(error.code)}</strong>
            <div className="error-inline">{error.message}</div>
            {error.checks.length > 0 && (
              <ul className="attempt-list">
                {error.checks.map((check) => <li key={check.check}><code>{check.check}</code>: {check.detail}</li>)}
              </ul>
            )}
          </div>
        </div>
      )}
      {notice && <div className="notice" role="status">{notice}</div>}

      <div className="lab-grid">
        <div>
          <div className="card-heading">
            <h2>Agents</h2>
            <div>
              <button className="secondary small" onClick={() => setReloadToken((value) => value + 1)} aria-label="Refresh"><RefreshCw size={14} /></button>
              {me.role === "operator" && (
                <button className="secondary small" onClick={seed} disabled={busy}><Database size={14} /> Load demo registry</button>
              )}
            </div>
          </div>
          <div className="table-wrap" style={{ marginTop: 14 }}>
            <table className="data-table" aria-label="Agents">
              <thead><tr><th>Agent</th><th>Owner</th><th>Latest</th><th>State</th><th>Versions</th></tr></thead>
              <tbody>
                {agents.length === 0 && <tr><td colSpan={5}>No agents yet. Create a draft, or load the demo registry as an operator.</td></tr>}
                {agents.map((agent) => (
                  <tr key={agent.name} className={selection?.agent === agent.name ? "row-selected" : ""}
                    onClick={() => onSelect({ agent: agent.name, version: agent.latest_version })}>
                    <td><button className="text-button" aria-label={`Select ${agent.name}`}>{agent.name}</button></td>
                    <td>{agent.owner}</td>
                    <td><code>{agent.latest_version}</code></td>
                    <td><span className={`status-chip ${agent.latest_state}`}>{agent.latest_state}</span></td>
                    <td>{agent.version_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selection && (
            <>
              <h2 className="subhead">Versions of {selection.agent}</h2>
              <div className="table-wrap">
                <table className="data-table" aria-label="Versions">
                  <thead><tr><th>Version</th><th>State</th><th>Risk</th><th>Hash</th><th>Submitted by</th><th /></tr></thead>
                  <tbody>
                    {versions.map((version) => (
                      <tr key={version.version}>
                        <td><code>{version.version}</code></td>
                        <td><span className={`status-chip ${version.state}`}>{version.state}</span></td>
                        <td>{version.risk_tier}</td>
                        <td><code>{shortHash(version.manifest_hash)}</code></td>
                        <td>{version.submitted_by}</td>
                        <td>
                          <button className="secondary small" onClick={() => onOpenPipeline({ agent: version.agent, version: version.version })}>
                            <Workflow size={13} /> Pipeline
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>

        <form className="card configuration" onSubmit={(event) => { event.preventDefault(); void createDraft(); }}>
          <h2>Create a draft</h2>
          <p className="muted">Stores a new version as a draft. The name in the manifest must match the agent, and the version must be newer than every existing one. Author role only.</p>
          <label htmlFor="draft-manifest">Manifest (JSON)
            <textarea id="draft-manifest" rows={20} value={draft} onChange={(event) => setDraft(event.target.value)} spellCheck={false} />
          </label>
          <div className="filter-row" style={{ marginTop: 14 }}>
            <button className="primary" disabled={busy || me.role !== "author"}>
              <Plus size={15} /> {busy ? "Working..." : "Create draft"}
            </button>
          </div>
          {me.role !== "author" && <p className="muted">Your role is {me.role}. Connect an author key to create drafts.</p>}
        </form>
      </div>
    </section>
  );
}
