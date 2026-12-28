// Agent 6 — pattern-based Chinese rendering for backend-generated dynamic sentences (ids / numbers embedded).
// Backend data and API values are never modified; only the displayed string is composed in Chinese.
import type { A6Language } from './types'

type L = Exclude<A6Language, 'en'>

const pick = (lang: L, cn: string, tw: string) => (lang === 'zh-CN' ? cn : tw)

const LEVEL: Record<string, [string, string]> = {
  CRITICAL: ['严重', '嚴重'], HIGH: ['高', '高'], MEDIUM: ['中', '中'], LOW: ['低', '低'], UNKNOWN: ['未知', '未知'],
  IMMEDIATE: ['立即', '立即'], URGENT: ['紧急', '緊急'], SOON: ['尽快', '儘快'], ROUTINE: ['常规', '常規'],
  SHORT_TERM: ['短期', '短期'], MEDIUM_TERM: ['中期', '中期'], LONG_TERM: ['长期', '長期'],
  PENDING_APPROVAL: ['待批准', '待批准'], ENABLED: ['已启用', '已啟用'], DISABLED: ['已停用', '已停用'],
}
const level = (lang: L, code: string) => { const v = LEVEL[code]; return v ? pick(lang, v[0], v[1]) : code }

const DIM_LABEL: Record<string, [string, string]> = {
  'Financial Risk': ['财务风险', '財務風險'],
  'Legal & Regulatory Risk': ['法律与监管风险', '法律與監管風險'],
  'Reputation Risk': ['声誉风险', '聲譽風險'],
  'Operational Risk': ['运营风险', '營運風險'],
  'Transaction Risk': ['交易风险', '交易風險'],
  'Cyber & Network Risk': ['网络安全风险', '網路安全風險'],
  financial_risk: ['财务风险', '財務風險'],
  legal_regulatory_risk: ['法律与监管风险', '法律與監管風險'],
  reputation_risk: ['声誉风险', '聲譽風險'],
  operational_risk: ['运营风险', '營運風險'],
  transaction_risk: ['交易风险', '交易風險'],
  cyber_network_risk: ['网络安全风险', '網路安全風險'],
}
const dimLabel = (lang: L, name: string) => { const v = DIM_LABEL[name]; return v ? pick(lang, v[0], v[1]) : name }

const DIM_SHORT: Record<string, [string, string]> = {
  'legal & regulatory': ['法律与监管', '法律與監管'],
  'cyber & network': ['网络', '網路'],
  financial: ['财务', '財務'],
  operational: ['运营', '營運'],
  reputation: ['声誉', '聲譽'],
  transaction: ['交易', '交易'],
}
function dimsList(lang: L, s: string): string {
  let out = s
  for (const k of Object.keys(DIM_SHORT)) out = out.split(k).join(pick(lang, DIM_SHORT[k][0], DIM_SHORT[k][1]))
  return out
}

const CATEGORY: Record<string, [string, string]> = {
  'Credit Impact': ['信贷影响', '信貸影響'],
  'Repayment Risk': ['还款风险', '還款風險'],
  'Banking Relationship Impact': ['银行关系影响', '銀行關係影響'],
  'Transaction Impact': ['交易影响', '交易影響'],
  'Collateral and Guarantee Impact': ['抵押品与担保影响', '抵押品與擔保影響'],
  'Regulatory and Compliance Impact': ['监管与合规影响', '監管與合規影響'],
  'Direct Impact': ['直接影响', '直接影響'],
  'Indirect Impact': ['间接影响', '間接影響'],
}
const catLabel = (lang: L, name: string) => { const v = CATEGORY[name]; return v ? pick(lang, v[0], v[1]) : name }

