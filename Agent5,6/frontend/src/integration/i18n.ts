export type Lang = 'zh' | 'zh-TW' | 'en'

const zh = {
  back: '返回主驾驶舱',
  title: '统一集成工作台',
  subtitle: 'Enterprise Risk Intelligence · 采集 → 匹配 → 检测 → 验证 → 入库 → 风险评估 → 影响评估 → 预警',
  refresh: '刷新',
  guide: '引导',
  orchestratorMode: 'C Orchestrator 模式',
  pipelineMode: 'Gateway 流水线模式',

  enterprise: '目标企业',
  selectEntity: '选择企业',
  run: '一键运行完整流程',
  running: '运行中…',
  orchestratorRun: '发起人工复核任务（Orchestrator · external）',
  orchestrating: '任务执行中…',
  orchestratorHint: '点击「一键运行完整流程」：先由 C Orchestrator（external 模式）经 Gateway 编排 Agent 1 采集 → Agent 2 匹配 → Agent 3 检测 → Agent 4 验证；随后 Gateway 流水线完成 C 入库 → Agent 5 风险评估 → Agent 6 影响评估 → Agent 6 预警评估。若产生高风险预警或重要事件，将进入人工复核等待状态。',
  runStatus: '运行状态',
  lastRun: '最近一次运行',
  noRunYet: '暂无运行记录',
  history: '任务历史',
  historyEmpty: '暂无历史运行，点击上方按钮开始第一次运行。',
  view: '查看',
  current: '当前',
  step: '步骤',

  status_pending: '待执行',
  status_running: '运行中',
  status_success: '成功',
  status_failed: '失败',
  status_skipped: '已跳过',
  run_pending: '排队中',
  run_running: '运行中',
  run_ok: '成功',
  run_partial: '部分成功',
  run_failed: '失败',
  run_waiting_review: '等待人工复核',
  run_completed: '已完成',

  step_collect: '采集',
  step_match: '匹配',
  step_detect: '检测',
  step_verify: '验证',
  step_ingest: '入库',
  step_assess: '风险评估',
  step_impact: '影响评估',
  step_alert: '预警评估',

  duration: '耗时',
  inputCount: '输入数量',
  outputCount: '输出数量',
  reason: '说明',
  failReason: '失败原因',
  skipReason: '跳过原因',
  stepDetail: '步骤详情',
  clickToExpand: '点击步骤查看详情',
  bandOrchestrator: 'C Orchestrator · external 编排 Agent 1 → Agent 2 → Agent 3 → Agent 4',
  bandGateway: 'Gateway 流水线 · 入库 + Agent 5 风险评估 → Agent 6 影响评估 / 预警评估',
  stepAgent: '负责 Agent',
  stepOwner: '编排方',
  ownerOrchestrator: 'C Orchestrator（external）',
  ownerGateway: 'Gateway 流水线',
  orchestratorTag: 'Orchestrator',
  rawSummary: '原始摘要',
  noDetail: '无附加说明',

  resultsTitle: '风险情报结果',
  emptyTitle: '尚未运行流程',
  emptyHint: '选择企业后点击「一键运行完整流程」，8 个步骤的执行状态与风险评估结果将在此展示。',
  loading: '加载中…',
  loadError: '加载失败',
  runError: '运行请求失败',
  noData: '暂无数据',
  notAvailable: '—',
  yes: '是',
  no: '否',

  kpiRiskScore: 'Agent 5 风险评分',
  kpiRiskLevel: '风险等级',
  kpiEvidenceConfidence: '证据置信度',
  kpiImpactLevel: 'Agent 6 影响等级',
  kpiAlerts: '预警数量',
  kpiManualReview: '人工复核状态',
  reviewRequired: '需要人工复核',
  reviewNotRequired: '无需人工复核',
  reviewPendingHuman: '等待人工复核',

  sectionEntity: '企业信息',
  sectionDocuments: '采集到的文档',
  sectionMatches: '匹配结果',
  sectionEvents: '检测到的事件',
  sectionEvidence: '验证证据',
  sectionAgent5: 'Agent 5 风险评估',
  sectionConfidence: '证据置信度',
  sectionAgent6: 'Agent 6 影响评估',
  sectionAlerts: '预警评估',
  sectionManualReview: '人工复核',

  entityId: '企业 ID',
  aEntityId: 'A 侧实体 ID',
  companyName: '企业名称',
  aliases: '别名',
  documentId: '文档 ID',
  docTitle: '标题',
  docSource: '来源',
  docPublished: '发布时间',
  matchDecision: '匹配决策',
  matchConfidence: '匹配置信度',
  matchTarget: '目标实体',
  matchReview: '需人工复核',
  eventId: '事件 ID',
  eventType: '事件类型',
  eventDimension: '风险维度',
  eventTitle: '事件标题',
  eventTime: '事件时间',
  eventSeverity: '严重度',
  eventStatus: '事件状态',
  eventVerification: '验证状态',
  evidenceId: '证据 ID',
  evidenceSource: '来源',
  evidenceReliability: '来源可靠性',
  evidenceStatus: '验证状态',
  evidenceSupports: '是否支持事件',
  evidenceNotes: '验证备注',

  scoreMethod: '评分来源：Agent 5 既有确定性评分引擎（后端返回，前端不做二次计算）。',
  dimensionBreakdown: '维度得分',
  dimension: '维度',
  score: '得分',
  weight: '权重',
  status: '状态',
  confidenceScore: '置信度得分',
  confidenceLevel: '置信度等级',
  verifiedCount: '已验证证据',
  unverifiedCount: '未验证证据',
  contradictoryCount: '矛盾证据',
  coverage: '维度覆盖率',
  missingDimensions: '缺失维度',
  missingDims: '缺失维度',
  sourceReliabilityMean: '平均来源可靠性',
  freshnessDays: '平均证据新鲜度（天）',
  humanReviewFlags: '人工复核标记',
  radarTitle: '六维风险画像',
  radarNoData: '当前维度评分均不可用（证据不足）。',

  impactSummary: '影响评估摘要',
  overallImpactLevel: '总体影响等级',
  overallConfidence: '总体置信度',
  timeHorizon: '时间范围',
  findings: '影响发现',
  findingTitle: '发现',
  findingCategory: '类别',
  findingLevel: '影响等级',
  findingConfidence: '置信度',
  findingHorizon: '时间范围',
  findingRationale: '依据',
  recommendedActions: '建议行动',
  actionPriority: '优先级',
  actionOwner: '责任角色',
  actionDeadline: '建议时限',
  exposureSummary: '敞口摘要',
  evidenceGaps: '证据缺口',
  assumptions: '假设',

  alertsCreated: '新建预警',
  alertsSkipped: '跳过重复预警',
  rulesEvaluated: '已评估规则',
  alertTitle: '预警标题',
  alertPriority: '优先级',
  alertStatus: '状态',
  alertUrgency: '紧迫度',
  alertCreatedAt: '创建时间',
  alertRuleFired: '已触发',
  alertNote: '说明',
  noAlertsCreated: '本次未新建预警（规则未触发或已存在重复预警）。',

  gatewaySignal: 'Gateway 运行信号',
  orchestratorSignal: 'C Orchestrator 人工复核队列',
  manualReviewRequiredReason: '等待原因',
  pendingReviews: '待复核事项',
  noPendingReviews: '当前企业没有待处理的人工复核事项。',
  reviewType: '复核类型',
  reviewRef: '关联对象',
  openReviewCenter: '前往人工复核中心',
  orchestratorTask: 'Orchestrator 任务',
  orchestratorTaskStatus: '任务状态',
  orchestratorTaskId: '任务 ID',
  orchestratorFinished: '任务已返回。',
  orchestratorWaiting: '任务已暂停并进入等待人工复核状态，确认/处理待复核事项后可继续。',
  companyNotFound: '未在实体映射中找到该企业，请从下拉列表选择。',
  pipelineVisualization: '流水线可视化 · 8 步',
  reviewTypes: {
    high_risk_alert: '高风险预警',
    important_event: '重要事件',
    evidence_conflict: '证据冲突',
    entity_match: '实体匹配',
  } as Record<string, string>,

  level: {
    CRITICAL: '极高',
    HIGH: '高',
    MEDIUM: '中',
    LOW: '低',
    MINIMAL: '极低',
    UNKNOWN: '未知',
    LIMITED: '有限 (LIMITED)',
    MODERATE: '中等',
    ADEQUATE: '充分',
    PENDING_APPROVAL: '待审批',
    PENDING: '待定',
    ACTIVE: '生效',
  } as Record<string, string>,

  dim: {
    financial_risk: '财务风险',
    legal_regulatory_risk: '法律合规风险',
    reputation_risk: '声誉风险',
    operational_risk: '运营风险',
    transaction_risk: '交易风险',
    cyber_network_risk: '网络风险',
  } as Record<string, string>,
}

