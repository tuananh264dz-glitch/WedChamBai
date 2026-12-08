import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CircleCheck, LockKeyhole, BookOpen, Check, Clock3, Download, FileText, HardDrive, Pencil, Send, Terminal, Trophy } from "lucide-react";
import Loading from "../components/Loading";
import Markdown from "../components/Markdown";
import RunPanel from "../components/RunPanel";
import CodeEditor, { starterCode } from "../components/CodeEditor";
import AcceptedSolutions from "../components/AcceptedSolutions";
import { downloadProblemZip, getProblem, getProblemMe, getSubmissions, submitCode } from "../lib/api";
import type { Language, Problem, ProblemMe, Submission } from "../lib/types";
import { useAuth } from "../lib/auth";
import { canExportProblemZip } from "../lib/submissionStatus";
import "./ProblemsPage.css";
import "./ProblemDetailPage.css";

const Comments = lazy(() => import("../components/Comments"));

const languageNames: Record<Language, string> = { cpp17: "C++17", python3: "Python 3", java: "Java" };


function SampleText({ value }: { value: string }) {
  const [label, setLabel] = useState("Copy");
  return <pre><button type="button" onClick={async () => {
    try { await navigator.clipboard.writeText(value); setLabel("Đã chép"); }
    catch { setLabel("Hãy chép thủ công"); }
  }}>{label}</button>{value}</pre>;
}

