import { useEffect, useState } from "react";
import { apiFetch, newIdempotencyKey } from "./api";
import type { VersionSummary } from "./types";

interface Active {
  agent: string;
  version: string | null;
  manifest_hash: string | null;
  revision: number;
  updated_at: string | null;
}
interface ReleaseEvent {
  id: number;
  operation: string;
  outcome: string;
  from_version: string | null;
  to_version: string | null;
  revision: number;
  actor: string;
  reason: string | null;
  manifest_hash: string | null;
  from_manifest_hash: string | null;
}
interface Props {
  agent: string;
  apiKey: string;
  role: string;
  versions: VersionSummary[];
  refresh: number;
  onChanged: () => void;
}

export default function ActiveRelease({ agent, apiKey, role, versions, refresh, onChanged }: Props) {
  const [active, setActive] = useState<Active | null>(null);
  const [events, setEvents] = useState<ReleaseEvent[]>([]);
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let current = true;
    setActive(null);
    setEvents([]);
    setTarget("");
    setError("");
    Promise.all([
      apiFetch<Active>(`/api/v1/registry/agents/${agent}/active-release`, apiKey),
      apiFetch<ReleaseEvent[]>(`/api/v1/registry/agents/${agent}/release-events`, apiKey),
    ]).then(([selection, history]) => {
      if (current) { setActive(selection); setEvents(history); }
    }).catch((failure: unknown) => {
      if (current) setError(failure instanceof Error ? failure.message : "Could not load active release.");
    });
    return () => { current = false; };
  }, [agent, apiKey, refresh]);

  const targets = versions.filter((version) => version.state === "published" && active?.version &&
    version.version.localeCompare(active.version, undefined, { numeric: true }) < 0);
  const rollback = async () => {
    if (!active?.version || !target || reason.trim().length < 5) {
      setError("Inspect the active release, select an earlier published version and give a reason.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await apiFetch<Active>(`/api/v1/registry/agents/${agent}/rollback`, apiKey, {
        method: "POST", idempotencyKey: newIdempotencyKey(),
        body: { target_version: target, expected_active_version: active.version,
          expected_revision: active.revision, reason: reason.trim() },
      });
      setReason("");
      onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Rollback failed.");
    } finally {
      setBusy(false);
    }
  };
  return <article className="card active-release" style={{ marginBottom: 20 }}>
    <h2>Active release</h2>
    <button className="secondary" onClick={onChanged} disabled={busy}>Refresh active release</button>
    <p role="status">{active ? `Active version: ${active.version ?? "none"} / revision ${active.revision}` : "Loading active release..."}</p>
    {active?.manifest_hash && <p className="muted">Active manifest hash: <code>{active.manifest_hash}</code></p>}
    <p className="muted">Rollback changes the durable fixture-catalog selection, not lifecycle history or an Azure deployment.
      Only an earlier version that remains approved, published, unchanged and registered can be selected.</p>
    {error && <p className="error-banner" role="alert">{error}</p>}
    {role === "operator" && <div className="rollback-controls">
      <label>Rollback target
        <select value={target} onChange={(event) => setTarget(event.target.value)}>
          <option value="">Choose an earlier published version</option>
          {targets.map((version) => <option key={version.version} value={version.version}>{version.version}</option>)}
        </select>
      </label>
      <label>Rollback reason
        <textarea value={reason} maxLength={500} onChange={(event) => setReason(event.target.value)} />
      </label>
      <button className="primary" disabled={busy || !active?.version || !target || reason.trim().length < 5}
        onClick={() => void rollback()}>Rollback active release</button>
    </div>}
    <h3>Release selection history</h3>
    <ol className="history-list">{events.map((event) => <li key={event.id}>
      <strong>{event.operation} / {event.outcome}</strong>
      <span>{event.from_version ?? "none"} to {event.to_version ?? "none"} / revision {event.revision} / {event.actor}</span>
      <small>{event.reason}</small>
      <small>Hashes: {event.from_manifest_hash?.slice(0, 12) ?? "none"} to {event.manifest_hash?.slice(0, 12) ?? "none"}</small>
    </li>)}</ol>
  </article>;
}
