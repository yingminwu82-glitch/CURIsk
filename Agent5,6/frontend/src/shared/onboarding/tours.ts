export type TourPlacement = 'top' | 'bottom' | 'left' | 'right' | 'center'

export interface TourStep {
  target?: string
  title: string
  body: string
  placement?: TourPlacement
}

export interface TourDefinition {
  id: string
  version: number
  steps: TourStep[]
}

export type TourId =
  | 'main'
  | 'agent1'
  | 'agent2'
  | 'agent3'
  | 'agent4'
  | 'agent5'
  | 'agent6'
  | 'orchestrator'
  | 'integration'
  | 'monitoring'

const main: TourDefinition = {
  id: 'main',
  version: 1,
  steps: [
    {
      target: 'main-hero',
      title: 'Welcome to CURisk',
      body: 'This workspace connects six agents into one corporate risk intelligence pipeline, from information monitoring to banking impact and alerts.',
    },
    {
      target: 'main-agents',
      title: 'Six agent workspaces',
      body: 'Each card is a branch workspace. Open Agent 1 to collect documents, or choose the Agent you need. Every branch has its own first-visit guide.',
    },
    {
      target: 'main-orchestrator',
      title: 'Orchestrator & human review',
      body: 'Use the Orchestrator to plan investigations, pause for human review and track risk cases. Execution trace records what actually ran.',
    },
    {
      target: 'main-language',
      title: 'Language and guide',
      body: 'Switch English, 简体中文 or 繁體中文 at any time. Use the Guide button to replay this tour.',
      placement: 'bottom',
    },
    {
      title: 'Start exploring',
      body: 'Pick an agent or the Orchestrator. Company names, document text and report narratives stay in their original language; interface labels follow the selected language.',
    },
  ],
}

const agent1: TourDefinition = {
  id: 'agent1',
  version: 1,
  steps: [
    {
      target: 'module-hostbar',
      title: 'Agent 1 workspace',
      body: 'Use Back to return to the main dashboard. The language selector follows the whole platform, including this embedded dashboard.',
    },
    {
      title: 'Information monitoring',
      body: 'This dashboard tracks configured sources, collection runs and document revisions. Source Coverage shows the latest configuration health; Monitoring Timeline shows runs and document changes.',
    },
    {
      title: 'What the numbers mean',
      body: 'Coverage reflects the configured sources, not the whole web. Failed sources are isolated and keep their last error state; they do not block the other sources.',
    },
  ],
}

const agent2: TourDefinition = {
  id: 'agent2',
  version: 1,
  steps: [
    {
      target: 'module-hostbar',
      title: 'Agent 2 workspace',
      body: 'Use Back to return to the main dashboard. The language selector follows the whole platform, including this embedded dashboard.',
    },
    {
      title: 'Entity intelligence',
      body: 'This dashboard shows entity matching confidence and the corporate relationship graph. Use the tabs to switch between matching results and relationships.',
    },
    {
      title: 'Read the confidence carefully',
      body: 'Ambiguous same-name matches and low-confidence results are explicitly marked for human review. Relationship paths include evidence and review status; pending relationships are visible when the accepted-only filter is off.',
    },
  ],
}

const agent3: TourDefinition = {
  id: 'agent3',
  version: 1,
  steps: [
    {
      target: 'module-hostbar',
      title: 'Agent 3 workspace',
      body: 'Use Back to return to the main dashboard. The language selector follows the whole platform, including this embedded dashboard.',
    },
    {
      title: 'Event detection',
      body: 'This console extracts risk events from documents, clusters duplicates and exposes the event timeline. Each event links back to its source documents.',
    },
    {
      title: 'Run the demo',
      body: 'Run demo executes Agent 3 and Agent 4 over the mock documents. Use the event cards to inspect dimensions, severity, timeline and verification status.',
    },
  ],
}