const zhTW: Record<keyof typeof zh, unknown> = {
  back: '返回主駕駛艙',
  title: '統一整合工作台',
  subtitle: 'Enterprise Risk Intelligence · 採集 → 匹配 → 偵測 → 驗證 → 入庫 → 風險評估 → 影響評估 → 預警',
  refresh: '重新整理',
  guide: '導覽',
  orchestratorMode: 'C Orchestrator 模式',
  pipelineMode: 'Gateway 流水線模式',

  enterprise: '目標企業',
  selectEntity: '選擇企業',
  run: '一鍵執行完整流程',
  running: '執行中…',
  orchestratorRun: '發起人工複核任務（Orchestrator · external）',
  orchestrating: '任務執行中…',
  orchestratorHint: '點擊「一鍵執行完整流程」：先由 C Orchestrator（external 模式）經 Gateway 編排 Agent 1 採集 → Agent 2 匹配 → Agent 3 偵測 → Agent 4 驗證；隨後 Gateway 流水線完成 C 入庫 → Agent 5 風險評估 → Agent 6 影響評估 → Agent 6 預警評估。若產生高風險預警或重要事件，將進入人工複核等待狀態。',
  runStatus: '運行狀態',
  lastRun: '最近一次運行',
  noRunYet: '暫無運行記錄',
  history: '任務歷史',
  historyEmpty: '暫無歷史運行，點擊上方按鈕開始第一次運行。',
  view: '查看',
  current: '當前',
  step: '步驟',

  status_pending: '待執行',
  status_running: '運行中',
  status_success: '成功',
  status_failed: '失敗',
  status_skipped: '已跳過',
  run_pending: '排隊中',
  run_running: '運行中',
  run_ok: '成功',
  run_partial: '部分成功',
  run_failed: '失敗',
  run_waiting_review: '等待人工複核',
  run_completed: '已完成',

  step_collect: '採集',
  step_match: '匹配',
  step_detect: '偵測',
  step_verify: '驗證',
  step_ingest: '入庫',
  step_assess: '風險評估',
  step_impact: '影響評估',
  step_alert: '預警評估',

  duration: '耗時',
  inputCount: '輸入數量',
  outputCount: '輸出數量',
  reason: '說明',
  failReason: '失敗原因',
  skipReason: '跳過原因',
  stepDetail: '步驟詳情',
  clickToExpand: '點擊步驟查看詳情',
  bandOrchestrator: 'C Orchestrator · external 編排 Agent 1 → Agent 2 → Agent 3 → Agent 4',
  bandGateway: 'Gateway 流水線 · 入庫 + Agent 5 風險評估 → Agent 6 影響評估 / 預警評估',
  stepAgent: '負責 Agent',
  stepOwner: '編排方',
  ownerOrchestrator: 'C Orchestrator（external）',
  ownerGateway: 'Gateway 流水線',
  orchestratorTag: 'Orchestrator',
  rawSummary: '原始摘要',
  noDetail: '無附加說明',

  resultsTitle: '風險情報結果',
  emptyTitle: '尚未運行流程',
  emptyHint: '選擇企業後點擊「一鍵執行完整流程」，8 個步驟的執行狀態與風險評估結果將在此展示。',
  loading: '載入中…',
  loadError: '載入失敗',
  runError: '運行請求失敗',
  noData: '暫無資料',
  notAvailable: '—',
  yes: '是',
  no: '否',

  kpiRiskScore: 'Agent 5 風險評分',
  kpiRiskLevel: '風險等級',
  kpiEvidenceConfidence: '證據信心度',
  kpiImpactLevel: 'Agent 6 影響等級',
  kpiAlerts: '預警數量',
  kpiManualReview: '人工複核狀態',
  reviewRequired: '需要人工複核',
  reviewNotRequired: '無需人工複核',
  reviewPendingHuman: '等待人工複核',

  sectionEntity: '企業資訊',
  sectionDocuments: '採集到的文件',
  sectionMatches: '匹配結果',
  sectionEvents: '偵測到的事件',
  sectionEvidence: '驗證證據',
  sectionAgent5: 'Agent 5 風險評估',
  sectionConfidence: '證據信心度',
  sectionAgent6: 'Agent 6 影響評估',
  sectionAlerts: '預警評估',
  sectionManualReview: '人工複核',

  entityId: '企業 ID',
  aEntityId: 'A 側實體 ID',
  companyName: '企業名稱',
  aliases: '別名',
  documentId: '文件 ID',
  docTitle: '標題',
  docSource: '來源',
  docPublished: '發布時間',
  matchDecision: '匹配決策',
  matchConfidence: '匹配信心度',
  matchTarget: '目標實體',
  matchReview: '需人工複核',
  eventId: '事件 ID',
  eventType: '事件類型',
  eventDimension: '風險維度',
  eventTitle: '事件標題',
  eventTime: '事件時間',
  eventSeverity: '嚴重度',
  eventStatus: '事件狀態',
  eventVerification: '驗證狀態',
  evidenceId: '證據 ID',
  evidenceSource: '來源',
  evidenceReliability: '來源可靠性',
  evidenceStatus: '驗證狀態',
  evidenceSupports: '是否支持事件',
  evidenceNotes: '驗證備註',

  scoreMethod: '評分來源：Agent 5 既有確定性評分引擎（後端回傳，前端不做二次計算）。',
  dimensionBreakdown: '維度得分',
  dimension: '維度',
  score: '得分',
  weight: '權重',
  status: '狀態',
  confidenceScore: '信心度得分',
  confidenceLevel: '信心度等級',
  verifiedCount: '已驗證證據',
  unverifiedCount: '未驗證證據',
  contradictoryCount: '矛盾證據',
  coverage: '維度覆蓋率',
  missingDimensions: '缺失維度',
  missingDims: '缺失維度',
  sourceReliabilityMean: '平均來源可靠性',
  freshnessDays: '平均證據新鮮度（天）',
  humanReviewFlags: '人工複核標記',
  radarTitle: '六維風險畫像',
  radarNoData: '當前維度評分均不可用（證據不足）。',

  impactSummary: '影響評估摘要',
  overallImpactLevel: '總體影響等級',
  overallConfidence: '總體信心度',
  timeHorizon: '時間範圍',
  findings: '影響發現',
  findingTitle: '發現',
  findingCategory: '類別',
  findingLevel: '影響等級',
  findingConfidence: '信心度',
  findingHorizon: '時間範圍',
  findingRationale: '依據',
  recommendedActions: '建議行動',
  actionPriority: '優先級',
  actionOwner: '責任角色',
  actionDeadline: '建議時限',
  exposureSummary: '曝險摘要',
  evidenceGaps: '證據缺口',
  assumptions: '假設',

  alertsCreated: '新建預警',
  alertsSkipped: '跳過重複預警',
  rulesEvaluated: '已評估規則',
  alertTitle: '預警標題',
  alertPriority: '優先級',
  alertStatus: '狀態',
  alertUrgency: '緊迫度',
  alertCreatedAt: '建立時間',
  alertRuleFired: '已觸發',
  alertNote: '說明',
  noAlertsCreated: '本次未新建預警（規則未觸發或已存在重複預警）。',

  gatewaySignal: 'Gateway 運行訊號',
  orchestratorSignal: 'C Orchestrator 人工複核佇列',
  manualReviewRequiredReason: '等待原因',
  pendingReviews: '待複核事項',
  noPendingReviews: '當前企業沒有待處理的人工複核事項。',
  reviewType: '複核類型',
  reviewRef: '關聯對象',
  openReviewCenter: '前往人工複核中心',
  orchestratorTask: 'Orchestrator 任務',
  orchestratorTaskStatus: '任務狀態',
  orchestratorTaskId: '任務 ID',
  orchestratorFinished: '任務已返回。',
  orchestratorWaiting: '任務已暫停並進入等待人工複核狀態，確認/處理待複核事項後可繼續。',
  companyNotFound: '未在實體映射中找到該企業，請從下拉列表選擇。',
  pipelineVisualization: '流水線視覺化 · 8 步',
  reviewTypes: {
    high_risk_alert: '高風險預警',
    important_event: '重要事件',
    evidence_conflict: '證據衝突',
    entity_match: '實體匹配',
  } as Record<string, string>,

  level: {
    CRITICAL: '極高',
    HIGH: '高',
    MEDIUM: '中',
    LOW: '低',
    MINIMAL: '極低',
    UNKNOWN: '未知',
    LIMITED: '有限 (LIMITED)',
    MODERATE: '中等',
    ADEQUATE: '充分',
    PENDING_APPROVAL: '待審批',
    PENDING: '待定',
    ACTIVE: '生效',
  } as Record<string, string>,

  dim: {
    financial_risk: '財務風險',
    legal_regulatory_risk: '法律合規風險',
    reputation_risk: '聲譽風險',
    operational_risk: '營運風險',
    transaction_risk: '交易風險',
    cyber_network_risk: '網路風險',
  } as Record<string, string>,
}

