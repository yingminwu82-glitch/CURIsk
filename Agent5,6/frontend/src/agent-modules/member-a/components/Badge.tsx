import type { ReactNode } from "react";

interface BadgeProps {
  tone?: "green" | "blue" | "amber" | "red" | "slate" | "violet";
  children: ReactNode;
}

export function Badge({ tone = "slate", children }: BadgeProps) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}