function findingsList(lang: L, s: string): string {
  let out = s
  for (const k of Object.keys(CATEGORY).sort((a, b) => b.length - a.length)) out = out.split(k).join(pick(lang, CATEGORY[k][0], CATEGORY[k][1]))
  for (const k of ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN']) out = out.split(new RegExp(`\\b${k}\\b`, 'g')).join(level(lang, k))
  return out
}

const RULE_NAMES: Record<string, [string, string]> = {
  'Material banking impact': ['重大银行业务影响', '重大銀行業務影響'],
  'Exposure at risk threshold': ['风险敞口金额阈值', '風險敞口金額閾值'],
  'High risk dimension warning': ['高风险维度预警', '高風險維度預警'],
  'Near-term facility maturity': ['额度临近到期', '額度臨近到期'],
  'High impact with low evidence confidence': ['高影响且证据置信度低', '高影響且證據置信度低'],
  'Impact level increased': ['影响等级上升', '影響等級上升'],
}

function basisText(lang: L, b: string): string {
  if (b.startsWith('SCENARIO:')) {
    const parts = b.split(':')
    return `${pick(lang, '情境', '情境')} ${parts[1] ?? ''} · ${pick(lang, '可能受影响敞口', '可能受影響敞口')}`
  }
  const map: Record<string, [string, string]> = {
    RECORDED_OUTSTANDING_EXPOSURE: ['已记录未偿敞口', '已記錄未償敞口'],
    RECORDED_FACILITY_DATA: ['已记录额度数据', '已記錄額度資料'],
  }
  const v = map[b]
  return v ? pick(lang, v[0], v[1]) : b
}

const DASH = '[—–-]'
const ELL = '\\.\\.\\.'
void ELL

type Pattern = { re: RegExp; cn: (g: string[], lang: L) => string; tw: (g: string[], lang: L) => string }

const PATTERNS: Pattern[] = [
  // ---------------- impact summary (full) ----------------
  {
    re: /^Agent 6 banking impact assessment for (.+?) \(entity ([^)]+)\), based on Agent 5 snapshot (\S+) \(risk score ([^,]+), risk level ([^)]+)\)\. Overall banking impact: ([A-Z_]+); confidence: ([A-Z_]+); time horizon: ([A-Z_]+)\. Findings: (.+)\. Impact levels, confidence, priority and recommended actions are Agent 6 assessments independent of Agent 5's authoritative risk score and risk level\.$/,
    cn: (g, l) => `Agent 6 对 ${g[0]}（实体 ${g[1]}）的银行业务影响评估，基于 Agent 5 快照 ${g[2]}（风险评分 ${g[3]}，风险等级 ${level(l, g[4])}）。整体银行业务影响：${level(l, g[5])}；置信度：${level(l, g[6])}；时间范围：${level(l, g[7])}。影响发现：${findingsList(l, g[8])}。影响等级、置信度、优先级与建议行动均为 Agent 6 的独立评估，不依赖 Agent 5 的权威风险评分与风险等级。`,
    tw: (g, l) => `Agent 6 對 ${g[0]}（實體 ${g[1]}）的銀行業務影響評估，基於 Agent 5 快照 ${g[2]}（風險評分 ${g[3]}，風險等級 ${level(l, g[4])}）。整體銀行業務影響：${level(l, g[5])}；置信度：${level(l, g[6])}；時間範圍：${level(l, g[7])}。影響發現：${findingsList(l, g[8])}。影響等級、置信度、優先級與建議行動均為 Agent 6 的獨立評估，不依賴 Agent 5 的權威風險評分與風險等級。`,
  },
  // ---------------- finding rationales ----------------
  {
    re: /^Highest credit-relevant Agent 5 dimension score = ([\d.]+)\/100 \(([^)]+)\) with (\d+) active facility\(ies\), recorded outstanding exposure ([\d.]+)\s?([A-Z]*)\.\s*$/,
    cn: (g, l) => `最高信贷相关 Agent 5 维度评分 = ${g[0]}/100（${dimsList(l, g[1])}），共 ${g[2]} 笔有效额度，已记录未偿敞口 ${g[3]} ${g[4]}。`,
    tw: (g, l) => `最高信貸相關 Agent 5 維度評分 = ${g[0]}/100（${dimsList(l, g[1])}），共 ${g[2]} 筆有效額度，已記錄未償敞口 ${g[3]} ${g[4]}。`,
  },
  {
    re: /^Agent 5 financial risk dimension score = ([\d.]+)\/100 with recorded outstanding exposure ([\d.]+)\s?([A-Z]*); next payment \/ nearest maturity in (\d+) day\(s\)\.$/,
    cn: g => `Agent 5 财务风险维度评分 = ${g[0]}/100，已记录未偿敞口 ${g[1]} ${g[2]}；下次还款／最近到期在 ${g[3]} 天后。`,
    tw: g => `Agent 5 財務風險維度評分 = ${g[0]}/100，已記錄未償敞口 ${g[1]} ${g[2]}；下次還款／最近到期在 ${g[3]} 天後。`,
  },
  {
    re: /^Mean of available relationship-relevant Agent 5 dimension scores = ([\d.]+)\/100 \(([^)]+)\); relationship segment (.+?) across (\d+) recorded related party\(ies\)\.$/,
    cn: (g, l) => `关系相关 Agent 5 维度可用评分均值 = ${g[0]}/100（${dimsList(l, g[1])}）；客户细分 ${g[2]}，已记录 ${g[3]} 个关联方。`,
    tw: (g, l) => `關係相關 Agent 5 維度可用評分均值 = ${g[0]}/100（${dimsList(l, g[1])}）；客戶細分 ${g[2]}，已記錄 ${g[3]} 個關聯方。`,
  },
  {
    re: /^Mean of available transaction-relevant Agent 5 dimension scores = ([\d.]+)\/100; (\d+) recorded transaction \/ settlement relationship\(s\)(?: with ([A-Z]+) criticality \(impact level elevated by one step\))?\.$/,
    cn: (g, l) => `交易相关 Agent 5 维度可用评分均值 = ${g[0]}/100；已记录 ${g[1]} 个交易／结算关系${g[2] ? `，关键程度为${level(l, g[2])}（影响等级上调一档）` : ''}。`,
    tw: (g, l) => `交易相關 Agent 5 維度可用評分均值 = ${g[0]}/100；已記錄 ${g[1]} 個交易／結算關係${g[2] ? `，關鍵程度為${level(l, g[2])}（影響等級上調一檔）` : ''}。`,
  },
  {
    re: new RegExp(`^Credit-relevant Agent 5 dimension mean = ([\\d.]+)\\/100; collateral ([\\d.]+) \\+ guarantees ([\\d.]+) vs outstanding ([\\d.]+)\\s?([A-Z]+) ${DASH} recorded collateral \\+ guarantees cover (?:only )?([\\d.]+)% of outstanding exposure, (elevating|reducing) the impact by one step\\.?$`),
    cn: g => `信贷相关 Agent 5 维度均值 = ${g[0]}/100；抵押品 ${g[1]} + 担保 ${g[2]}，对比未偿敞口 ${g[3]} ${g[4]} — 已记录抵押品与担保${g[6] === 'elevating' ? '仅' : ''}覆盖未偿敞口的 ${g[5]}%，影响等级${g[6] === 'elevating' ? '上调' : '下调'}一档。`,
    tw: g => `信貸相關 Agent 5 維度均值 = ${g[0]}/100；抵押品 ${g[1]} + 擔保 ${g[2]}，對比未償敞口 ${g[3]} ${g[4]} — 已記錄抵押品與擔保${g[6] === 'elevating' ? '僅' : ''}覆蓋未償敞口的 ${g[5]}%，影響等級${g[6] === 'elevating' ? '上調' : '下調'}一檔。`,
  },
  {
    re: /^Agent 5 legal & regulatory risk dimension score = ([\d.]+)\/100 with (\d+) recorded legal \/ regulatory event\(s\) in the snapshot context \(([^)]*)\)\.$/,
    cn: g => `Agent 5 法律与监管风险维度评分 = ${g[0]}/100，快照背景中记录了 ${g[1]} 个法律／监管事件（${g[2]}）。`,
    tw: g => `Agent 5 法律與監管風險維度評分 = ${g[0]}/100，快照背景中記錄了 ${g[1]} 個法律／監管事件（${g[2]}）。`,
  },
  {
    re: /^Direct banking exposure: recorded outstanding credit exposure ([\d.]+)\s?([A-Z]*) across (\d+) active facility\(ies\) and (\d+) transaction \/ settlement relationship\(s\)\. Direct impact level is the highest of credit \/ repayment \/ collateral \/ transaction impact \(([A-Z]+)\)\.$/,
    cn: (g, l) => `直接银行敞口：已记录未偿信贷敞口 ${g[0]} ${g[1]}，涵盖 ${g[2]} 笔有效额度及 ${g[3]} 个交易／结算关系。直接影响等级取信贷／还款／抵押品／交易影响中的最高值（${level(l, g[4])}）。`,
    tw: (g, l) => `直接銀行敞口：已記錄未償信貸敞口 ${g[0]} ${g[1]}，涵蓋 ${g[2]} 筆有效額度及 ${g[3]} 個交易／結算關係。直接影響等級取信貸／還款／抵押品／交易影響中的最高值（${level(l, g[4])}）。`,
  },
  {
    re: /^Rule-based indirect impact inference from the mean reputation \/ operational Agent 5 dimension score = ([\d.]+)\/100; (\d+) related part\(ies\) recorded in the relationship profile \(([^)]*)\)\. No exposure data exists for related parties, so indirect exposure is not quantified\.$/,
    cn: g => `基于 Agent 5 声誉／运营维度平均评分 = ${g[0]}/100 的规则推断间接影响；关系档案中记录了 ${g[1]} 个关联方（${g[2]}）。无关联方敞口数据，因此间接敞口未量化。`,
    tw: g => `基於 Agent 5 聲譽／營運維度平均評分 = ${g[0]}/100 的規則推斷間接影響；關係檔案中記錄了 ${g[1]} 個關聯方（${g[2]}）。無關聯方敞口資料，因此間接敞口未量化。`,
  },
  // ---------------- alert titles ----------------
  { re: /^Banking impact ([A-Z]+): (.+)$/, cn: (g, l) => `银行业务影响 ${level(l, g[0])}：${g[1]}`, tw: (g, l) => `銀行業務影響 ${level(l, g[0])}：${g[1]}` },
  { re: /^Exposure at risk ([\d.,]+)\s?([A-Z]*) ≥ threshold ([\d.,]+)$/, cn: g => `风险敞口金额 ${g[0]} ${g[1]} ≥ 阈值 ${g[2]}`, tw: g => `風險敞口金額 ${g[0]} ${g[1]} ≥ 閾值 ${g[2]}` },
  { re: /^High (.+?) score (\d+)\/100 — (.+)$/, cn: (g, l) => `高${dimLabel(l, g[0])}评分 ${g[1]}/100 — ${g[2]}`, tw: (g, l) => `高${dimLabel(l, g[0])}評分 ${g[1]}/100 — ${g[2]}` },
  { re: /^Facility (\S+) matures in (\d+) day\(s\) — (.+)$/, cn: g => `额度 ${g[0]} 将于 ${g[1]} 天后到期 — ${g[2]}`, tw: g => `額度 ${g[0]} 將於 ${g[1]} 天後到期 — ${g[2]}` },
  { re: /^High impact \(([A-Z]+)\) with low evidence confidence — (.+)$/, cn: (g, l) => `高影响（${level(l, g[0])}）且证据置信度低 — ${g[1]}`, tw: (g, l) => `高影響（${level(l, g[0])}）且證據置信度低 — ${g[1]}` },
  { re: /^Banking impact level increased ([A-Z]+) → ([A-Z]+) — (.+)$/, cn: (g, l) => `银行业务影响等级上升 ${level(l, g[0])} → ${level(l, g[1])} — ${g[2]}`, tw: (g, l) => `銀行業務影響等級上升 ${level(l, g[0])} → ${level(l, g[1])} — ${g[2]}` },
  // ---------------- trigger subjects ----------------
  { re: /^Agent 6 impact assessment (\S+) overall impact level ([A-Z]+) \(confidence ([A-Z]+), horizon ([A-Z_]+)\)\.$/, cn: (g, l) => `Agent 6 影响评估 ${g[0]} 整体影响等级 ${level(l, g[1])}（置信度 ${level(l, g[2])}，时间范围 ${level(l, g[3])}）。`, tw: (g, l) => `Agent 6 影響評估 ${g[0]} 整體影響等級 ${level(l, g[1])}（置信度 ${level(l, g[2])}，時間範圍 ${level(l, g[3])}）。` },
  { re: /^Exposure at risk ([\d.]+)\s?([A-Z]*) \((.+)\) ≥ threshold ([\d.]+)\.$/, cn: (g, l) => `风险敞口金额 ${g[0]} ${g[1]}（${basisText(l, g[2])}）≥ 阈值 ${g[3]}。`, tw: (g, l) => `風險敞口金額 ${g[0]} ${g[1]}（${basisText(l, g[2])}）≥ 閾值 ${g[3]}。` },
  { re: /^Agent 5 dimension score (\w+) = ([\d.]+)\/100 ≥ threshold ([\d.]+) in snapshot (\S+)\.$/, cn: (g, l) => `Agent 5 维度评分 ${dimLabel(l, g[0])} = ${g[1]}/100 ≥ 阈值 ${g[2]}（快照 ${g[3]}）。`, tw: (g, l) => `Agent 5 維度評分 ${dimLabel(l, g[0])} = ${g[1]}/100 ≥ 閾值 ${g[2]}（快照 ${g[3]}）。` },
  { re: /^Facility (\S+) matures on (\S+) \((\d+) day\(s\)\) with recorded outstanding ([\d.]+)\s?([A-Z]*); impact level ([A-Z]+)\.$/, cn: (g, l) => `额度 ${g[0]} 将于 ${g[1]} 到期（${g[2]} 天后），已记录未偿金额 ${g[3]} ${g[4]}；影响等级 ${level(l, g[5])}。`, tw: (g, l) => `額度 ${g[0]} 將於 ${g[1]} 到期（${g[2]} 天後），已記錄未償金額 ${g[3]} ${g[4]}；影響等級 ${level(l, g[5])}。` },
  { re: /^Impact level ([A-Z]+) with Agent 5 evidence confidence ([\d.]+) < ([\d.]+) \(snapshot (\S+)\)\.$/, cn: (g, l) => `影响等级 ${level(l, g[0])}，Agent 5 证据置信度 ${g[1]} < ${g[2]}（快照 ${g[3]}）。`, tw: (g, l) => `影響等級 ${level(l, g[0])}，Agent 5 證據置信度 ${g[1]} < ${g[2]}（快照 ${g[3]}）。` },
  { re: /^Impact level increased from ([A-Z]+) \((\S+)\) to ([A-Z]+) \((\S+)\)\.$/, cn: (g, l) => `影响等级由 ${level(l, g[0])}（${g[1]}）上升至 ${level(l, g[2])}（${g[3]}）。`, tw: (g, l) => `影響等級由 ${level(l, g[0])}（${g[1]}）上升至 ${level(l, g[2])}（${g[3]}）。` },
  // ---------------- early warning signal details ----------------
  { re: /^Agent 5 (.+?) score ([\d.]+)\/100 ≥ threshold ([\d.]+)\.$/, cn: (g, l) => `Agent 5 ${dimLabel(l, g[0])}评分 ${g[1]}/100 ≥ 阈值 ${g[2]}。`, tw: (g, l) => `Agent 5 ${dimLabel(l, g[0])}評分 ${g[1]}/100 ≥ 閾值 ${g[2]}。` },
  { re: /^Agent 5 (.+?) score ([\d.]+)\/100 is within 10 points of the early-warning threshold ([\d.]+)\.$/, cn: (g, l) => `Agent 5 ${dimLabel(l, g[0])}评分 ${g[1]}/100 距早期预警阈值 ${g[2]} 不足 10 分。`, tw: (g, l) => `Agent 5 ${dimLabel(l, g[0])}評分 ${g[1]}/100 距早期預警閾值 ${g[2]} 不足 10 分。` },
  // ---------------- alert summaries ----------------
  { re: /^Agent 5 snapshot (\S+) records (.+?) at ([\d.]+)\/100 \(early-warning threshold ([\d.]+)\)\. Agent 6 impact level for this entity is ([A-Z]+)\.$/, cn: (g, l) => `Agent 5 快照 ${g[0]} 记录 ${dimLabel(l, g[1])} 为 ${g[2]}/100（早期预警阈值 ${g[3]}）。该实体的 Agent 6 影响等级为 ${level(l, g[4])}。`, tw: (g, l) => `Agent 5 快照 ${g[0]} 記錄 ${dimLabel(l, g[1])} 為 ${g[2]}/100（早期預警閾值 ${g[3]}）。該實體的 Agent 6 影響等級為 ${level(l, g[4])}。` },
  { re: /^Recorded \/ scenario-derived exposure at risk for (.+?) is ([\d.,]+)\s?([A-Z]*) \(basis: (.+?); DERIVED from recorded facility exposure\), at or above the Agent 6 alert threshold ([\d.,]+)\. Impact level ([A-Z]+)\.$/, cn: (g, l) => `${g[0]} 的已记录／情境推导风险敞口金额为 ${g[1]} ${g[2]}（依据：${basisText(l, g[3])}；由已记录额度敞口推算（DERIVED）），达到或超过 Agent 6 告警阈值 ${g[4]}。影响等级 ${level(l, g[5])}。`, tw: (g, l) => `${g[0]} 的已記錄／情境推導風險敞口金額為 ${g[1]} ${g[2]}（依據：${basisText(l, g[3])}；由已記錄額度敞口推算（DERIVED）），達到或超過 Agent 6 告警閾值 ${g[4]}。影響等級 ${level(l, g[5])}。` },
  { re: /^Agent 6 banking impact assessment (\S+) for (.+?) is rated ([A-Z]+) \(confidence ([A-Z]+), time horizon ([A-Z_]+)\)\. Basis: ([\s\S]*)$/, cn: (g, l) => `Agent 6 银行业务影响评估 ${g[0]} 对 ${g[1]} 的评级为 ${level(l, g[2])}（置信度 ${level(l, g[3])}，时间范围 ${level(l, g[4])}）。依据：${g[5]}`, tw: (g, l) => `Agent 6 銀行業務影響評估 ${g[0]} 對 ${g[1]} 的評級為 ${level(l, g[2])}（置信度 ${level(l, g[3])}，時間範圍 ${level(l, g[4])}）。依據：${g[5]}` },
  // ---------------- action rationale (escalation) ----------------
  { re: /^Overall Agent 6 banking impact level = ([A-Z]+) \(Agent 5 snapshot (\S+), risk score ([\d.]+)\)\.$/, cn: (g, l) => `整体 Agent 6 银行业务影响等级 = ${level(l, g[0])}（Agent 5 快照 ${g[1]}，风险评分 ${g[2]}）。`, tw: (g, l) => `整體 Agent 6 銀行業務影響等級 = ${level(l, g[0])}（Agent 5 快照 ${g[1]}，風險評分 ${g[2]}）。` },
  // ---------------- action titles / rationales ----------------
  { re: /^Credit review for (.+)$/, cn: g => `${g[0]} 的信贷复核`, tw: g => `${g[0]} 的信貸複核` },
  { re: /^Convene a credit review of the recorded facilities \(outstanding exposure ([\d.]+)\s?([A-Z]*)\) in light of the Agent 5 assessment and Agent 6 credit impact finding\.$/, cn: g => `结合 Agent 5 评估与 Agent 6 信贷影响发现，对已记录额度（未偿敞口 ${g[0]} ${g[1]}）召开信贷复核。`, tw: g => `結合 Agent 5 評估與 Agent 6 信貸影響發現，對已記錄額度（未償敞口 ${g[0]} ${g[1]}）召開信貸複核。` },
  { re: /^Triggered by (.+?) = ([A-Z]+) \(rationale: ([\s\S]*)\)$/, cn: (g, l) => `触发依据：${catLabel(l, g[0])} = ${level(l, g[1])}（理由：${applyDynamicServerPatterns(l, g[2].trim()) ?? g[2].trim()}）`, tw: (g, l) => `觸發依據：${catLabel(l, g[0])} = ${level(l, g[1])}（理由：${applyDynamicServerPatterns(l, g[2].trim()) ?? g[2].trim()}）` },
  { re: /^Triggered by (.+?) = ([A-Z]+) \(time horizon ([A-Z_]+)\); ([\s\S]+)$/, cn: (g, l) => `触发依据：${catLabel(l, g[0])} = ${level(l, g[1])}（时间范围 ${level(l, g[2])}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}`, tw: (g, l) => `觸發依據：${catLabel(l, g[0])} = ${level(l, g[1])}（時間範圍 ${level(l, g[2])}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}` },
  { re: /^Triggered by (.+?) = ([A-Z]+) \(coverage ratio ([\d.]+)\); ([\s\S]+)$/, cn: (g, l) => `触发依据：${catLabel(l, g[0])} = ${level(l, g[1])}（覆盖率 ${g[2]}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}`, tw: (g, l) => `觸發依據：${catLabel(l, g[0])} = ${level(l, g[1])}（覆蓋率 ${g[2]}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}` },
  { re: /^Triggered by (.+?) = ([A-Z]+) \(segment ([^)]+)\); ([\s\S]+)$/, cn: (g, l) => `触发依据：${catLabel(l, g[0])} = ${level(l, g[1])}（客户细分 ${g[2]}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}`, tw: (g, l) => `觸發依據：${catLabel(l, g[0])} = ${level(l, g[1])}（客戶細分 ${g[2]}）；${applyDynamicServerPatterns(l, g[3]) ?? g[3]}` },
  { re: /^Triggered by (.+?) = ([A-Z]+); ([\s\S]+)$/, cn: (g, l) => `触发依据：${catLabel(l, g[0])} = ${level(l, g[1])}；${applyDynamicServerPatterns(l, g[2]) ?? g[2]}`, tw: (g, l) => `觸發依據：${catLabel(l, g[0])} = ${level(l, g[1])}；${applyDynamicServerPatterns(l, g[2]) ?? g[2]}` },
  // ---------------- lifecycle / case notes ----------------
  { re: /^ASSUMPTION: potentially_affected_exposure × user-supplied loss_rate ([\d.]+)\. Loss rate is an explicit scenario input, not an Agent 6 estimate\.$/, cn: g => `假设：potentially_affected_exposure × 用户提供的 loss_rate ${g[0]}。损失率为明确的情境输入，并非 Agent 6 的估计。`, tw: g => `假設：potentially_affected_exposure × 使用者提供的 loss_rate ${g[0]}。損失率為明確的情境輸入，並非 Agent 6 的估計。` },
  { re: /^Investigation case (\S+) created\.$/, cn: g => `调查案件 ${g[0]} 已创建。`, tw: g => `調查個案 ${g[0]} 已建立。` },
  { re: /^Alert created by rule '(.+?)'\.?$/, cn: (g, l) => `告警由规则「${RULE_NAMES[g[0]] ? pick(l, RULE_NAMES[g[0]][0], RULE_NAMES[g[0]][1]) : g[0]}」触发创建。`, tw: (g, l) => `告警由規則「${RULE_NAMES[g[0]] ? pick(l, RULE_NAMES[g[0]][0], RULE_NAMES[g[0]][1]) : g[0]}」觸發建立。` },
  { re: /^Outcome: (.+)$/, cn: g => `结果：${g[0]}`, tw: g => `結果：${g[0]}` },
]

/** Try the dynamic server-text patterns. Returns null when no pattern matches. */
export function applyDynamicServerPatterns(language: L, text: string): string | null {
  const investigation = text.match(/^Investigation: ([\s\S]+)$/)
  if (investigation) {
    const inner = applyDynamicServerPatterns(language, investigation[1]) ?? investigation[1]
    return language === 'zh-CN' ? `调查：${inner}` : `調查：${inner}`
  }
  for (const p of PATTERNS) {
    const m = text.match(p.re)
    if (m) return (language === 'zh-CN' ? p.cn : p.tw)(m.slice(1), language)
  }
  return null
}