const agent4: TourDefinition = {
  id: 'agent4',
  version: 1,
  steps: [
    {
      target: 'module-hostbar',
      title: 'Agent 4 workspace',
      body: 'Use Back to return to the main dashboard. The language selector follows the whole platform, including this embedded dashboard.',
    },
    {
      title: 'Evidence verification',
      body: 'This console cross-checks sources, detects contradictions, assesses reliability and flags evidence that needs human review.',
    },
    {
      title: 'Run the demo',
      body: 'Run demo executes the event and evidence pipeline. The evidence table shows source type, independence group, reliability, stance and verification status.',
    },
  ],
}

const agent5: TourDefinition = {
  id: 'agent5',
  version: 1,
  steps: [
    {
      target: 'agent5-header',
      title: 'Agent 5 workspace',
      body: 'This header shows the current Agent 5 module. Language and search stay available here; Back returns to the main dashboard.',
    },
    {
      target: 'agent5-sidebar',
      title: 'Eight risk modules',
      body: 'Use the sidebar to move from the risk overview and explainability to monitoring, claims, provenance and lifecycle operations.',
    },
    {
      target: 'agent5-content',
      title: 'Risk score and evidence',
      body: 'The main area shows the six-dimension score, evidence confidence, reports and drill-downs. The score is deterministic; explanations never change it.',
    },
  ],
}

const agent6: TourDefinition = {
  id: 'agent6',
  version: 1,
  steps: [
    {
      target: 'a6-topbar',
      title: 'Agent 6 workspace',
      body: 'Choose the company, switch language, refresh data, or seed the clearly labelled HYPOTHETICAL demo. The selected entity drives every module.',
    },
    {
      target: 'a6-sidebar',
      title: 'Seven impact modules',
      body: 'Use the sidebar to move through relationship exposure, impact assessment, scenarios, prioritisation, actions, cases and the alert dashboard.',
    },
    {
      target: 'a6-content',
      title: 'Entity-specific results',
      body: 'Agent 6 reads the selected company and Agent 5 output. It produces impact, alerts and cases; it never changes the official Agent 5 risk score.',
    },
  ],
}

const orchestrator: TourDefinition = {
  id: 'orchestrator',
  version: 1,
  steps: [
    {
      target: 'orch-top',
      title: 'Orchestrator',
      body: 'This workspace plans investigations from a natural-language goal and records every agent call, human decision and risk case.',
    },
    {
      target: 'orch-tabs',
      title: 'Workflow views',
      body: 'Use the tabs to inspect investigations, the Human Review Center, Risk Cases and the real Execution Trace.',
      placement: 'bottom',
    },
    {
      target: 'orch-new',
      title: 'New investigation',
      body: 'Describe a goal and choose a monitored company. The Orchestrator classifies the task, builds a plan and schedules Agent 1–6.',
    },
    {
      target: 'orch-list',
      title: 'Investigation history',
      body: 'Click a task to inspect its plan, execution trace, human reviews and final intelligence report.',
    },
  ],
}

const integration: TourDefinition = {
  id: 'integration',
  version: 1,
  steps: [
    {
      target: 'iw-controls',
      title: 'Integration workspace',
      body: 'This page connects the real Agent 1–4 services through the integration gateway, then sends results into Agent 5 and Agent 6.',
    },
    {
      target: 'iw-pipeline',
      title: 'Eight-step pipeline',
      body: 'Each step shows its own status, duration, input/output counts and failure reason. A failed step skips its dependants.',
    },
    {
      target: 'iw-results',
      title: 'Risk intelligence',
      body: 'Review the Agent 5 risk score, evidence confidence, Agent 6 impact, alerts and manual-review status. Original source text stays in its original language.',
    },
  ],
}

const monitoring: TourDefinition = {
  id: 'monitoring',
  version: 1,
  steps: [
    {
      target: 'mon-top',
      title: 'Monitoring console',
      body: 'This workspace shows the monitoring targets, sources, documents, events, evidence and alerts stored in the C system.',
    },
    {
      target: 'mon-tabs',
      title: 'Five views',
      body: 'Switch between Monitoring Center, Entities, Event Intelligence, Evidence Verification and Alert Center.',
      placement: 'bottom',
    },
  ],
}

export const TOURS: Record<TourId, TourDefinition> = {
  main,
  agent1,
  agent2,
  agent3,
  agent4,
  agent5,
  agent6,
  orchestrator,
  integration,
  monitoring,
}