const en: Record<keyof typeof zh, unknown> = {
  back: 'Back to Main Dashboard',
  title: 'Integration Workspace',
  subtitle: 'Enterprise Risk Intelligence · Collect → Match → Detect → Verify → Ingest → Assess → Impact → Alert',
  refresh: 'Refresh',
  guide: 'Guide',
  orchestratorMode: 'C Orchestrator mode',
  pipelineMode: 'Gateway pipeline',

  enterprise: 'Target company',
  selectEntity: 'Select company',
  run: 'Run full pipeline',
  running: 'Running…',
  orchestratorRun: 'Start human-review task (Orchestrator · external)',
  orchestrating: 'Task running…',
  orchestratorHint: '"Run full pipeline" first lets C Orchestrator (external mode) orchestrate Agent 1 Collect → Agent 2 Match → Agent 3 Detect → Agent 4 Verify through the gateway, then the gateway pipeline runs C ingest → Agent 5 Risk Assessment → Agent 6 Impact Assessment → Agent 6 Alert Evaluation. A high-risk alert or important event pauses the orchestrator task for human review.',
  runStatus: 'Status',
  lastRun: 'Last run',
  noRunYet: 'No runs yet',
  history: 'Run history',
  historyEmpty: 'No previous runs. Use the button above to start the first run.',
  view: 'View',
  current: 'current',
  step: 'Step',

  status_pending: 'Pending',
  status_running: 'Running',
  status_success: 'Success',
  status_failed: 'Failed',
  status_skipped: 'Skipped',
  run_pending: 'Queued',
  run_running: 'Running',
  run_ok: 'Succeeded',
  run_partial: 'Partially succeeded',
  run_failed: 'Failed',
  run_waiting_review: 'Waiting for human review',
  run_completed: 'Completed',

  step_collect: 'Collect',
  step_match: 'Match',
  step_detect: 'Detect',
  step_verify: 'Verify',
  step_ingest: 'Ingest',
  step_assess: 'Risk Assess',
  step_impact: 'Impact',
  step_alert: 'Alert',

  duration: 'Duration',
  inputCount: 'Input',
  outputCount: 'Output',
  reason: 'Note',
  failReason: 'Failure reason',
  skipReason: 'Skip reason',
  stepDetail: 'Step details',
  clickToExpand: 'Click a step to expand details',
  bandOrchestrator: 'C Orchestrator · external orchestrates Agent 1 → Agent 2 → Agent 3 → Agent 4',
  bandGateway: 'Gateway pipeline · Ingest + Agent 5 Risk Assess → Agent 6 Impact / Alert',
  stepAgent: 'Owning agent',
  stepOwner: 'Orchestrated by',
  ownerOrchestrator: 'C Orchestrator (external)',
  ownerGateway: 'Gateway pipeline',
  orchestratorTag: 'Orchestrator',
  rawSummary: 'Raw summary',
  noDetail: 'No additional note',

  resultsTitle: 'Risk Intelligence Results',
  emptyTitle: 'No pipeline run yet',
  emptyHint: 'Select a company and click "Run full pipeline". The status of all 8 steps and the risk results will appear here.',
  loading: 'Loading…',
  loadError: 'Failed to load',
  runError: 'Run request failed',
  noData: 'No data',
  notAvailable: '—',
  yes: 'Yes',
  no: 'No',

  kpiRiskScore: 'Agent 5 Risk Score',
  kpiRiskLevel: 'Risk Level',
  kpiEvidenceConfidence: 'Evidence Confidence',
  kpiImpactLevel: 'Agent 6 Impact Level',
  kpiAlerts: 'Alerts',
  kpiManualReview: 'Manual Review',

  reviewRequired: 'Human review required',
  reviewNotRequired: 'No human review required',
  reviewPendingHuman: 'Pending human review',

  sectionEntity: 'Company information',
  sectionDocuments: 'Collected documents',
  sectionMatches: 'Match results',
  sectionEvents: 'Detected events',
  sectionEvidence: 'Verification evidence',
  sectionAgent5: 'Agent 5 Risk Assessment',
  sectionConfidence: 'Evidence Confidence',
  sectionAgent6: 'Agent 6 Impact Assessment',
  sectionAlerts: 'Alert Evaluation',
  sectionManualReview: 'Manual Review',

  entityId: 'Company ID',
  aEntityId: 'Member A entity ID',
  companyName: 'Company name',
  aliases: 'Aliases',
  documentId: 'Document ID',
  docTitle: 'Title',
  docSource: 'Source',
  docPublished: 'Published',
  matchDecision: 'Decision',
  matchConfidence: 'Confidence',
  matchTarget: 'Target entity',
  matchReview: 'Needs review',
  eventId: 'Event ID',
  eventType: 'Type',
  eventDimension: 'Risk dimension',
  eventTitle: 'Title',
  eventTime: 'Event time',
  eventSeverity: 'Severity',
  eventStatus: 'Event status',
  eventVerification: 'Verification',
  evidenceId: 'Evidence ID',
  evidenceSource: 'Source',
  evidenceReliability: 'Reliability',
  evidenceStatus: 'Verification',
  evidenceSupports: 'Supports event',
  evidenceNotes: 'Verification notes',

  scoreMethod: 'Scores come from the existing deterministic Agent 5 engine (returned by the backend; never recomputed in the browser).',
  dimensionBreakdown: 'Dimension scores',
  dimension: 'Dimension',
  score: 'Score',
  weight: 'Weight',
  status: 'Status',
  confidenceScore: 'Confidence score',
  confidenceLevel: 'Confidence level',
  verifiedCount: 'Verified evidence',
  unverifiedCount: 'Unverified evidence',
  contradictoryCount: 'Contradictory evidence',
  coverage: 'Dimension coverage',
  missingDimensions: 'Missing dimensions',
  missingDims: 'Missing dimensions',
  sourceReliabilityMean: 'Mean source reliability',
  freshnessDays: 'Mean evidence freshness (days)',
  humanReviewFlags: 'Human review flags',
  radarTitle: 'Six-dimension risk profile',
  radarNoData: 'All dimension scores are unavailable (insufficient evidence).',

  impactSummary: 'Impact summary',
  overallImpactLevel: 'Overall impact level',
  overallConfidence: 'Overall confidence',
  timeHorizon: 'Time horizon',
  findings: 'Findings',
  findingTitle: 'Finding',
  findingCategory: 'Category',
  findingLevel: 'Impact level',
  findingConfidence: 'Confidence',
  findingHorizon: 'Time horizon',
  findingRationale: 'Rationale',
  recommendedActions: 'Recommended actions',
  actionPriority: 'Priority',
  actionOwner: 'Owner role',
  actionDeadline: 'Suggested deadline',
  exposureSummary: 'Exposure summary',
  evidenceGaps: 'Evidence gaps',
  assumptions: 'Assumptions',

  alertsCreated: 'New alerts',
  alertsSkipped: 'Duplicate alerts skipped',
  rulesEvaluated: 'Rules evaluated',
  alertTitle: 'Title',
  alertPriority: 'Priority',
  alertStatus: 'Status',
  alertUrgency: 'Urgency',
  alertCreatedAt: 'Created at',
  alertRuleFired: 'Fired',
  alertNote: 'Note',
  noAlertsCreated: 'No new alerts were created in this run (no rule fired or duplicates were skipped).',

  gatewaySignal: 'Gateway run signal',
  orchestratorSignal: 'C Orchestrator human-review queue',
  manualReviewRequiredReason: 'Waiting reason',
  pendingReviews: 'Pending reviews',
  noPendingReviews: 'No pending human-review items for this company.',
  reviewType: 'Review type',
  reviewRef: 'Reference',
  openReviewCenter: 'Open Review Center',
  orchestratorTask: 'Orchestrator task',
  orchestratorTaskStatus: 'Task status',
  orchestratorTaskId: 'Task ID',
  orchestratorFinished: 'The task has returned.',
  orchestratorWaiting: 'The task paused and is waiting for human review. Resume it after the pending reviews are handled.',
  companyNotFound: 'Company not found in the entity map; pick one from the list.',
  pipelineVisualization: 'Pipeline Visualization · 8 steps',
  reviewTypes: {
    high_risk_alert: 'High-risk alert',
    important_event: 'Important event',
    evidence_conflict: 'Evidence conflict',
    entity_match: 'Entity match',
  } as Record<string, string>,

  level: {
    CRITICAL: 'Critical',
    HIGH: 'High',
    MEDIUM: 'Medium',
    LOW: 'Low',
    MINIMAL: 'Minimal',
    UNKNOWN: 'Unknown',
    LIMITED: 'Limited',
    MODERATE: 'Moderate',
    ADEQUATE: 'Adequate',
    PENDING_APPROVAL: 'Pending approval',
    PENDING: 'Pending',
    ACTIVE: 'Active',
  } as Record<string, string>,

  dim: {
    financial_risk: 'Financial',
    legal_regulatory_risk: 'Legal & Regulatory',
    reputation_risk: 'Reputation',
    operational_risk: 'Operational',
    transaction_risk: 'Transaction',
    cyber_network_risk: 'Cyber & Network',
  } as Record<string, string>,
}

