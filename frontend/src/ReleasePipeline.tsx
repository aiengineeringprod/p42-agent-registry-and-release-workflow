import { useEffect, useState } from "react";
import { CheckCircle2, Play, XCircle } from "lucide-react";
import { apiFetch, ApiFailure, newIdempotencyKey } from "./api";
import ActiveRelease from "./ActiveRelease";
import { canApply, errorHeadline, needsReason, pipelineSteps, shortHash, STATES, summarizeChecks } from "./logic";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";
import type { AgentSummary, CheckView, MeView, NextTransition, TransitionResult, VersionDetail, VersionSummary } from "./types";
import type { Selection } from "./App";

interface Banner {
  tone: "ok" | "bad";
  title: string;
  lines: string[];
}

interface Props {
  apiKey: string;
  me: MeView;
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
}

/** The lifecycle as a track. A token travels to the current stage; a refused attempt leaves a red mark. */
function PipelineTrack({ state, lastRefusal }: { state: string; lastRefusal: boolean }) {
  const reduced = usePrefersReducedMotion();
  const steps = pipelineSteps(state);
  const index = steps.findIndex((step) => step.status === "current");
  const tokenX = index < 0 ? 0 : index * 200;
  return (
    <figure className="card pipeline-figure" aria-label={`Release pipeline, current state ${state}`}>
      <svg viewBox="0 0 1000 140" role="img" aria-labelledby="pipeline-title">
        <title id="pipeline-title">Five stages. The token marks the current state.</title>
        {STATES.map((name, position) => {
          const x = 100 + position * 200;
          const status = steps[position].status;
          return (
            <g key={name}>
              {position < STATES.length - 1 && (
                <line className={`pipe-lane ${position < index ? "lane-done" : ""}`} x1={x + 44} y1={60} x2={x + 156} y2={60} />
              )}
              <circle className={`pipe-node ${status}`} cx={x} cy={60} r={30} />
              <text x={x} y={108} textAnchor="middle" className="svg-caption">{name}</text>
            </g>
          );
        })}
        <g className="pipe-token" style={{ transform: `translateX(${tokenX}px)`, transition: reduced ? "none" : undefined }}>
          <circle cx={100} cy={60} r={11} className="token-dot" />
        </g>
        {lastRefusal && index >= 0 && (
          <g aria-label="The last attempt was refused" transform={`translate(${100 + Math.min(index + 1, 4) * 200},0)`}>
            <circle cx={0} cy={22} r={10} className="refusal-mark" />
            <text x={0} y={26} textAnchor="middle" className="svg-label-small">!</text>
          </g>
        )}
      </svg>
      <figcaption>The token moves when a transition is applied. A red mark means the most recent attempt was refused.</figcaption>
    </figure>
  );
}

function CheckList({ checks }: { checks: CheckView[] }) {
  return (
    <ul className="check-list-compact">
      {checks.map((check) => (
        <li key={check.check} className={check.passed ? "pass" : "fail"}>
          {check.passed ? <CheckCircle2 size={14} aria-label="passed" /> : <XCircle size={14} aria-label="failed" />}
          <code>{check.check}</code>
          <span>{check.detail}</span>
        </li>
      ))}
    </ul>
  );
}

function GateCard({ transition, reason, onApply, busy }: { transition: NextTransition; reason: string; onApply: (to: string) => void; busy: boolean }) {
  const summary = summarizeChecks(transition.checks);
  return (
    <article className="card gate-card">
      <div className="card-heading">
        <h3>Move to {transition.to_state}</h3>
        <span className={`status-chip ${transition.would_pass ? "good" : "bad"}`}>{summary.passed}/{summary.total} checks passed</span>
      </div>
      <p className="muted">Requires the <strong>{transition.required_role}</strong> role. {transition.caller_may_apply ? "Your role can apply it." : "Your role cannot apply it."}</p>
      <CheckList checks={transition.checks} />
      <button className="primary small" disabled={busy || !canApply(transition, reason) || !transition.caller_may_apply}
        onClick={() => onApply(transition.to_state)}>
        <Play size={13} /> Apply: {transition.to_state}
      </button>
    </article>
  );
}

