import { useState } from "react";
import { Activity, BookOpen, Braces, CircleHelp, Code2, GitCompare, Info, KeyRound, Layers, ShieldCheck, Workflow, X, Database } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import ApiExplorer from "./ApiExplorer";
import Knowledge from "./Knowledge";
import ManifestDiff from "./ManifestDiff";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import Registry from "./Registry";
import ReleasePipeline from "./ReleasePipeline";
import type { MeView } from "./types";

export interface Selection {
  agent: string;
  version: string;
}

const workspacePages = ["Registry", "Release Pipeline", "Manifest Diff"];
const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const pageIcons: Record<string, typeof Info> = {
  Registry: Database, "Release Pipeline": Workflow, "Manifest Diff": GitCompare,
  "About this Project": Info, "Code Explained": Code2, "Tools & Frameworks": Layers,
  "Term Glossary": BookOpen, "API Explorer": Braces, "Check My Understanding": CircleHelp,
};

export default function App() {
  const [page, setPage] = useState("Registry");
  const [apiKey, setApiKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [me, setMe] = useState<MeView | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [error, setError] = useState("");
  const [connecting, setConnecting] = useState(false);

  const connect = async () => {
    setConnecting(true);
    setError("");
    try {
      const who = await apiFetch<MeView>("/api/v1/me", keyDraft.trim());
      setApiKey(keyDraft.trim());
      setMe(who);
      setKeyDraft("");
    } catch (failure) {
      setError(failure instanceof ApiFailure && failure.status === 401 ? "That key was not accepted." : "Could not reach the API.");
    } finally {
      setConnecting(false);
    }
  };

  const forget = () => {
    setApiKey("");
    setMe(null);
    setSelection(null);
  };

  const nav = (label: string, sub = false) => {
    const Icon = pageIcons[label] ?? Info;
    return (
      <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
        aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
        <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}
      </button>
    );
  };

  const connectCard = (
    <form className="connection-card card" onSubmit={(event) => { event.preventDefault(); void connect(); }}>
      <div>
        <strong>Connect an API key</strong>
        <p>Paste a key from your local .env. It is held in memory only and sent as the X-API-Key header. The key decides your tenant and role.</p>
      </div>
      <label htmlFor="api-key">X-API-Key
        <input id="api-key" type="password" autoComplete="off" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} />
      </label>
      <button className="primary" disabled={connecting || keyDraft.trim().length < 8}>{connecting ? "Checking..." : "Connect"}</button>
    </form>
  );

  const workspaceGuard = (render: (who: MeView) => JSX.Element) => (me ? render(me) : connectCard);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><KeyRound size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
        <div className="project-switch"><span className="project-icon">42</span><div>Agent Registry<small>Volume 05 / Project 42</small></div></div>
        <nav aria-label="Main navigation">
          <span className="nav-label">WORKSPACE</span>
          {workspacePages.map((label) => nav(label))}
          <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
          {knowledgePages.map((label) => nav(label, true))}
        </nav>
        <div className="sidebar-bottom">
          {nav("Check My Understanding")}
          <div className="environment"><span className={`connection-dot ${me ? "online" : ""}`} />
            <div>{me ? `${me.caller_id} · ${me.role}` : "No key connected"}<small>{me ? `tenant ${me.tenant_id}` : "Connect to use the workspace"}</small></div>
            {me && <button className="icon-button" aria-label="Forget key" onClick={forget}><X size={15} /></button>}
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>Projects / <span>P42</span> / <strong>{page}</strong></div>
          <span className="top-label"><ShieldCheck size={14} /> Deny by default</span>
        </header>
        <main>
          {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
          {page === "Registry" && workspaceGuard((who) => (
            <Registry apiKey={apiKey} me={who} selection={selection} onSelect={setSelection}
              onOpenPipeline={(next) => { setSelection(next); setPage("Release Pipeline"); }} />
          ))}
          {page === "Release Pipeline" && workspaceGuard((who) => (
            <ReleasePipeline apiKey={apiKey} me={who} selection={selection} onSelect={setSelection} />
          ))}
          {page === "Manifest Diff" && workspaceGuard((who) => (
            <ManifestDiff apiKey={apiKey} me={who} selection={selection} onSelect={setSelection} />
          ))}
          {["About this Project", "Term Glossary", "Tools & Frameworks", "Code Explained"].includes(page) && (
            <Knowledge page={page} apiKey={apiKey} />
          )}
          {page === "API Explorer" && <ApiExplorer />}
          {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        </main>
        <footer>
          <span>P42 Agent Registry and Release Workflow</span>
          <span><Activity size={11} /> Fixture mode: no live Azure calls</span>
        </footer>
      </div>
    </div>
  );
}
