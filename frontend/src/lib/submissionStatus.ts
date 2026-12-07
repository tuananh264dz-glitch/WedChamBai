const terminalVerdicts = new Set(["AC", "WA", "TLE", "MLE", "RE", "CE", "OLE", "SE"]);

export function isTerminalVerdict(verdict: string): boolean {
  return terminalVerdicts.has(verdict);
}