export default function ReleasePipeline({ apiKey, me, selection, onSelect }: Props) {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [detail, setDetail] = useState<VersionDetail | null>(null);
  const [reason, setReason] = useState("");
  const [banner, setBanner] = useState<Banner | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    apiFetch<AgentSummary[]>("/api/v1/registry/agents", apiKey)
      .then((list) => {
        setAgents(list);
        if (!selection && list.length > 0) onSelect({ agent: list[0].name, version: list[0].latest_version });
      })
      .catch((failure: unknown) => setLoadError(failure instanceof Error ? failure.message : "Could not load agents"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiKey]);

  useEffect(() => {
    if (!selection) return;
    apiFetch<VersionSummary[]>(`/api/v1/registry/agents/${selection.agent}/versions`, apiKey)
      .then(setVersions)
      .catch(() => setVersions([]));
  }, [selection?.agent, apiKey, refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!selection) return;
    let cancelled = false;
    apiFetch<VersionDetail>(`/api/v1/registry/agents/${selection.agent}/versions/${selection.version}`, apiKey)
      .then((body) => { if (!cancelled) setDetail(body); })
      .catch((failure: unknown) => {
        if (!cancelled) setLoadError(failure instanceof Error ? failure.message : "Could not load the version");
      });
    return () => { cancelled = true; };
  }, [selection?.agent, selection?.version, apiKey, refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  const apply = async (toState: string) => {
    if (!selection) return;
    setBusy(true);
    setBanner(null);
    try {
      const result = await apiFetch<TransitionResult>(
        `/api/v1/registry/agents/${selection.agent}/versions/${selection.version}/transitions`, apiKey,
        { method: "POST", body: { to_state: toState, reason: reason.trim() || undefined }, idempotencyKey: newIdempotencyKey() },
      );
      setBanner({ tone: "ok", title: `${result.from_state} to ${result.to_state} applied`, lines: result.checks.map((c) => `${c.check}: ${c.detail}`) });
      setReason("");
      setRefresh((value) => value + 1);
    } catch (failure) {
      if (failure instanceof ApiFailure) {
        const checks = ((failure.details?.checks ?? []) as CheckView[]).filter((c) => !c.passed);
        setBanner({ tone: "bad", title: errorHeadline(failure.code), lines: checks.length ? checks.map((c) => `${c.check}: ${c.detail}`) : [failure.message] });
      } else {
        setBanner({ tone: "bad", title: "The request failed", lines: [] });
      }
      setRefresh((value) => value + 1);
    } finally {
      setBusy(false);
    }
  };

  const lastOutcome = detail?.transitions.at(-1)?.outcome ?? "applied";
  const reasonRequired = detail?.next_transitions.some((t) => needsReason(t.to_state)) ?? false;

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / RELEASE</span>
        <h1>Release Pipeline</h1>
        <p>Follow one version through review, approval, publication and deprecation. Each move shows the gate checks that decide it.</p>
      </div>
      {loadError && <div className="error-banner" role="alert">{loadError}</div>}
      <div className="filter-row">
        <label>Agent
          <select aria-label="Agent" value={selection?.agent ?? ""} onChange={(event) => {
            const agent = agents.find((item) => item.name === event.target.value);
            if (agent) onSelect({ agent: agent.name, version: agent.latest_version });
          }}>
            {agents.map((agent) => <option key={agent.name} value={agent.name}>{agent.name}</option>)}
          </select>
        </label>
        <label>Version
          <select aria-label="Version" value={selection?.version ?? ""} onChange={(event) => {
            if (selection) onSelect({ agent: selection.agent, version: event.target.value });
          }}>
            {versions.map((version) => <option key={version.version} value={version.version}>{version.version} ({version.state})</option>)}
          </select>
        </label>
      </div>

      {detail && (
        <>
          {selection && <ActiveRelease agent={selection.agent} apiKey={apiKey} role={me.role}
            versions={versions} refresh={refresh} onChanged={() => setRefresh((value) => value + 1)} />}
          <PipelineTrack state={detail.state} lastRefusal={lastOutcome !== "applied"} />
          {banner && (
            <div className={`result-banner ${banner.tone === "ok" ? "ok" : "bad"}`} role="status">
              <strong>{banner.title}</strong>
              {banner.lines.map((line) => <p key={line}>{line}</p>)}
            </div>
          )}
          <div className="console-grid">
            <div>
              <h2 className="subhead">Gate checks for the next moves</h2>
              {detail.next_transitions.length === 0 && <p className="muted">This version is in a terminal state. No move is available.</p>}
              {detail.next_transitions.map((transition) => (
                <GateCard key={transition.to_state} transition={transition} reason={reason} busy={busy}
                  onApply={(to) => void apply(to)} />
              ))}
              {reasonRequired && (
                <label className="card" style={{ display: "block", marginTop: 14 }}>
                  Reason (required to return for changes or to deprecate)
                  <textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} aria-label="Reason" />
                </label>
              )}
              {!me && <p className="muted">Connect a key to apply transitions.</p>}
            </div>
            <div>
              <div className="card">
                <h2>Version</h2>
                <p className="muted">{detail.agent} {detail.version} · owner {detail.owner} · risk {detail.risk_tier}</p>
                <p><span className={`status-chip ${detail.state}`}>{detail.state}</span></p>
                <p className="muted">Manifest hash <code>{shortHash(detail.manifest_hash)}</code>. Submitted by {detail.submitted_by}{detail.approved_by ? `, approved by ${detail.approved_by}` : ""}.</p>
              </div>
              {detail.catalog && (
                <div className="card" style={{ marginTop: 16 }}>
                  <h2>Runtime catalog</h2>
                  <p><span className={`status-chip ${detail.catalog.status === "registered" ? "good" : "warn"}`}>{detail.catalog.status.replace("_", " ")}</span></p>
                  <p className="muted">Read attempts: {detail.catalog.attempts}. {detail.state === "approved" && detail.catalog.status === "registered" ? "The catalog holds this version while the registry still says approved: an unknown outcome to reconcile." : ""}</p>
                </div>
              )}
              <div className="card" style={{ marginTop: 16 }}>
                <h2>Transition history</h2>
                <ol className="history-list">
                  {detail.transitions.slice().reverse().map((event) => (
                    <li key={`${event.at}-${event.from_state}-${event.to_state}`}>
                      <span className={`status-chip ${event.outcome === "applied" ? "good" : "bad"}`}>{event.outcome}</span>
                      <span>{event.from_state} to {event.to_state} by {event.actor}</span>
                      <small>{event.at}</small>
                    </li>
                  ))}
                  {detail.transitions.length === 0 && <li className="muted">No transitions yet.</li>}
                </ol>
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
