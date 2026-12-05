import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, ChevronLeft, ChevronRight, CircleMinus, FileText, Info, Landmark, List, Puzzle, Search, Trophy } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { getProblems, getSubmissions } from "../lib/api";
import type { Problem, Submission } from "../lib/types";

const pageSize = 15;

export default function ProblemsPage() {
  const navigate = useNavigate();
  const [problems, setProblems] = useState<Problem[]>([]);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState("Tất cả");
  const [difficulty, setDifficulty] = useState("Tất cả");
  const [hideSolved, setHideSolved] = useState(false);
  const [page, setPage] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    Promise.all([getProblems(query), getSubmissions()]).then(([p, s]) => {
      if (active) { setProblems(p); setSubmissions(s); }
    }).catch(e => active && setError(e instanceof Error ? e.message : "Không tải được danh sách bài"))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [query]);

  const solved = useMemo(() => new Set(submissions.filter(s => s.verdict === "AC").map(s => s.problem_slug)), [submissions]);
  const tags = useMemo(() => ["Tất cả", ...new Set(problems.flatMap(p => p.tags))], [problems]);
  const filtered = problems.filter(p => {
    if (hideSolved && solved.has(p.slug)) return false;
    if (tag !== "Tất cả" && !p.tags.includes(tag)) return false;
    if (difficulty !== "Tất cả" && (p.difficulty ?? "Chưa phân loại") !== difficulty) return false;
    return true;
  });
  const rows = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));

  function searchProblems() { setPage(0); setQuery(search.trim()); }

  return <>
    <PageHeading title="Danh sách bài" />
    <div className="section-tabs">
      <span className="section-tab"><Info size={17} /> Trang chủ</span>
      <span className="section-tab"><Landmark size={17} /> Thành viên</span>
      <span className="section-tab selected"><Puzzle size={17} fill="currentColor" /> Danh sách bài</span>
      <span className="section-tab"><Trophy size={17} /> Danh sách kỳ thi</span>
      <Link className="section-tab" to="/submissions"><List size={17} /> Các bài nộp</Link>
    </div>
    <div className="page-grid problems-grid">
      <section>
        <div className="pagination-row">
          <div className="pagination">
            <button disabled={page === 0} onClick={() => setPage(Math.max(0, page - 1))}><ChevronLeft size={15} /></button>
            {Array.from({ length: Math.min(totalPages, 6) }, (_, i) => <button className={page === i ? "current" : ""} key={i} onClick={() => setPage(i)}>{i + 1}</button>)}
            {totalPages > 6 && <span>…</span>}
            <button disabled={page >= totalPages - 1} onClick={() => setPage(Math.min(totalPages - 1, page + 1))}><ChevronRight size={15} /></button>
          </div>
          <span className="results-count">{filtered.length} bài</span>
        </div>
        {loading ? <Loading /> : error ? <div className="error-card">{error}</div> : <div className="table-scroll">
          <table className="problem-table">
            <thead><tr><th className="check-column"><Check size={18} /></th><th>ID</th><th>Bài</th><th>Nhóm</th><th>Điểm</th><th>% AC</th><th># AC</th><th aria-label="Trạng thái"><FileText size={18} /></th></tr></thead>
            <tbody>{rows.map((p, index) => {
              const attempts = submissions.filter(s => s.problem_slug === p.slug);
              const ac = attempts.filter(s => s.verdict === "AC").length;
              const rate = attempts.length ? `${Math.round(ac * 100 / attempts.length)},0%` : "—";
              return <tr key={p.id}>
                <td className="check-column">{solved.has(p.slug) && <span className="solved-mark"><Check size={13} /></span>}</td>
                <td><Link to={`/problem/${p.slug}`} className="problem-id">{p.slug}</Link></td>
                <td className="problem-title-cell"><Link to={`/problem/${p.slug}`}>{p.title}</Link><div className="mobile-meta">{p.tags.join(" · ") || "Bài tập"}</div></td>
                <td>{p.tags[0] ?? "Chưa phân loại"}</td>
                <td>{(index % 4 === 0 ? 2 : 1).toFixed(2).replace(".", ",")}</td>
                <td>{rate}</td><td><Link to={`/submissions?problem=${p.slug}`}>{ac}</Link></td>
                <td><CircleMinus className="deactivated" size={17} fill="currentColor" /></td>
              </tr>;
            })}</tbody>
          </table>
          {rows.length === 0 && <div className="empty-state">Không tìm thấy bài tập phù hợp.</div>}
        </div>}
      </section>
      <aside className="filter-card">
        <div className="card-title">Tìm kiếm bài tập <Search size={20} /></div>
        <div className="filter-content">
          <div className="search-line"><input value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => e.key === "Enter" && searchProblems()} placeholder="Tìm bài..." /><button aria-label="Tìm kiếm" onClick={searchProblems}><Search size={18} /></button></div>
          <label className="check-label"><input type="checkbox" checked={hideSolved} onChange={e => setHideSolved(e.target.checked)} /> Ẩn các bài đã AC</label>
          <label className="check-label"><input type="checkbox" /> Có lời giải</label>
          <label className="check-label"><input type="checkbox" /> Hiện dạng bài</label>
          <label className="field-label">Nhóm<select value={tag} onChange={e => { setTag(e.target.value); setPage(0); }}>{tags.map(t => <option key={t}>{t}</option>)}</select></label>
          <label className="field-label">Độ khó<select value={difficulty} onChange={e => { setDifficulty(e.target.value); setPage(0); }}><option>Tất cả</option>{[...new Set(problems.map(p => p.difficulty).filter(Boolean) as string[])].map(d => <option key={d}>{d}</option>)}<option>Chưa phân loại</option></select></label>
          <label className="field-label">Khoảng điểm<div className="range-labels"><span>0</span><span>5</span></div><input className="range-input" type="range" min="0" max="5" defaultValue="0" /></label>
          <div className="filter-buttons"><button className="primary-button" onClick={searchProblems}>Tìm</button><button className="primary-button" onClick={() => { if (filtered.length) navigate(`/problem/${filtered[Math.floor(Math.random() * filtered.length)].slug}`); }}>Ngẫu nhiên</button></div>
        </div>
      </aside>
    </div>
  </>;
}