export default function ProblemDetailPage({ submit = false }: { submit?: boolean }) {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const contest = params.get("contest") || undefined;
  const { user } = useAuth();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [mySubmissions, setMySubmissions] = useState<Submission[]>([]);
  const [problemMe, setProblemMe] = useState<ProblemMe | null>(null);
  const [personalLoading, setPersonalLoading] = useState(true);
  const [personalError, setPersonalError] = useState("");
  const [discussionId, setDiscussionId] = useState<number>();
  const discussion = useRef<HTMLDivElement>(null);
  useEffect(() => { if (submit) window.scrollTo(0, 0); }, [submit, slug]);
  useEffect(() => {
    if (submit || !problem || !discussion.current || contest) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setDiscussionId(problem.id);
        observer.disconnect();
      }
    }, { rootMargin: "350px" });
    observer.observe(discussion.current);
    return () => observer.disconnect();
  }, [problem, contest, submit]);
  const [selected, setSelected] = useState<number[]>([]);
  const [language, setLanguage] = useState<Language>(() => {
    try {
      const saved = sessionStorage.getItem(`oj-language:${slug}`);
      if (saved === "python3" || saved === "java") return saved;
    } catch { /* Trình duyệt có thể chặn lưu trữ. */ }
    return "cpp17";
  });
  useEffect(() => {
    if (!submit) return;
    try { sessionStorage.setItem(`oj-language:${slug}`, language); } catch { /* Lưu tùy chọn. */ }
  }, [slug, language, submit]);
  const [code, setCode] = useState(() => starterCode("cpp17"));
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setProblem(null); setMySubmissions([]); setProblemMe(null); setCode(starterCode(language));
    setError(""); setPersonalError(""); setPersonalLoading(true);
    getProblem(slug, contest).then(p => active && setProblem(p)).catch(e => active && setError(e instanceof Error ? e.message : "Không tải được đề bài"));
    void getProblemMe(slug, contest).then(me => active && setProblemMe(me))
      .catch(e => active && setPersonalError(e instanceof Error ? e.message : "Không tải được thông tin bài nộp."))
      .finally(() => active && setPersonalLoading(false));
    return () => { active = false; };
  }, [slug, contest]);

  useEffect(() => {
    let active = true;
    setMySubmissions([]);
    setSelected([]);
    if (submit || !user || !slug) return () => { active = false; };
    void getSubmissions(`&problem_slug=${encodeURIComponent(slug)}&username=${encodeURIComponent(user.username)}${contest ? "&contest_slug=" + encodeURIComponent(contest) : ""}`).then(rows => active &&
      setMySubmissions(rows)
    ).catch(() => active && setMySubmissions([]));
    return () => { active = false; };
  }, [slug, user, contest, submit]);

  async function sendSubmission() {
    if (!problem || busy) return;
    setBusy(true); setError("");
    try {
      const queued = await submitCode(problem.slug, language, code, contest);
      try { localStorage.removeItem(`oj-draft:${problem.slug}:${language}`); } catch { /* Bộ nhớ bị chặn. */ }
      navigate(`/submissions/${queued.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không gửi được bài giải");
    } finally { setBusy(false); }
  }

  async function exportZip() {
    if (!problem || exporting) return;
    setExporting(true); setExportError("");
    try { await downloadProblemZip(problem.slug); }
    catch (reason) { setExportError(reason instanceof Error ? reason.message : typeof reason === "string" ? reason : JSON.stringify(reason)); }
    finally { setExporting(false); }
  }

  if (problem && problem.slug !== slug) return <Loading label="Đang tải đề bài..." />;
  if (!problem && !error) return <Loading label="Đang tải đề bài..." />;
  if (error && !problem) return <div className="error-card">{error}</div>;
  if (!problem) return null;

  const problemPath = "/problem/" + encodeURIComponent(problem.slug);
  const suffix = contest ? "?contest=" + encodeURIComponent(contest) : "";
  if (submit) return <div className="problem-catalog problem-view submission-form">
    <h1>Nộp bài <Link to={problemPath + suffix}>{problem.title}</Link></h1>
    <div className="submission-sheet">
      <CodeEditor key={problem.slug} slug={problem.slug} language={language} onChange={setCode} onLanguage={setLanguage} />
      <select aria-label="Ngôn ngữ lập trình" value={language} onChange={e => setLanguage(e.target.value as Language)}>{Object.entries(languageNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
      <div className="submit-row">
        <span><Check size={15} /> Tự lưu nháp trên trình duyệt</span>
        <button className="primary-button" onClick={sendSubmission} disabled={busy || !code.trim()}>{busy ? "Đang gửi…" : "Nộp bài!"}</button>
      </div>
      {error && <p role="alert" className="form-error">{error}</p>}
    </div>
          <RunPanel key={`run:${problem.slug}`} language={language} code={code} sample={problem.samples[0]?.input ?? ""} />
          {!contest && <AcceptedSolutions key={`solutions:${problem.slug}`} slug={problem.slug} canView={problemMe?.status === "accepted" || Boolean(user?.is_admin)} />}
    <details className="submit-history"><summary>Thông tin nộp bài</summary>
          <div className="problem-user-summary" aria-live="polite">
            {personalLoading ? <p className="muted">Đang tải trạng thái bài nộp...</p> : personalError ? <div className="form-error">{personalError}</div> : problemMe && <>
              <b>Xin chào, {problemMe.display_name || user?.display_name || problemMe.username}</b>
              <span>{problemMe.status === "accepted" ? "Bạn đã giải đúng bài này" : problemMe.status === "attempted" ? "Bạn đã nộp nhưng chưa đúng" : "Bạn chưa nộp bài này"}</span>
              <span>Số lần nộp: {problemMe.attempts}</span>
              <span>Điểm cao nhất: {problemMe.best_score} / {problemMe.total_points}</span>
              {problemMe.last_submission_id !== null && <Link to={`/submissions/${problemMe.last_submission_id}`}>Lần nộp gần nhất ({problemMe.last_verdict})</Link>}
            </>}
          </div>
    </details>
  </div>;

  return <div className="problem-catalog problem-view">
    {contest && <Link to={`/contests/${encodeURIComponent(contest)}`}>← Kỳ thi {contest}</Link>}
    <div className="detail-heading">
      <div><h1>{problemMe?.status === "accepted" && <CircleCheck aria-label="Đã giải" size={27} fill="#38ac42" color="white" />}{problem.title}</h1><div className="detail-tags">{problem.visibility !== "public" && <span className="locked-tag"><LockKeyhole size={13} /> {problem.visibility === "group" ? "Nhóm" : "Riêng tư"}</span>}{problem.tags.map(tag => <span className="tag-pill" key={tag}>{tag}</span>)}</div></div>
      <div className="problem-export-actions">
        {canExportProblemZip(user?.is_admin) && <button className="secondary-button" onClick={exportZip} disabled={exporting}><Download size={16} /> {exporting ? "Đang xuất..." : "Xuất bài ZIP"}</button>}
        <button className="pdf-link" onClick={() => window.print()}><FileText size={19} /> Xuất đề ra PDF</button>
      </div>
    </div>
    {exportError && <div className="form-error export-error">Xuất bài thất bại: {exportError}</div>}
    <div className="problem-detail-grid">
      <article className="problem-statement">
        <Markdown>{problem.statement_md || "Đề bài chưa có nội dung."}</Markdown>
        {problem.input_format && <section className="statement-section"><h2>Đầu vào</h2><Markdown>{problem.input_format}</Markdown></section>}
        {problem.constraints && <section className="statement-section"><h2>Giới hạn</h2><Markdown>{problem.constraints}</Markdown></section>}
        {problem.output_format && <section className="statement-section"><h2>Đầu ra</h2><Markdown>{problem.output_format}</Markdown></section>}
        {problem.samples.length > 0 && <section className="samples-section"><h2>Ví dụ</h2>{problem.samples.map((sample, i) => <div className="sample-pair" key={i}>
          <div><b>Input {String(i + 1).padStart(2, "0")}</b><SampleText value={sample.input} /></div>
          <div><b>Output {String(i + 1).padStart(2, "0")}</b><SampleText value={sample.output} /></div>
          {sample.explanation && <p><b>Giải thích:</b> {sample.explanation}</p>}
        </div>)}</section>}

        {!contest && <div ref={discussion} className="problem-discussion">
          {discussionId === problem.id && <Suspense fallback={<p>Đang tải bình luận…</p>}>
            <Comments targetType="problem" targetId={problem.id} />
          </Suspense>}
        </div>}
      </article>
      <aside className="problem-side">
        <Link className="primary-button side-submit" to={problemPath + "/submit" + suffix}><Send size={16} /> Gửi bài giải</Link>
        <div className="side-links">{user && <Link to={`/submissions?problem=${encodeURIComponent(problem.slug)}&username=${encodeURIComponent(user.username)}`}>Bài nộp của tôi</Link>}<Link to={`/submissions?problem=${problem.slug}`}>Danh sách bài nộp</Link><Link to={`/submissions?problem=${problem.slug}&verdict=AC`}>Bài nộp tốt nhất</Link>{user?.is_admin && <Link to={`/admin?problem=${encodeURIComponent(problem.slug)}`}><Pencil size={14} /> Chỉnh sửa bài</Link>}</div>
        {mySubmissions.length > 0 && <details className="my-problem-submissions">
          <summary>Các lần nộp của bạn</summary>
          {mySubmissions.map(item => <div key={item.id} className="compare-choice">
            <input type="checkbox" aria-label={`Chọn bài nộp #${item.id}`} checked={selected.includes(item.id)}
              disabled={selected.length === 2 && !selected.includes(item.id)}
              onChange={() => setSelected(ids => ids.includes(item.id) ? ids.filter(id => id !== item.id) : [...ids, item.id].sort((a, b) => a - b))} />
            <Link to={`/submissions/${item.id}`}><span>Lần {item.attempt_no ?? mySubmissions.length}</span><b>{item.verdict}</b><span>{item.score}/{item.total_points}</span></Link>
          </div>)}
          <button type="button" className="secondary-button" disabled={selected.length !== 2}
            onClick={() => navigate(`/compare?a=${selected[0]}&b=${selected[1]}`)}>So sánh ({selected.length}/2)</button>
        </details>}
        <div className="problem-facts">
          <b><Trophy size={15} /> Điểm:</b><span>{problem.total_points.toLocaleString("vi-VN", { minimumFractionDigits: 2 })}</span>
          <b><Clock3 size={15} /> Giới hạn thời gian:</b><span>{problem.time_limit_ms / 1000}s</span>
          <b><HardDrive size={15} /> Giới hạn bộ nhớ:</b><span>{problem.memory_limit_mb}M</span>
          <b><Terminal size={15} /> Input:</b><span>stdin</span><b><FileText size={15} /> Output:</b><span>stdout</span>
        </div>
        <div className="source-fact"><b><BookOpen size={15} /> Nguồn bài:</b><div>PandaCode</div>
          <details><summary>Dạng bài</summary>{[...problem.tags, problem.difficulty].filter(Boolean).join(", ") || "Chưa phân loại"}</details>
          <details open><summary>Ngôn ngữ cho phép</summary>{Object.values(languageNames).join(", ")}</details>
        </div>
      </aside>
    </div>
  </div>;
}
