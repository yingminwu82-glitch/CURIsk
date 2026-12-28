export const decisionLabels: Record<string, string> = {
  direct: "直接",
  indirect: "间接",
  ambiguous: "歧义",
  unmatched: "未匹配",
};

export const decisionColors: Record<string, string> = {
  direct: "#16a34a",
  indirect: "#2563eb",
  ambiguous: "#d97706",
  unmatched: "#64748b",
};

export const relationshipLabels: Record<string, string> = {
  shareholder_of: "持股",
  subsidiary_of: "子公司",
  director_of: "董事",
  supplier_of: "供应商",
  customer_of: "客户",
  guarantees: "担保",
  parent_of: "母公司",
};

export const kindLabels: Record<string, string> = {
  company: "企业",
  person: "人员",
  fund: "基金",
  other: "其他",
};

export function relationshipLabel(type: string): string {
  return relationshipLabels[type] || type;
}

export function formatDateTime(value?: string | null): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatFullDateTime(value?: string | null): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}