export interface Dict {
  back: string
  title: string
  subtitle: string
  refresh: string
  guide: string
  orchestratorMode: string
  pipelineMode: string
  enterprise: string
  selectEntity: string
  run: string
  running: string
  orchestratorRun: string
  orchestrating: string
  orchestratorHint: string
  runStatus: string
  lastRun: string
  noRunYet: string
  history: string
  historyEmpty: string
  view: string
  current: string
  step: string
  status_pending: string
  status_running: string
  status_success: string
  status_failed: string
  status_skipped: string
  run_pending: string
  run_running: string
  run_ok: string
  run_partial: string
  run_failed: string
  run_waiting_review: string
  run_completed: string
  step_collect: string
  step_match: string
  step_detect: string
  step_verify: string
  step_ingest: string
  step_assess: string
  step_impact: string
  step_alert: string
  duration: string
  inputCount: string
  outputCount: string
  reason: string
  failReason: string
  skipReason: string
  stepDetail: string
  clickToExpand: string
  bandOrchestrator: string
  bandGateway: string
  stepAgent: string
  stepOwner: string
  ownerOrchestrator: string
  ownerGateway: string
  orchestratorTag: string
  rawSummary: string
  noDetail: string
  resultsTitle: string
  emptyTitle: string
  emptyHint: string
  loading: string
  loadError: string
  runError: string
  noData: string
  notAvailable: string
  yes: string
  no: string
  kpiRiskScore: string
  kpiRiskLevel: string
  kpiEvidenceConfidence: string
  kpiImpactLevel: string
  kpiAlerts: string
  kpiManualReview: string
  reviewRequired: string
  reviewNotRequired: string
  reviewPendingHuman: string
  sectionEntity: string
  sectionDocuments: string
  sectionMatches: string
  sectionEvents: string
  sectionEvidence: string
  sectionAgent5: string
  sectionConfidence: string
  sectionAgent6: string
  sectionAlerts: string
  sectionManualReview: string
  entityId: string
  aEntityId: string
  companyName: string
  aliases: string
  documentId: string
  docTitle: string
  docSource: string
  docPublished: string
  matchDecision: string
  matchConfidence: string
  matchTarget: string
  matchReview: string
  eventId: string
  eventType: string
  eventDimension: string
  eventTitle: string
  eventTime: string
  eventSeverity: string
  eventStatus: string
  eventVerification: string
  evidenceId: string
  evidenceSource: string
  evidenceReliability: string
  evidenceStatus: string
  evidenceSupports: string
  evidenceNotes: string
  scoreMethod: string
  dimensionBreakdown: string
  dimension: string
  score: string
  weight: string
  status: string
  confidenceScore: string
  confidenceLevel: string
  verifiedCount: string
  unverifiedCount: string
  contradictoryCount: string
  coverage: string
  missingDimensions: string
  missingDims: string
  sourceReliabilityMean: string
  freshnessDays: string
  humanReviewFlags: string
  radarTitle: string
  radarNoData: string
  impactSummary: string
  overallImpactLevel: string
  overallConfidence: string
  timeHorizon: string
  findings: string
  findingTitle: string
  findingCategory: string
  findingLevel: string
  findingConfidence: string
  findingHorizon: string
  findingRationale: string
  recommendedActions: string
  actionPriority: string
  actionOwner: string
  actionDeadline: string
  exposureSummary: string
  evidenceGaps: string
  assumptions: string
  alertsCreated: string
  alertsSkipped: string
  rulesEvaluated: string
  alertTitle: string
  alertPriority: string
  alertStatus: string
  alertUrgency: string
  alertCreatedAt: string
  alertRuleFired: string
  alertNote: string
  noAlertsCreated: string
  gatewaySignal: string
  orchestratorSignal: string
  manualReviewRequiredReason: string
  pendingReviews: string
  noPendingReviews: string
  reviewType: string
  reviewRef: string
  openReviewCenter: string
  orchestratorTask: string
  orchestratorTaskStatus: string
  orchestratorTaskId: string
  orchestratorFinished: string
  orchestratorWaiting: string
  companyNotFound: string
  pipelineVisualization: string
  reviewTypes: Record<string, string>
  level: Record<string, string>
  dim: Record<string, string>
}

export const dict: Record<Lang, Dict> = {
  zh,
  'zh-TW': zhTW as unknown as Dict,
  en: en as unknown as Dict,
}
