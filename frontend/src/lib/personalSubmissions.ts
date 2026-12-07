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
