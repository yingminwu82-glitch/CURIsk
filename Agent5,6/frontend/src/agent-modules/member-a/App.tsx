import { useEffect, useState } from "react";
import { Network, Radio } from "lucide-react";
import { AGENT1_BASE, AGENT2_BASE, checkAgentHealth } from "./api";
import { MatchConfidencePage } from "./pages/MatchConfidencePage";
import { RelationshipGraphPage } from "./pages/RelationshipGraphPage";
import { SourceCoveragePage } from "./pages/SourceCoveragePage";
import { TimelinePage } from "./pages/TimelinePage";
import { useMemberALanguageBridge, useMemberATranslate } from "./i18n";
import SystemLanguageSwitcher from "../../shared/i18n/SystemLanguageSwitcher";

type TabId = "coverage" | "timeline" | "matching" | "graph";

const tabs: Array<{ id: TabId; label: string; kicker: string }> = [
  { id: "coverage", label: "Source Coverage", kicker: "Sources" },
  { id: "timeline", label: "Monitoring Timeline", kicker: "Activity" },
  { id: "matching", label: "Entity Confidence", kicker: "Matching" },
  { id: "graph", label: "Relationship Graph", kicker: "Relationships" },
];

function tabsForAgent(): typeof tabs {
  const agent = new URLSearchParams(window.location.search).get("agent");
  if (agent === "1") return tabs.filter((tab) => tab.id === "coverage" || tab.id === "timeline");
  if (agent === "2") return tabs.filter((tab) => tab.id === "matching" || tab.id === "graph");
  return tabs;
}

function tabFromHash(visibleTabs: typeof tabs): TabId {
  const raw = window.location.hash.replace(/^#/, "") as TabId;
  return visibleTabs.some((tab) => tab.id === raw) ? raw : visibleTabs[0]?.id ?? "coverage";
}

export default function App() {
  const t = useMemberATranslate();
  useMemberALanguageBridge();
  const embedded = new URLSearchParams(window.location.search).get("embedded") === "1";
  const agentParam = new URLSearchParams(window.location.search).get("agent");
  useEffect(() => {
    document.title = `Fraud Radar 2.0 · ${agentParam === "2" ? "Entity Intelligence" : "Information Intelligence"}`;
  }, [agentParam]);
  const visibleTabs = tabsForAgent();
  const [activeTab, setActiveTab] = useState<TabId>(() => tabFromHash(visibleTabs));
  const [health, setHealth] = useState<{
    agent1: boolean | null;
    agent2: boolean | null;
  }>({ agent1: null, agent2: null });

  useEffect(() => {
    const onHashChange = () => setActiveTab(tabFromHash(visibleTabs));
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
          <div className="brand-mark">{agentParam === "2" ? <Network size={18} /> : <Radio size={18} />}</div>
          <div>
            <div className="brand-name">Fraud Radar 2.0</div>
          </div>
        </div>
        <nav className="tabs" aria-label={t("Dashboard views")}>
          {visibleTabs.map((tab) => (
            <button
              key={tab.id}
              className={`tab-button ${activeTab === tab.id ? "active" : ""}`}
              onClick={() => {
                setActiveTab(tab.id);
                window.history.replaceState(null, "", `#${tab.id}`);
              }}
            >
              <span className="tab-kicker">{t(tab.kicker)}</span>
              <span className="tab-label">{t(tab.label)}</span>
            </button>
          ))}
        </nav>
        <div className="service-status">
          {!embedded ? <SystemLanguageSwitcher /> : null}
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
          {t("Independent demo dashboard")} · Agent 1 API{" "}
          <a href={`${AGENT1_BASE}/docs`} target="_blank" rel="noreferrer">
            {AGENT1_BASE}
          </a>{" "}
          · Agent 2 API{" "}
          <a href={`${AGENT2_BASE}/docs`} target="_blank" rel="noreferrer">
            {AGENT2_BASE}
          </a>
        </div>
        <div className="footer-note">
          {t("Source Coverage / Monitoring Timeline / Entity Matching Confidence / Corporate Relationship Graph")}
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
  const t = useMemberATranslate();
  const stateLabel =
    online === null ? t("Checking") : online ? t("Online") : t("Offline");
  const className =
    online === null ? "unknown" : online ? "online" : "offline";
  return (
    <span className={`health-chip ${className}`}>
      <i />
      {label} · {stateLabel}
    </span>
  );
}
