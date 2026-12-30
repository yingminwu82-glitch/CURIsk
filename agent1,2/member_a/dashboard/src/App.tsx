import { useEffect, useState } from "react";
import { AGENT1_BASE, AGENT2_BASE, checkAgentHealth } from "./api";
import { MatchConfidencePage } from "./pages/MatchConfidencePage";
import { RelationshipGraphPage } from "./pages/RelationshipGraphPage";
import { SourceCoveragePage } from "./pages/SourceCoveragePage";
import { TimelinePage } from "./pages/TimelinePage";

type TabId = "coverage" | "timeline" | "matching" | "graph";

const tabs: Array<{ id: TabId; label: string; kicker: string }> = [
  { id: "coverage", label: "Source Coverage", kicker: "来源覆盖" },
  { id: "timeline", label: "Monitoring Timeline", kicker: "采集活动" },
  { id: "matching", label: "Entity Confidence", kicker: "实体匹配" },
  { id: "graph", label: "Relationship Graph", kicker: "企业关系" },
];

function tabFromHash(): TabId {
  const raw = window.location.hash.replace(/^#/, "") as TabId;
  return tabs.some((tab) => tab.id === raw) ? raw : "coverage";
}

function AgentMark() {
  const agent = new URLSearchParams(window.location.search).get("agent") === "2" ? 2 : 1;
  const common = {
    width: 18,
    height: 18,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 2,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  return agent === 2 ? (
    <svg {...common} aria-hidden="true">
      <rect x="9" y="2" width="6" height="6" rx="1" />
      <rect x="2" y="16" width="6" height="6" rx="1" />
      <rect x="16" y="16" width="6" height="6" rx="1" />
      <path d="M5 16v-3a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v3" />
      <path d="M12 8v3" />
    </svg>
  ) : (
    <svg {...common} aria-hidden="true">
      <circle cx="12" cy="12" r="2" />
      <path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9" />
      <path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5" />
      <path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5" />
      <path d="M19.1 4.9C23 8.8 23 15.1 19.1 19.1" />
    </svg>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>(tabFromHash);
  const [health, setHealth] = useState<{
    agent1: boolean | null;
    agent2: boolean | null;
  }>({ agent1: null, agent2: null });

  useEffect(() => {
    const onHashChange = () => setActiveTab(tabFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    let active = true;
    const check = async () => {
      const [agent1, agent2] = await Promise.all([
        checkAgentHealth(AGENT1_BASE),
        checkAgentHealth(AGENT2_BASE),
      ]);
      if (active) {
        setHealth({ agent1, agent2 });
      }
    };
    check();
    const timer = window.setInterval(check, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand-block">
          <div className="brand-mark"><AgentMark /></div>
          <div>
            <div className="brand-name">Fraud Radar 2.0</div>
          </div>
        </div>
        <nav className="tabs" aria-label="Dashboard views">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              className={`tab-button ${activeTab === tab.id ? "active" : ""}`}
              onClick={() => {
                setActiveTab(tab.id);
                window.history.replaceState(null, "", `#${tab.id}`);
              }}
            >
              <span className="tab-kicker">{tab.kicker}</span>
              <span className="tab-label">{tab.label}</span>
            </button>
          ))}
        </nav>
        <div className="service-status">
          <HealthChip label="Agent 1" online={health.agent1} />
          <HealthChip label="Agent 2" online={health.agent2} />
        </div>
      </header>

      <main>
        {activeTab === "coverage" ? <SourceCoveragePage /> : null}
        {activeTab === "timeline" ? <TimelinePage /> : null}
        {activeTab === "matching" ? <MatchConfidencePage /> : null}
        {activeTab === "graph" ? <RelationshipGraphPage /> : null}
      </main>

      <footer className="footer">
        <div>
          独立演示面板 · Agent 1 API{" "}
          <a href={`${AGENT1_BASE}/docs`} target="_blank" rel="noreferrer">
            {AGENT1_BASE}
          </a>{" "}
          · Agent 2 API{" "}
          <a href={`${AGENT2_BASE}/docs`} target="_blank" rel="noreferrer">
            {AGENT2_BASE}
          </a>
        </div>
        <div className="footer-note">
          Source Coverage / Monitoring Timeline / Entity Matching Confidence /
          Corporate Relationship Graph
        </div>
      </footer>
    </div>
  );
}

function HealthChip({
  label,
  online,
}: {
  label: string;
  online: boolean | null;
}) {
  const stateLabel =
    online === null ? "检测中" : online ? "在线" : "离线";
  const className =
    online === null ? "unknown" : online ? "online" : "offline";
  return (
    <span className={`health-chip ${className}`}>
      <i />
      {label} · {stateLabel}
    </span>
  );
}
