import "../pages/ProblemsPage.css";
import "./Directory.css";

export default function DirectoryPager({ page, total, change }: { page: number; total: number; change: (n: number) => void }) {
  const last = Math.max(1, Math.ceil(total / 20));
  const start = Math.max(1, Math.min(page - 2, last - 4));
  const pages = Array.from(new Set([1, ...Array.from({ length: Math.min(5, last) }, (_, i) => start + i), last]));
  return <div className="pagination">
    <button aria-label="Trang trước" disabled={page <= 1} onClick={() => change(page - 1)}>«</button>
    {pages.map((n, i) => <span key={n}>
      {n > pages[i - 1] + 1 && <button disabled>…</button>}
      <button className={n === page ? "current" : ""} onClick={() => change(n)}>{n}</button>
    </span>)}
    <button aria-label="Trang sau" disabled={page >= last} onClick={() => change(page + 1)}>»</button>
  </div>;
}
