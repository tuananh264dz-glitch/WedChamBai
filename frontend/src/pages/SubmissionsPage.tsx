import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, CircleUserRound, Code2, PieChart, Search } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { getSubmissions } from "../lib/api";
import type { Submission } from "../lib/types";

const pageSize = 12;

export default function SubmissionsPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [all, setAll] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState(searchParams.get("verdict") ?? "Tất cả");
  const [language, setLanguage] = useState("Tất cả");
  const [problem, setProblem] = useState(searchParams.get("problem") ?? "");
  const [day, setDay] = useState(searchParams.get("date") ?? "");
  const [username] = useState(searchParams.get("username") ?? "");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);

  useEffect(() => {
    const params = new URLSearchParams();
    if (day) params.set("date", day);
    if (username) params.set("username", username);
    getSubmissions(params.size ? `&${params}` : "").then(setAll).finally(() => setLoading(false));
  }, [day, username]);

  const filtered = all.filter(s => (status === "Tất cả" || s.verdict === status) &&
    (language === "Tất cả" || s.language === language) &&
    (!day || new Date(s.created_at).toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }) === day) &&
    (!problem || s.problem_slug.includes(problem)) &&
    (!query || `${s.problem_title ?? ""} ${s.problem_slug}`.toLowerCase().includes(query.toLowerCase())));
  const rows = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const counts = useMemo(() => {
    const result: Record<string, number> = {};
    all.forEach(s => { result[s.verdict] = (result[s.verdict] ?? 0) + 1; });
    return result;
  }, [all]);
  const total = Math.max(1, Math.ceil(filtered.length / pageSize));

  return <>
    <PageHeading title="Danh sách bài nộp" subtitle="Lịch sử các lần gửi lời giải và kết quả chấm." />
    <div className="tab-row right-tabs"><button className="selected"><Code2 size={17} /> Tất cả</button><button><CircleUserRound size={17} /> Bài nộp của tôi</button></div>
    <div className="page-grid submissions-grid">
      <section>
        <div className="pagination-row"><div className="pagination"><button disabled={page === 0} onClick={() => setPage(Math.max(0, page - 1))}><ChevronLeft size={15} /></button>{Array.from({ length: Math.min(total, 5) }, (_, i) => <button key={i} className={page === i ? "current" : ""} onClick={() => setPage(i)}>{i + 1}</button>)}{total > 5 && <span>…</span>}<button disabled={page >= total - 1} onClick={() => setPage(Math.min(total - 1, page + 1))}><ChevronRight size={15} /></button></div><span className="results-count">{filtered.length} bài nộp</span></div>
        {loading ? <Loading /> : <div className="submission-list">
          {rows.map(s => <article className="submission-row" key={s.id} role="link" tabIndex={0} aria-label={`${s.problem_title ?? s.problem_slug} · ${s.passed_tests}/${s.total_tests} · ${s.verdict}`}
            onClick={() => navigate(`/submissions/${s.id}`)}
            onKeyDown={event => { if (event.key === "Enter") navigate(`/submissions/${s.id}`); }}>
            <div className={`score-box score-${s.verdict.toLowerCase()}`}><b>{s.passed_tests} / {s.total_tests}</b><span>{s.verdict} | {s.language === "cpp17" ? "C++17" : s.language === "python3" ? "Python 3" : "Java"}</span></div>
            <div className="submission-main"><Link to={`/submissions/${s.id}`} className="submission-title" onClick={event => event.stopPropagation()}>{s.problem_title ?? s.problem_slug}</Link><div className="submission-sub"><Link to={`/user/${s.username ?? "owner"}`} onClick={event => event.stopPropagation()}>{s.username ?? "owner"}</Link><time>{formatSubmissionTime(s.created_at)}</time></div></div>
            <div className="submission-links"><Link to={`/submissions/${s.id}`} onClick={event => event.stopPropagation()}>xem</Link><Link to={`/submissions/${s.id}?code=true`} onClick={event => event.stopPropagation()}>mã nguồn</Link></div>
            <div className="submission-metrics"><b>{s.time_ms == null ? "—" : `${(s.time_ms / 1000).toFixed(2)}s`}</b><span>{s.memory_kb == null ? "—" : `${(s.memory_kb / 1024).toFixed(1)} MB`}</span></div>
          </article>)}
          {rows.length === 0 && <div className="empty-state">Chưa có bài nộp phù hợp.</div>}
        </div>}
      </section>
      <aside className="sidebar-stack">
        <div className="filter-card compact-filter">
          <div className="card-title">Lọc các bài nộp <Search size={20} /></div>
          <div className="filter-content">
            <label className="field-label">Trạng thái<select value={status} onChange={e => { setStatus(e.target.value); setPage(0); }}><option>Tất cả</option>{["AC", "WA", "TLE", "MLE", "OLE", "RE", "CE", "SE", "QUEUED", "RUNNING"].map(v => <option key={v}>{v}</option>)}</select></label>
            <label className="field-label">Ngôn ngữ<select value={language} onChange={e => setLanguage(e.target.value)}><option>Tất cả</option><option value="cpp17">C++17</option><option value="python3">Python 3</option><option value="java">Java</option></select></label>
            <label className="field-label">Bài tập<input value={problem} onChange={e => setProblem(e.target.value)} placeholder="Lọc theo bài..." /></label>
            <label className="field-label">Ngày (Hồ Chí Minh)<input type="date" value={day} onChange={e => { setDay(e.target.value); setPage(0); }} /></label>
            <label className="field-label">Từ khóa<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Tìm bài nộp..." /></label>
            <div className="filter-buttons"><button className="primary-button" onClick={() => setPage(0)}>Tìm</button></div>
          </div>
        </div>
        <div className="filter-card stats-card"><div className="card-title">Thống kê <PieChart size={19} /></div><div className="chart-area"><div className="pie-chart" style={{ background: pieBackground(counts) }} /><div className="legend-list">{Object.entries(counts).map(([key, value]) => <span key={key}><i className={`legend-dot dot-${key.toLowerCase()}`} />{key} <b>{value}</b></span>)}</div><small>Tổng: {all.length} bài nộp</small></div></div>
      </aside>
    </div>
  </>;
}

function formatSubmissionTime(value: string) {
  const parts = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "numeric", minute: "2-digit", second: "2-digit", day: "2-digit", month: "2-digit", year: "numeric", hour12: true }).formatToParts(new Date(value));
  const part = (type: string) => parts.find(item => item.type === type)?.value ?? "";
  const period = part("dayPeriod").toLowerCase().replaceAll(".", "");
  return `${part("hour")}:${part("minute")}:${part("second")} ${period}, ${part("day")}/${part("month")}/${part("year")}`;
}

function pieBackground(counts: Record<string, number>) {
  const colors: Record<string, string> = { AC: "#00ad45", WA: "#f04425", TLE: "#475a70", MLE: "#a0b8b8", RE: "#ffa51c", CE: "#6e7d95", QUEUED: "#39a7d8", RUNNING: "#8b5cf6" };
  const entries = Object.entries(counts);
  const total = entries.reduce((sum, [, count]) => sum + count, 0) || 1;
  let start = 0;
  const segments = entries.map(([key, count]) => {
    const end = start + count / total * 100;
    const segment = `${colors[key] ?? "#8794a4"} ${start}% ${end}%`;
    start = end;
    return segment;
  });
  return `conic-gradient(${segments.join(",") || "#e5e7eb 0 100%"})`;
}
