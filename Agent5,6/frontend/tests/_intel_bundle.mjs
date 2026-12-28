// src/pages/corporate/shared.tsx
var DIMENSIONS = [
  { id: "financial_risk", label: "Financial", full: "Financial Risk" },
  { id: "legal_regulatory_risk", label: "Legal", full: "Legal & Regulatory Risk" },
  { id: "reputation_risk", label: "Reputation", full: "Reputation Risk" },
  { id: "operational_risk", label: "Operational", full: "Operational Risk" },
  { id: "transaction_risk", label: "Transaction", full: "Transaction Risk" },
  { id: "cyber_network_risk", label: "Cyber", full: "Cyber & Network Risk" }
];
var DIMENSION_KEYS = DIMENSIONS.map((d) => d.id);

// src/pages/corporate/intel/scenario.ts
function clampScore(v) {
  return Math.max(0, Math.min(100, Math.round(v * 10) / 10));
}
function simulateScore(scores, weights) {
  const available = DIMENSION_KEYS.filter((k) => scores[k] != null);
  const totalWeight = available.reduce((s, k) => s + (weights[k] ?? 0), 0);
  if (available.length === 0) {
    return {
      score: null,
      completeness: "EMPTY",
      weightCoverage: 0,
      dimensions: DIMENSION_KEYS.map((k) => ({ id: k, score: null, weight: weights[k] ?? 0, effectiveWeight: null, contribution: null }))
    };
  }
  const dimensions = DIMENSION_KEYS.map((k) => {
    const s = scores[k];
    if (s == null || totalWeight <= 0) {
      return { id: k, score: s ?? null, weight: weights[k] ?? 0, effectiveWeight: null, contribution: null };
    }
    const ew = (weights[k] ?? 0) / totalWeight;
    return { id: k, score: s, weight: weights[k] ?? 0, effectiveWeight: ew, contribution: ew * s };
  });
  const raw = dimensions.reduce((acc, d) => acc + (d.contribution ?? 0), 0);
  return {
    score: Math.round(raw * 100) / 100,
    completeness: available.length === DIMENSION_KEYS.length ? "COMPLETE" : "PARTIAL",
    weightCoverage: Math.round(totalWeight * 1e6) / 1e6,
    dimensions
  };
}

// src/pages/corporate/intel/propagation.ts
var PROPAGATION_MODEL = [
  { from: "cyber_network_risk", to: "reputation_risk", strength: 0.8, rationale: "A cyber/network incident can damage reputation." },
  { from: "cyber_network_risk", to: "operational_risk", strength: 0.7, rationale: "A network incident can disrupt operations." },
  { from: "cyber_network_risk", to: "legal_regulatory_risk", strength: 0.6, rationale: "A data breach can trigger regulatory action." },
  { from: "legal_regulatory_risk", to: "financial_risk", strength: 0.75, rationale: "Fines and litigation increase financial burden." },
  { from: "legal_regulatory_risk", to: "reputation_risk", strength: 0.65, rationale: "Regulatory action can harm reputation." },
  { from: "legal_regulatory_risk", to: "operational_risk", strength: 0.4, rationale: "Regulatory restrictions can constrain operations." },
  { from: "financial_risk", to: "operational_risk", strength: 0.6, rationale: "Funding constraints can impair operations." },
  { from: "financial_risk", to: "transaction_risk", strength: 0.7, rationale: "Financial distress weakens counterparty confidence." },
  { from: "reputation_risk", to: "transaction_risk", strength: 0.55, rationale: "Reputational damage can reduce transaction volume." },
  { from: "reputation_risk", to: "financial_risk", strength: 0.5, rationale: "Reputational damage can hurt revenue and financing." },
  { from: "operational_risk", to: "reputation_risk", strength: 0.6, rationale: "Operational failures can damage reputation." },
  { from: "operational_risk", to: "financial_risk", strength: 0.55, rationale: "Operational disruption causes financial loss." },
  { from: "transaction_risk", to: "financial_risk", strength: 0.7, rationale: "Transaction losses hit financial results." },
  { from: "transaction_risk", to: "legal_regulatory_risk", strength: 0.45, rationale: "Suspicious transactions can trigger compliance review." }
];
var NAME = Object.fromEntries(DIMENSIONS.map((d) => [d.id, d.full]));
function computePropagation(scores, maxDepth = 2) {
  const starts = Object.keys(scores).filter((k) => scores[k] != null && scores[k] > 0);
  if (starts.length === 0) return [];
  const adjacency = {};
  for (const e of PROPAGATION_MODEL) {
    if (!adjacency[e.from]) adjacency[e.from] = [];
    adjacency[e.from].push(e);
  }
  const paths = [];
  const walk = (start, current, visited, edges) => {
    for (const e of adjacency[current] ?? []) {
      if (visited.includes(e.to)) continue;
      const nextEdges = [...edges, e];
      const nextVisited = [...visited, e.to];
      const product = nextEdges.reduce((p, x) => p * x.strength, 1);
      const strength = Math.min(1, scores[start] / 100 * product);
      paths.push({ nodes: nextVisited, edges: nextEdges, startScore: scores[start], strength: Math.round(strength * 1e3) / 1e3, status: "INFERRED" });
      if (nextEdges.length < maxDepth) walk(start, e.to, nextVisited, nextEdges);
    }
  };
  for (const s of starts) walk(s, s, [s], []);
  return paths.sort((a, b) => b.strength - a.strength);
}
export {
  clampScore,
  computePropagation,
  simulateScore
};
