import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BookOpen, Check, CircleMinus, FileText, Flame, GraduationCap, Search } from "lucide-react";
import "./ProblemsPage.css";
import Loading from "../components/Loading";
import { getProblemPage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Problem } from "../lib/types";

const pageSize = 25;
const points = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function ProblemsPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const tagKey = `pandacode:problems:tag:${user?.id}`;
  const [problems, setProblems] = useState<Problem[]>([]);
  const [filterProblems, setFilterProblems] = useState<Problem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState(() => {
    try { return localStorage.getItem(tagKey) || "Tất cả"; }
    catch { return "Tất cả"; }
  });
  const [difficulty, setDifficulty] = useState("Tất cả");
  const [hideSolved, setHideSolved] = useState(false);
  const [page, setPage] = useState(0);
  const [sort, setSort] = useState("id");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [hasSolution, setHasSolution] = useState(false);
  const [showType, setShowType] = useState(false);
  const [range, setRange] = useState<[number, number] | null>(null);
  const [appliedRange, setAppliedRange] = useState<[number, number] | null>(null);
  useEffect(() => {
    let active = true;
    async function loadFilterOptions() {
      const items: Problem[] = [];
      for (let page = 1; active; page++) {
        const result = await getProblemPage({ q: "", page, limit: 100, sort: "solvers", order: "desc", tag: "", difficulty: "", hideSolved: false });
        items.push(...result.items);
        if (!result.items.length || items.length >= result.total) break;
      }
      if (active) setFilterProblems(items);
    }
    void loadFilterOptions().catch(e => active && setError(e instanceof Error ? e.message : "Không tải được danh sách bài"));
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    const params = new URLSearchParams({ q: query, limit: String(pageSize), page: String(page + 1), sort, order,
      tag: tag === "Tất cả" ? "" : tag,
      difficulty: difficulty === "Tất cả" ? "" : difficulty === "Chưa phân loại" ? "__none__" : difficulty,
      hide_solved: String(hideSolved), has_solution: String(hasSolution) });
    if (appliedRange) {
      params.set("min_points", String(appliedRange[0]));
      params.set("max_points", String(appliedRange[1]));
    }
    async function load() {
      const response = await fetch(`${import.meta.env.VITE_API_BASE ?? ""}/api/problems?${params}`, { credentials: "include" });
      if (!response.ok) throw new Error("Không tải được danh sách bài");
      const result: { items: Problem[]; total: number } = await response.json();
      if (active) { setProblems(result.items); setTotalCount(result.total); }
    }
    void load().catch(e => { if (active) setError(e instanceof Error ? e.message : "Không tải được danh sách bài"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [query, page, sort, order, tag, difficulty, hideSolved, hasSolution, appliedRange]);

  const tags = useMemo(() => [...new Set(["Tất cả", ...filterProblems.flatMap(p => p.tags), tag])], [filterProblems, tag]);

  function changeTag(value: string) {
    setTag(value);
    setPage(0);
    try {
      if (value === "Tất cả") localStorage.removeItem(tagKey);
      else localStorage.setItem(tagKey, value);
    } catch {
      // Filtering still works when browser storage is disabled.
    }
  }
  const bounds = useMemo(() => {
    const values = filterProblems.map(p => p.total_points);
    return { min: Math.min(1, ...values), max: Math.max(5, ...values) };
  }, [filterProblems]);
  const [low, high] = range ?? [bounds.min, bounds.max];
  const percent = (n: number) => 100 * (n - bounds.min) / (bounds.max - bounds.min);
  const featured = useMemo(() => filterProblems.filter(p => p.solvers_count).slice(0, 7), [filterProblems]);
  const rows = problems;
  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
  const pageStart = Math.max(0, Math.min(page - 2, totalPages - 6));

  function changeSort(field: string) {
    if (sort === field) setOrder(current => current === "asc" ? "desc" : "asc");
    else { setSort(field); setOrder("asc"); }
    setPage(0);
  }
  function sortHeader(field: string, title: string) {
    return <button type="button" className="sort-header" onClick={() => changeSort(field)}>{title} {sort === field && <span>{order === "asc" ? "▲" : "▼"}</span>}</button>;
  }

  function searchProblems() {
    setPage(0); setQuery(search.trim());
    setAppliedRange(low === bounds.min && high === bounds.max ? null : [low, high]);
  }

  return <div className="problem-catalog">
    <div className="catalog-heading">
      <h1>Danh sách bài</h1>
      <Link to="/learn"><span><GraduationCap size={18} /> Lộ trình học</span></Link>
    </div>
    <div className="page-grid problems-grid">
      <section>
        <div className="pagination-row">
          <div className="pagination">
            <button aria-label="Trang trước" disabled={page === 0} onClick={() => setPage(page - 1)}>«</button>
            {pageStart > 0 && <span>…</span>}
            {Array.from({ length: Math.min(totalPages, 6) }, (_, i) => pageStart + i).map(i => <button className={page === i ? "current" : ""} key={i} onClick={() => setPage(i)}>{i + 1}</button>)}
            {pageStart + 6 < totalPages && <span>…</span>}
            <button aria-label="Trang sau" disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>»</button>
          </div>
        </div>
        {loading ? <Loading /> : error ? <div className="error-card">{error}</div> : <div className="table-scroll">
          <table className="problem-table">
            <colgroup>{["4%", "11%", "43%", "20%", "6%", "6%", "6%", "4%"].map((width, i) => <col key={i} style={{ width }} />)}</colgroup>
            <thead><tr><th aria-label="Đã giải"><Check size={17} strokeWidth={4} /></th>
              <th>{sortHeader("slug", "ID")}</th><th>{sortHeader("title", "Bài")}</th>
              <th>{sortHeader("group", "Nhóm")}</th><th>Điểm</th><th>{sortHeader("ac_rate", "% AC")}</th>
              <th title="Số bài nộp được chấp nhận"># AC</th><th aria-label="Lời giải"><FileText size={16} /></th></tr></thead>
            <tbody>{rows.map(p => {
              const rate = p.submission_count ? `${(p.ac_rate ?? 0).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%` : "—";
              return <tr key={p.id}>
                <td className="check-column">{p.solved_by_user && <span className="solved-mark"><Check size={13} /></span>}</td>
                <td><Link to={`/problem/${p.slug}`} className="problem-id">{p.slug}</Link></td>
                <td className="problem-title-cell"><Link to={`/problem/${p.slug}`}>{p.title}</Link>
                  {showType && <small>{[p.difficulty, ...p.tags.slice(1)].filter(Boolean).join(" · ") || "Chưa phân loại"}</small>}
                  <div className="mobile-meta">{p.tags[0] ?? "Bài tập"} · {points.format(p.total_points)} điểm</div>
                </td>
                <td>{p.tags[0] ?? "Chưa phân loại"}</td>
                <td>{points.format(p.total_points)}</td>
                <td>{rate}</td>
                <td><Link title={`${p.solvers_count ?? 0} người giải`} to={`/submissions?problem=${encodeURIComponent(p.slug)}&verdict=AC`}>{p.accepted_submissions ?? 0}</Link></td>
                <td>{p.accepted_submissions ? <Link to={`/problem/${p.slug}`} title="Có bài nộp AC"><BookOpen size={15} /></Link> :
                  <CircleMinus aria-label="Chưa có lời giải AC" size={16} fill="#e51b24" stroke="white" />}</td>
              </tr>;
            })}</tbody>
          </table>
          {rows.length === 0 && <div className="empty-state">Không tìm thấy bài tập phù hợp.</div>}
        </div>}
      </section>
      <aside className="catalog-side">
        <section className="filter-card">
        <div className="card-title">Tìm kiếm bài tập <Search size={20} strokeWidth={3} /></div>
        <div className="filter-content">
          <div className="search-line"><input aria-label="Tìm bài" value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => e.key === "Enter" && searchProblems()} placeholder="Tìm bài..." /></div>
          <label className="check-label"><input type="checkbox" checked={hideSolved} onChange={e => { setHideSolved(e.target.checked); setPage(0); }} /> Ẩn các bài đã AC</label>
          <label className="check-label"><input type="checkbox" checked={hasSolution} onChange={e => { setHasSolution(e.target.checked); setPage(0); }} /> Có bài nộp AC</label>
          <label className="check-label"><input type="checkbox" checked={showType} onChange={e => setShowType(e.target.checked)} /> Hiện dạng bài</label>
          <label className="field-label">Nhóm<select value={tag} onChange={e => changeTag(e.target.value)}>{tags.map(t => <option key={t}>{t}</option>)}</select></label>
          <label className="field-label">Dạng bài<select value={difficulty} onChange={e => { setDifficulty(e.target.value); setPage(0); }}><option value="Tất cả">Lọc theo dạng...</option>{[...new Set(filterProblems.map(p => p.difficulty).filter(Boolean) as string[])].map(d => <option key={d}>{d}</option>)}<option>Chưa phân loại</option></select></label>
          <div className="field-label">Khoảng điểm</div>
          <div className="range-labels"><span>{low}</span><span>{high}</span></div>
          <div className="catalog-range" style={{ background: `linear-gradient(to right, #ddd ${percent(low)}%, #40b8af ${percent(low)}% ${percent(high)}%, #ddd ${percent(high)}%)` }}>
            <input aria-label="Điểm thấp nhất" type="range" min={bounds.min} max={bounds.max} step="any" value={low}
              onChange={e => setRange([Math.min(high, Math.round(+e.target.value * 100) / 100), high])} />
            <input aria-label="Điểm cao nhất" type="range" min={bounds.min} max={bounds.max} step="any" value={high}
              onChange={e => setRange([low, Math.max(low, Math.round(+e.target.value * 100) / 100)])} />
          </div>
          <div className="filter-buttons"><button className="primary-button" onClick={searchProblems}>Tìm</button>
            <button className="primary-button" disabled={!problems.length} onClick={() => navigate(`/problem/${problems[Math.floor(Math.random() * problems.length)].slug}`)}>Ngẫu nhiên</button></div>
        </div>
        </section>
        <section className="filter-card featured-problems">
          <div className="card-title">Những bài tập nổi bật <Flame size={19} fill="currentColor" /></div>
          <ul>{featured.map(item => <li key={item.id}><Link to={`/problem/${item.slug}`}>{item.title}</Link></li>)}</ul>
          {!featured.length && <p className="muted">Chưa có bài nổi bật.</p>}
        </section>
      </aside>
    </div>
  </div>;
}
