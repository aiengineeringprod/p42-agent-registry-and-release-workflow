import { useEffect, useState } from "react";
import { GitCompare } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import { changeLabel, diffCounts, shortHash } from "./logic";
import type { AgentSummary, DiffResponse, MeView, VersionDetail, VersionSummary } from "./types";
import type { Selection } from "./App";

interface Props {
  apiKey: string;
  me: MeView;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
}

function format(value: unknown): string {
  if (value === null || value === undefined) return "-";
  return typeof value === "string" ? value : JSON.stringify(value);
}

export default function ManifestDiff({ apiKey, me, selection, onSelect }: Props) {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [base, setBase] = useState("");
  const [target, setTarget] = useState("");
  const [diff, setDiff] = useState<DiffResponse | null>(null);
  const [sides, setSides] = useState<{ base: VersionDetail; target: VersionDetail } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<AgentSummary[]>("/api/v1/registry/agents", apiKey)
      .then((list) => {
        setAgents(list);
        if (!selection && list.length > 0) onSelect({ agent: list[0].name, version: list[0].latest_version });
      })
      .catch((failure: unknown) => setError(failure instanceof Error ? failure.message : "Could not load agents"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiKey]);

  useEffect(() => {
    if (!selection) return;
    apiFetch<VersionSummary[]>(`/api/v1/registry/agents/${selection.agent}/versions`, apiKey)
      .then((list) => {
        setVersions(list);
        setBase(list.length > 1 ? list[list.length - 2].version : list[0]?.version ?? "");
        setTarget(list.length > 0 ? list[list.length - 1].version : "");
        setDiff(null);
        setSides(null);
      })
      .catch(() => setVersions([]));
  }, [selection?.agent, apiKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const compare = async () => {
    if (!selection || !base || !target) return;
    setError("");
    try {
      const [result, left, right] = await Promise.all([
        apiFetch<DiffResponse>(`/api/v1/registry/agents/${selection.agent}/diff?base=${base}&target=${target}`, apiKey),
        apiFetch<VersionDetail>(`/api/v1/registry/agents/${selection.agent}/versions/${base}`, apiKey),
        apiFetch<VersionDetail>(`/api/v1/registry/agents/${selection.agent}/versions/${target}`, apiKey),
      ]);
      setDiff(result);
      setSides({ base: left, target: right });
    } catch (failure) {
      setDiff(null);
      setSides(null);
      setError(failure instanceof ApiFailure ? failure.message : "The diff could not be loaded");
    }
  };

  const counts = diff ? diffCounts(diff.changes) : null;

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / COMPARE</span>
        <h1>Manifest Diff</h1>
        <p>What changed between two versions of one agent, field by field. The hashes show whether the approved content is identical.</p>
      </div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      {!me && <p className="muted">Connect a key to compare versions.</p>}
      <div className="filter-row">
        <label>Agent
          <select aria-label="Agent" value={selection?.agent ?? ""} onChange={(event) => {
            const agent = agents.find((item) => item.name === event.target.value);
            if (agent) onSelect({ agent: agent.name, version: agent.latest_version });
          }}>
            {agents.map((agent) => <option key={agent.name} value={agent.name}>{agent.name}</option>)}
          </select>
        </label>
        <label>Base
          <select aria-label="Base version" value={base} onChange={(event) => setBase(event.target.value)}>
            {versions.map((version) => <option key={version.version} value={version.version}>{version.version} ({version.state})</option>)}
          </select>
        </label>
        <label>Target
          <select aria-label="Target version" value={target} onChange={(event) => setTarget(event.target.value)}>
            {versions.map((version) => <option key={version.version} value={version.version}>{version.version} ({version.state})</option>)}
          </select>
        </label>
        <div style={{ alignSelf: "end" }}>
          <button className="primary" onClick={() => void compare()} disabled={!me || !base || !target}>
            <GitCompare size={15} /> Compare
          </button>
        </div>
      </div>

      {diff && counts && (
        <>
          <div className="stat-grid">
            <div className="stat-card"><span>ADDED</span><strong>{counts.added}</strong></div>
            <div className="stat-card"><span>REMOVED</span><strong>{counts.removed}</strong></div>
            <div className="stat-card"><span>CHANGED</span><strong>{counts.changed}</strong></div>
            <div className="stat-card"><span>REORDERED</span><strong>{counts.reordered}</strong></div>
          </div>
          <p className="muted">
            {diff.identical ? "The canonical hashes are identical." : `Hashes differ: ${shortHash(diff.base_hash)} to ${shortHash(diff.target_hash)}.`}
          </p>
          <div className="table-wrap">
            <table className="data-table" aria-label="Changes">
              <thead><tr><th>Path</th><th>Change</th><th>Before</th><th>After</th></tr></thead>
              <tbody>
                {diff.changes.length === 0 && <tr><td colSpan={4}>No field differs.</td></tr>}
                {diff.changes.map((change) => (
                  <tr key={`${change.path}-${change.change}`}>
                    <td><code>{change.path}</code></td>
                    <td><span className={`status-chip ${change.change === "removed" ? "bad" : change.change === "added" ? "good" : "warn"}`}>{changeLabel(change.change)}</span></td>
                    <td><code>{format(change.before)}</code></td>
                    <td><code>{format(change.after)}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {sides && (
        <div className="exchange-grid" style={{ marginTop: 22 }}>
          <div className="card">
            <span className="eyebrow">BASE {sides.base.version}</span>
            <pre className="manifest-pre" aria-label="Base manifest">{JSON.stringify(sides.base.manifest, null, 2)}</pre>
          </div>
          <div className="card">
            <span className="eyebrow">TARGET {sides.target.version}</span>
            <pre className="manifest-pre" aria-label="Target manifest">{JSON.stringify(sides.target.manifest, null, 2)}</pre>
          </div>
        </div>
      )}
    </section>
  );
}
