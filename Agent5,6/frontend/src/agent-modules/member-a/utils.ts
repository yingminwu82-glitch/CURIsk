import {
  getSystemLanguage,
  systemLocale,
  systemTranslate,
} from "../../shared/i18n/systemLanguage";

function label(key: string): string {
  return systemTranslate(getSystemLanguage(), key);
}

export const decisionLabels: Record<string, string> = {
  get direct() { return label("Direct"); },
  get indirect() { return label("Indirect"); },
  get ambiguous() { return label("Ambiguous"); },
  get unmatched() { return label("Unmatched"); },
};

export const decisionColors: Record<string, string> = {
  direct: "#16a34a",
  indirect: "#2563eb",
  ambiguous: "#d97706",
  unmatched: "#64748b",
};

export const relationshipLabels: Record<string, string> = {
  get shareholder_of() { return label("Shareholder"); },
  get subsidiary_of() { return label("Subsidiary"); },
  get director_of() { return label("Director"); },
  get supplier_of() { return label("Supplier"); },
  get customer_of() { return label("Customer"); },
  get guarantees() { return label("Guarantee"); },
  get parent_of() { return label("Parent company"); },
};

export const kindLabels: Record<string, string> = {
  get company() { return label("Company"); },
  get person() { return label("Person"); },
  get fund() { return label("Fund"); },
  get other() { return label("Other"); },
};

export function relationshipLabel(type: string): string {
  const labels = relationshipLabels as Record<string, string>;
  return labels[type] || type;
}

export function formatDateTime(value?: string | null): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(systemLocale(getSystemLanguage()), {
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
  return new Intl.DateTimeFormat(systemLocale(getSystemLanguage()), {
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
