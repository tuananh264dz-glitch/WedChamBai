import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, ChevronLeft, ChevronRight, CircleMinus, FileText, Info, Landmark, List, Puzzle, Search, Trophy } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { getProblemPage, getProblems, getSubmissions } from "../lib/api";
import type { Problem, Submission } from "../lib/types";

const pageSize = 15;

export default function ProblemsPage() {
  const navigate = useNavigate();
  const [problems, setProblems] = useState<Problem[]>([]);
  const [filterProblems, setFilterProblems] = useState<Problem[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [tag, setTag] = useState("Tất cả");
  const [difficulty, setDifficulty] = useState("Tất cả");
  const [hideSolved, setHideSolved] = useState(false);
  const [page, setPage] = useState(0);
  const [sort, setSort] = useState("id");
  const [order, setOrder] = useState<"asc" | "desc">("asc");

  useEffect(() => {
    let active = true;
    Promise.all([getProblems(), getSubmissions()]).then(([p, s]) => {
      if (active) { setFilterProblems(p); setSubmissions(s); }
    }).catch(e => active && setError(e instanceof Error ? e.message : "Không tải được danh sách bài"));
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    getProblemPage({ q: query, page: page + 1, limit: pageSize, sort, order,
      tag: tag === "Tất cả" ? "" : tag,
      difficulty: difficulty === "Tất cả" ? "" : difficulty === "Chưa phân loại" ? "__none__" : difficulty,
      hideSolved })
      .then(result => { if (active) { setProblems(result.items); setTotalCount(result.total); } })
      .catch(e => active && setError(e instanceof Error ? e.message : "Không tải được danh sách bài"))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [query, page, sort, order, tag, difficulty, hideSolved]);

  const solved = useMemo(() => new Set(submissions.filter(s => s.verdict === "AC").map(s => s.problem_slug)), [submissions]);
  const tags = useMemo(() => ["Tất cả", ...new Set(filterProblems.flatMap(p => p.tags))], [filterProblems]);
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
            {pageStart > 0 && <span>…</span>}
            {Array.from({ length: Math.min(totalPages, 6) }, (_, i) => pageStart + i).map(i => <button className={page === i ? "current" : ""} key={i} onClick={() => setPage(i)}>{i + 1}</button>)}
            {pageStart + 6 < totalPages && <span>…</span>}
            <button disabled={page >= totalPages - 1} onClick={() => setPage(Math.min(totalPages - 1, page + 1))}><ChevronRight size={15} /></button>
          </div>
          <span className="results-count">{totalCount} bài</span>
        </div>
        {loading ? <Loading /> : error ? <div className="error-card">{error}</div> : <div className="table-scroll">
          <table className="problem-table">
            <thead><tr><th className="check-column"><Check size={18} /></th><th>{sortHeader("slug", "Mã bài")}</th><th>{sortHeader("title", "Tên bài")}</th><th>{sortHeader("group", "Nhóm")}</th><th>{sortHeader("difficulty", "Độ khó")}</th><th>{sortHeader("solvers", "Số người giải")}</th><th>{sortHeader("ac_rate", "Tỉ lệ AC")}</th><th aria-label="Trạng thái"><FileText size={18} /></th></tr></thead>
            <tbody>{rows.map(p => {
              const rate = p.submission_count ? `${(p.ac_rate ?? 0).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%` : "—";
              return <tr key={p.id}>
                <td className="check-column">{solved.has(p.slug) && <span className="solved-mark"><Check size={13} /></span>}</td>
                <td><Link to={`/problem/${p.slug}`} className="problem-id">{p.slug}</Link></td>
                <td className="problem-title-cell"><Link to={`/problem/${p.slug}`}>{p.title}</Link><div className="mobile-meta">{p.tags.join(" · ") || "Bài tập"}</div></td>
                <td>{p.tags[0] ?? "Chưa phân loại"}</td>
                <td>{p.difficulty ?? "Chưa phân loại"}</td>
                <td>{p.solvers_count ?? 0}</td><td>{rate}</td>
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
          <label className="check-label"><input type="checkbox" checked={hideSolved} onChange={e => { setHideSolved(e.target.checked); setPage(0); }} /> Ẩn các bài đã AC</label>
          <label className="check-label"><input type="checkbox" /> Có lời giải</label>
          <label className="check-label"><input type="checkbox" /> Hiện dạng bài</label>
          <label className="field-label">Nhóm<select value={tag} onChange={e => { setTag(e.target.value); setPage(0); }}>{tags.map(t => <option key={t}>{t}</option>)}</select></label>
          <label className="field-label">Độ khó<select value={difficulty} onChange={e => { setDifficulty(e.target.value); setPage(0); }}><option>Tất cả</option>{[...new Set(filterProblems.map(p => p.difficulty).filter(Boolean) as string[])].map(d => <option key={d}>{d}</option>)}<option>Chưa phân loại</option></select></label>
          <label className="field-label">Khoảng điểm<div className="range-labels"><span>0</span><span>5</span></div><input className="range-input" type="range" min="0" max="5" defaultValue="0" /></label>
          <div className="filter-buttons"><button className="primary-button" onClick={searchProblems}>Tìm</button><button className="primary-button" onClick={() => { if (problems.length) navigate(`/problem/${problems[Math.floor(Math.random() * problems.length)].slug}`); }}>Ngẫu nhiên</button></div>
        </div>
      </aside>
    </div>
  </>;
}
