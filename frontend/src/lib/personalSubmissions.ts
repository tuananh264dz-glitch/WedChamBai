export async function loadOwnSubmissions<T extends { id: number }>(
  username: string,
  loadPage: (params: string) => Promise<T[]>,
): Promise<T[]> {
  const rows: T[] = [];
  let cursor: number | undefined;
  while (true) {
    const params = `&username=${encodeURIComponent(username)}&limit=100${cursor ? `&cursor=${cursor}` : ""}`;
    const page = await loadPage(params);
    rows.push(...page);
    if (page.length < 100) return rows;
    cursor = page[page.length - 1].id;
  }
}

export function sumBestAcceptedPoints<T extends { problem_slug: string; verdict: string; score: number }>(
  submissions: T[],
): number {
  const bestByProblem = new Map<string, number>();
  for (const submission of submissions) {
    if (submission.verdict === "AC") {
      bestByProblem.set(submission.problem_slug,
        Math.max(bestByProblem.get(submission.problem_slug) ?? 0, submission.score));
    }
  }
  return [...bestByProblem.values()].reduce((total, score) => total + score, 0);
}
