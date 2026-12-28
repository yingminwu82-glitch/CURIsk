import type { ReactNode } from "react";

interface StatCardProps {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  accent?: "blue" | "green" | "amber" | "red" | "slate" | "violet";
}

export function StatCard({
  label,
  value,
  hint,
  accent = "blue",
}: StatCardProps) {
  return (
    <div className={`stat-card accent-${accent}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint ? <div className="stat-hint">{hint}</div> : null}
    </div>
  );
}
