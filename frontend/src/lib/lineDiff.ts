export type DiffRow = { left?: number; right?: number; changed: boolean };

export function lineDiff(before: string, after: string) {
  const left = before.split(/\r?\n/), right = after.split(/\r?\n/);
  const n = left.length, m = right.length;
  if (Math.max(n, m) > 3000) throw new Error("Code quá dài để so sánh");
  const lcs = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; --i) {
    for (let j = m - 1; j >= 0; --j) {
      lcs[i][j] = left[i] === right[j] ? 1 + lcs[i + 1][j + 1] : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const rows: DiffRow[] = [];
  let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && left[i] === right[j]) {
      rows.push({ left: i++, right: j++, changed: false });
      continue;
    }
    // Ghép các dòng xóa và thêm giữa hai mốc chung để hai cột luôn thẳng hàng.
    let a = i, b = j;
    while ((i < n || j < m) && left[i] !== right[j]) {
      if (j === m || (i < n && lcs[i + 1][j] >= lcs[i][j + 1])) i++;
      else j++;
    }
    while (a < i || b < j) rows.push({ left: a < i ? a++ : undefined, right: b < j ? b++ : undefined, changed: true });
  }
  return { left, right, rows };
}
