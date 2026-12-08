import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import CodeMirror from "@uiw/react-codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { java } from "@codemirror/lang-java";
import { python } from "@codemirror/lang-python";
import { Check, LoaderCircle } from "lucide-react";
import Loading from "../components/Loading";
import "./ProblemsPage.css";
import VerdictBadge from "../components/VerdictBadge";
import { getProblemMe, getSubmission, getSubmissionAttempts, type SubmissionAttempt } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { SubmissionDetail } from "../lib/types";
import { isTerminalVerdict } from "../lib/submissionStatus";
import "./SubmissionDetailPage.css";

const languageNames: Record<string, string> = { cpp17: "C++17", python3: "Python 3", java: "Java" };
const progressText: Record<string, string> = { QUEUED: "Đang chờ", COMPILING: "Đang biên dịch", TESTING: "Đang chấm test" };

const seconds = (ms: number | null) => ms == null ? "—" : (ms / 1000).toFixed(3).replace(".", ",") + "s";
const memory = (kb: number | null) => kb == null ? "—" : (kb / 1024).toFixed(2) + " MB";
const points = (value: number) => value.toFixed(3).replace(".", ",");

export default function SubmissionDetailPage() {
  const { user } = useAuth();
  const { id = "0" } = useParams();
  const [searchParams] = useSearchParams();
  const [submission, setSubmission] = useState<SubmissionDetail | null>(null);
  const [attempts, setAttempts] = useState<SubmissionAttempt[]>([]);
  const [sourceError, setSourceError] = useState("");
  const [error, setError] = useState("");
  const [solutionAccess, setSolutionAccess] = useState<{ username: string; slug: string; solved: boolean } | null>(null);
  const source = searchParams.get("code") === "true";
  const raw = searchParams.get("raw") === "true";
  const [copyError, setCopyError] = useState(false);
  const [copied, setCopied] = useState(false);
  const hasSolvedProblem = Boolean(user && submission && solutionAccess?.username === user.username &&
    solutionAccess.slug === submission.problem_slug && solutionAccess.solved);
  const canViewCode = Boolean(user && submission && (user.is_admin || user.username === submission.username ||
    (submission.verdict === "AC" && hasSolvedProblem)));

  useEffect(() => {
    let active = true;
    let timer = 0;
    setSubmission(null); setError(""); setCopied(false); setCopyError(false); setSourceError("");
    const refresh = async () => {
      try {
        const next = await getSubmission(Number(id), false);
        if (!active) return;
        setSubmission(previous => ({ ...next, code: next.code ?? previous?.code }));
        if (!isTerminalVerdict(next.verdict)) timer = window.setTimeout(refresh, 1000);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Không tải được bài nộp");
      }
    };
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [id]);

  useEffect(() => {
    let active = true;
    setAttempts([]);
    void getSubmissionAttempts(Number(id)).then(rows => { if (active) setAttempts(rows); })
      .catch(() => { if (active) setAttempts([]); });
    return () => { active = false; };
  }, [id, submission?.verdict]);
  useEffect(() => {
    let active = true;
    if (!user || !submission || user.is_admin || user.username === submission.username) {
      setSolutionAccess(null);
      return () => { active = false; };
    }
    setSolutionAccess({ username: user.username, slug: submission.problem_slug, solved: false });
    void getProblemMe(submission.problem_slug).then(me => {
      if (active) setSolutionAccess({ username: user.username, slug: submission.problem_slug, solved: me.status === "accepted" });
    }).catch(() => {
      if (active) setSolutionAccess({ username: user.username, slug: submission.problem_slug, solved: false });
    });
    return () => { active = false; };
  }, [user?.username, user?.is_admin, submission?.problem_slug, submission?.username]);
  useEffect(() => {
    if (!source || !canViewCode || submission?.id !== Number(id)) return;
    let active = true;
    setSourceError("");
    void getSubmission(Number(id), true).then(value => {
      if (active) setSubmission(previous => previous?.id === value.id ? { ...previous, code: value.code ?? "" } : previous);
    }).catch(e => {
      if (active) setSourceError(e instanceof Error ? e.message : "Không tải được mã nguồn.");
    });
    return () => { active = false; };
  }, [id, source, canViewCode, submission?.id]);

  if (error) return <div className="error-card">{error}</div>;
  if (!submission || submission.id !== Number(id)) return <Loading label="Đang tải bài nộp..." />;

  const previous = attempts[attempts.findIndex(item => item.id === submission.id) - 1];
  const pending = !isTerminalVerdict(submission.verdict);
  const resultCount = submission.results.length;
  const total = submission.total_tests || resultCount;
  const progress = total ? Math.min(100, Math.max(resultCount, submission.current_test) / total * 100) : 0;
  const hasTime = submission.results.some(r => r.time_ms != null);
  const sumTime = submission.results.reduce((sum, r) => sum + (r.time_ms ?? 0), 0);
  const slowest = submission.results.reduce((max, r) => Math.max(max, r.time_ms ?? 0), 0);
  const maxMemory = submission.results.reduce((max, r) => Math.max(max, r.memory_kb ?? 0), 0);
  const compileLog = submission.verdict === "CE" ? submission.results.find(r => r.log)?.log : "";


  async function copySource() {
    if (!submission?.code) return;
    try { setCopyError(false); await navigator.clipboard.writeText(submission.code); setCopied(true); window.setTimeout(() => setCopied(false), 1500); }
    catch { setCopyError(true); }
  }

  const showCode = source && canViewCode;
  const contest = submission.contest_slug ? "?contest=" + encodeURIComponent(submission.contest_slug) : "";
  const counts: Record<string, number> = {};
  for (const result of submission.results) counts[result.verdict] = (counts[result.verdict] ?? 0) + 1;

  return <div className="problem-catalog judge-view">
    <header className="submission-page-heading">
      <div><h1>Bài nộp <Link to={`/problem/${submission.problem_slug}${submission.contest_slug ? "?contest=" + encodeURIComponent(submission.contest_slug) : ""}`}>{submission.problem_title ?? submission.problem_slug}</Link> của <Link to={`/user/${submission.username}`}>{submission.username}</Link></h1></div>
      <div className="submission-meta"><span>{new Date(submission.created_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" })}</span><span>{languageNames[submission.language] ?? submission.language}</span></div>
    </header>
    <nav className="judge-actions" aria-label="Nội dung bài nộp">
      {showCode ? <>
        <Link to={`/submissions/${id}`}>Xem kết quả</Link>
        <Link to={raw ? "?code=true" : "?code=true&raw=true"}>{raw ? "Xem mã nguồn có định dạng" : "Xem mã nguồn thô"}</Link>
      </> : <>
        {canViewCode && <Link to="?code=true">Xem code</Link>}
        <Link to={`/problem/${submission.problem_slug}/submit${contest}`}>Nộp lại</Link>
      </>}
    </nav>
    {!showCode ? <section className="judge-results">
      <h2>Kết quả</h2>
      <div className="judge-status" role="status">
        {pending ? <div className="judge-pending">
          <LoaderCircle className="spin" size={16} />
          {submission.verdict === "QUEUED" ? "Đang chờ chấm" : progressText[submission.progress_phase] ?? "Đang chấm"}
          {submission.progress_phase === "TESTING" && total > 0 && <b>{submission.current_test}/{total}</b>}
          <progress aria-label="Tiến độ chấm bài" max={100} value={progress || undefined} />
        </div> : <>
          {submission.verdict !== "AC" && <VerdictBadge verdict={submission.verdict} detailed />}
          {Object.entries(counts).map(([verdict, count]) => <b key={verdict} className={verdict === "AC" ? "judge-ok" : "judge-fail"}>
            {verdict === "AC" ? <Check size={16} strokeWidth={4} aria-label="AC" /> : verdict} ×{count}
          </b>)}
          {!resultCount && submission.verdict === "AC" && <VerdictBadge verdict="AC" detailed />}
        </>}
      </div>
      {compileLog && <div className="compile-error-box"><b>Lỗi biên dịch</b><pre>{compileLog}</pre></div>}


      <div className="live-test-list">
        {submission.results.map(result => {
          const sample = result.sample_input != null || result.sample_expected != null || result.sample_actual != null;
          const log = result.verdict !== "CE" && result.log;
          const row = <div className="live-test-summary">
            <b>Test case #{result.test_idx}:</b>
            <VerdictBadge verdict={result.verdict} detailed />
            <span>[{seconds(result.time_ms)}, {memory(result.memory_kb)}]</span>
            <span>({result.score}/{result.max_score})</span>
          </div>;
          return <article className="live-test-row" key={result.test_idx}>
            {sample || log ? <details className="sample-diagnostic">
              <summary>{row}</summary>
              {sample && <>
            {result.sample_truncated && <p className="muted">Nội dung dài; phần xem trước được giới hạn 100 KB.</p>}
            <div><label>Input<pre>{result.sample_input}</pre></label><label>Output mong đợi<pre>{result.sample_expected}</pre></label><label>Output của bạn<pre>{result.sample_actual}</pre></label></div>
              </>}
              {log && <pre className="test-log">{log}</pre>}
            </details> : row}
          </article>;
        })}

      </div>

      {!pending && <div className="judge-totals">
        <div><b>Tài nguyên:</b> {seconds(hasTime ? sumTime : submission.time_ms)}, {memory(submission.results.some(r => r.memory_kb != null) ? maxMemory : submission.memory_kb)}</div>
        <div><b>Thời gian chạy test lâu nhất:</b> {seconds(hasTime ? slowest : null)}</div>
        <div><b>Điểm cuối cùng:</b> {submission.passed_tests}/{total} ({points(submission.score)}/{points(submission.total_points)} điểm)</div>
      </div>}
    </section> : <section className="judge-code">
      {sourceError ? <div className="error-card">{sourceError}</div> : submission.code === undefined ? <p>Đang tải mã nguồn…</p> :
        !submission.code ? <p>Không có mã nguồn.</p> : <>
          <button className="judge-copy" onClick={copySource}>{copied ? "Đã chép" : "Copy"}</button>
          {copyError && <p role="alert">Không truy cập được clipboard. Hãy chọn và sao chép mã nguồn.</p>}
          {raw ? <pre>{submission.code}</pre> : <CodeMirror value={submission.code} extensions={[submission.language === "cpp17" ? cpp() : submission.language === "java" ? java() : python()]} editable={false} readOnly
            basicSetup={{ lineNumbers: true, foldGutter: false, highlightActiveLine: false, highlightActiveLineGutter: false, autocompletion: false }} />}
        </>}
    </section>}
    <div className="judge-more">
    {previous && <Link to={`/compare?a=${previous.id}&b=${submission.id}`}>So sánh với lần trước</Link>}
    {attempts.length > 1 && <nav className="submission-attempts" aria-label="Các lần làm">{attempts.map(attempt => <Link key={attempt.id} className={attempt.id === submission.id ? "current" : ""} to={`/submissions/${attempt.id}`}>Lần {attempt.attempt_no} · {attempt.id === submission.id ? submission.verdict : attempt.verdict}</Link>)}</nav>}

      <Link to="/submissions">Danh sách bài nộp</Link>
    </div>
  </div>;
}
