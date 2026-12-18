import { languageLabel, languageNames } from "../lib/types";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { List, UserRound, PieChart, Search } from "lucide-react";
import { useAuth } from "../lib/auth";
import "./ProblemsPage.css";
import "./SubmissionsPage.css";
import Loading from "../components/Loading";
import { getSubmissions } from "../lib/api";
import type { Submission } from "../lib/types";

const pageSize = 20;

export default function SubmissionsPage() {
  const [params] = useSearchParams();
  return <SubmissionList key={params.toString()} />;
}

function SubmissionList() {
  const navigate = useNavigate();
  const [searchParams, setParams] = useSearchParams();
  const { user } = useAuth();
  const [error, setError] = useState(false);
  const [all, setAll] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const username = searchParams.get("username") ?? "";
  const mine = username === user?.username;
  const status = searchParams.get("verdict") ?? "";
  const language = searchParams.get("language") ?? "";
  const problem = searchParams.get("problem") ?? "";
  const day = searchParams.get("date") ?? "";
  const query = searchParams.get("q") ?? "";
  const [page, setPage] = useState(0);

  const [batch, setBatch] = useState<{ cursor: number; previous: number }>();
  const [more, setMore] = useState(false);
  useEffect(() => {
    let live = true;
    setLoading(true);
    setError(false);
    const params = new URLSearchParams();
    if (day) params.set("date", day);
    if (username) params.set("username", username);
    if (status && status !== "Tất cả") params.set("verdict", status);
    if (language) params.set("language", language);
    if (problem) params.set("problem_slug", problem);
    if (batch) params.set("cursor", String(batch.cursor));
    getSubmissions("&" + params).then(data => {
      if (!live) return;
      setAll(old => batch ? [...old, ...data] : data);
      if (batch && data.some(matches)) setPage(Math.floor(batch.previous / pageSize));
      setMore(data.length === 100);
    })
      .catch(() => { if (live) setError(true); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [day, username, status, language, problem, batch, query]);

  function matches(s: Submission) { return !query || `${s.problem_title ?? ""} ${s.problem_slug}`.toLowerCase().includes(query.toLowerCase()); }
  const filtered = useMemo(() => all.filter(matches), [all, query]);
  const rows = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const counts = useMemo(() => {
    const result: Record<string, number> = {};
    filtered.forEach(s => { result[s.verdict] = (result[s.verdict] ?? 0) + 1; });
    return result;
  }, [filtered]);
  const total = Math.max(1, Math.ceil(filtered.length / pageSize));

  function switchTab(name: string) {
    const params = new URLSearchParams(searchParams);
    if (name) params.set("username", name);
    else params.delete("username");
    setParams(params);
  }
  const first = Math.max(0, Math.min(page - 1, total - 3));
  return <div className="problem-catalog submission-catalog">
    <div className="catalog-heading">
      <h1>Danh sách bài nộp{username && !mine ? " · " + username : ""}</h1>
      <nav aria-label="Phạm vi bài nộp">
        <button aria-pressed={!username} onClick={() => switchTab("")}><List size={16} /> Tất cả</button>
        {user && <button aria-pressed={mine} onClick={() => switchTab(user.username)}><UserRound size={15} /> Bài nộp của tôi</button>}
      </nav>
    </div>
    <div className="submission-columns">
      <section>
        <div className="pagination-row"><div className="pagination">
          <button aria-label="Trang trước" disabled={!page} onClick={() => setPage(page - 1)}>«</button>
          {first > 0 && <button aria-label="Trang đầu" onClick={() => setPage(0)}>…</button>}
          {Array.from({ length: Math.min(total, 3) }, (_, i) => first + i).map(i =>
            <button key={i} className={page === i ? "current" : ""} onClick={() => setPage(i)}>{i + 1}</button>)}
          {first + 3 < total && <button aria-label="Trang cuối" onClick={() => setPage(total - 1)}>…</button>}
          <button aria-label="Trang sau" disabled={page >= total - 1} onClick={() => setPage(page + 1)}>»</button>
        </div></div>
        {error && <p role="alert">Không tải được bài nộp. Vui lòng thử lại.</p>}
        {loading && !all.length ? <Loading /> : <div className="submission-list">
          {rows.map(s => <article className="submission-row" key={s.id} role="link" tabIndex={0} aria-label={`${s.problem_title ?? s.problem_slug} · ${s.passed_tests}/${s.total_tests} · ${s.verdict}`}
            onClick={() => navigate(`/submissions/${s.id}`)}
            onKeyDown={event => { if (event.key === "Enter" && event.target === event.currentTarget) navigate(`/submissions/${s.id}`); }}>
            <div className={`score-box score-${s.verdict.toLowerCase()}`}><b>{s.verdict === "CE" || !s.total_tests ? "---" : s.passed_tests + " / " + s.total_tests}</b><span>{s.verdict} | {languageLabel(s.language)}</span></div>
            <div className="submission-main"><Link to={`/submissions/${s.id}`} className="submission-title" onClick={event => event.stopPropagation()}>{s.problem_title ?? s.problem_slug}</Link><div className="submission-sub"><Link to={`/user/${s.username ?? "owner"}`} onClick={event => event.stopPropagation()}>{s.username ?? "owner"}</Link><time>{formatSubmissionTime(s.created_at)}</time></div></div>
            <div className="submission-links"><Link to={`/submissions/${s.id}`} onClick={event => event.stopPropagation()}>xem</Link>{s.can_view_code && <> · <Link to={`/submissions/${s.id}?code=true`} onClick={event => event.stopPropagation()}>mã nguồn</Link></>}</div>
            <div className="submission-metrics"><b>{s.time_ms == null ? "—" : `${(s.time_ms / 1000).toFixed(2).replace(".", ",")}s`}</b><span>{s.memory_kb == null ? "—" : `${(s.memory_kb / 1024).toFixed(1)} MB`}</span></div>
          </article>)}
          {rows.length === 0 && <div className="empty-state">Chưa có bài nộp phù hợp.</div>}
        </div>}
        {more && page === total - 1 && <button className="primary-button" disabled={loading} onClick={() => {
          setBatch({ cursor: all[all.length - 1].id, previous: filtered.length });
        }}>{loading ? "Đang tải…" : error ? "Tải lại" : "Tải thêm"}</button>}
      </section>
      <aside className="catalog-side">
        <div className="filter-card">
          <div className="card-title">Lọc các bài nộp <Search size={20} /></div>
          <form className="filter-content" key={searchParams.toString()} onSubmit={event => {
            event.preventDefault();
            const params = new URLSearchParams();
            if (username) params.set("username", username);
            new FormData(event.currentTarget).forEach((value, key) => {
              if (typeof value === "string" && value.trim()) params.set(key, value.trim());
            });
            setPage(0);
            setParams(params);
          }}>
            <label className="field-label">Trạng thái<select name="verdict" defaultValue={status}><option value="">Lọc theo trạng thái...</option>{["AC", "WA", "TLE", "MLE", "OLE", "RE", "CE", "SE", "QUEUED", "RUNNING"].map(v => <option key={v}>{v}</option>)}</select></label>
            <label className="field-label">Ngôn ngữ<select name="language" defaultValue={language}><option value="">Lọc theo ngôn ngữ...</option>{Object.entries(languageNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
            <label className="field-label">Bài tập<input name="problem" defaultValue={problem} placeholder="Lọc theo mã bài..." /></label>
            <details open={!!day || !!query}><summary>Ngày và từ khóa</summary>
              <label className="field-label">Ngày (Hồ Chí Minh)<input type="date" name="date" defaultValue={day} /></label>
              <label className="field-label">Từ khóa<input name="q" defaultValue={query} placeholder="Tìm bài nộp..." /></label>
            </details>
            <div className="filter-buttons"><button className="primary-button">Tìm</button></div>
          </form>
        </div>
        <div className="filter-card"><div className="card-title">Thống kê <PieChart size={19} /></div>
          <div className="chart-area">
            <div className="pie-chart" role="img" aria-label="Tỷ lệ kết quả chấm" title={Object.entries(counts).map(([key,n]) => key + ": " + n).join(" · ")} style={{ background: pieBackground(counts) }} />
            {loading || error ? "—" : "Tổng: " + filtered.length + (more ? " (đã tải)" : "")}
          </div>
        </div>
      </aside>
    </div>
  </div>;
}

function formatSubmissionTime(value: string) {
  const parts = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "numeric", minute: "2-digit", second: "2-digit", day: "2-digit", month: "2-digit", year: "numeric", hour12: true }).formatToParts(new Date(value));
  const part = (type: string) => parts.find(item => item.type === type)?.value ?? "";
  const period = part("dayPeriod").toLowerCase().replaceAll(".", "");
  return `${part("hour")}:${part("minute")}:${part("second")} ${period}, ${part("day")}/${part("month")}/${part("year")}`;
}

function pieBackground(counts: Record<string, number>) {
  const colors: Record<string, string> = { AC: "#00ab29", WA: "#f33200", TLE: "#475a70", MLE: "#a0b8b8", RE: "#ffa51c", CE: "#6e7d95", QUEUED: "#39a7d8", RUNNING: "#8b5cf6" };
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
