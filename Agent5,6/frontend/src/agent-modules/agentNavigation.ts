export type MemberAgentNumber = 1 | 2 | 3 | 4

export function memberAgentNumber(label: string): MemberAgentNumber | null {
  const match = /^\s*Agent\s*([1-4])\b/i.exec(label)
  return match ? (Number(match[1]) as MemberAgentNumber) : null
}
