import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import CodeMirror from "@uiw/react-codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { java } from "@codemirror/lang-java";
import { python } from "@codemirror/lang-python";
import { ArrowLeft, Check, Copy, FileCode2 } from "lucide-react";
import Loading from "../components/Loading";
import PandaMood from "../components/PandaMood";
import VerdictBadge from "../components/VerdictBadge";
import { getSubmission, getSubmissionAttempts, type SubmissionAttempt } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { SubmissionDetail } from "../lib/types";
import "./SubmissionDetailPage.css";

const languageNames: Record<string, string> = { cpp17: "C++17", python3: "Python 3", java: "Java" };
const terminal = new Set(["AC", "WA", "TLE", "MLE", "RE", "CE", "SE"]);
const progressText: Record<string, string> = { QUEUED: "Đang chờ", COMPILING: "Đang biên dịch", TESTING: "Đang chạy test" };

export default function SubmissionDetailPage() {
  const { user } = useAuth();
  const { id = "0" } = useParams();
  const [searchParams] = useSearchParams();
  const [submission, setSubmission] = useState<SubmissionDetail | null>(null);
  const [attempts, setAttempts] = useState<SubmissionAttempt[]>([]);
  const [sourceError, setSourceError] = useState("");
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"result" | "source">(() => new URLSearchParams(window.location.search).get("code") === "true" ? "source" : "result");
  const [copied, setCopied] = useState(false);
  const canViewCode = Boolean(user && submission && (user.is_admin || user.username === submission.username));

  useEffect(() => {
    let active = true;
    let timer = 0;
    setSubmission(null); setError("");
    const refresh = async () => {
      try {
        const next = await getSubmission(Number(id), false);
        if (!active) return;
        setSubmission(previous => ({ ...next, code: next.code ?? previous?.code }));
        if (!terminal.has(next.verdict)) timer = window.setTimeout(refresh, 1000);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Không tải được bài nộp");
      }
    };
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [id]);

  useEffect(() => { void getSubmissionAttempts(Number(id)).then(setAttempts).catch(() => setAttempts([])); }, [id, submission?.verdict]);
  useEffect(() => {
    if (searchParams.get("code") === "true") setTab("source");
  }, [searchParams]);
  useEffect(() => {
    if (tab === "source" && submission && !canViewCode) setTab("result");
  }, [tab, submission, canViewCode]);
  useEffect(() => {
    if (tab !== "source" || !canViewCode) return;
    setSourceError("");
    void getSubmission(Number(id), true).then(value => setSubmission(previous => previous ? { ...previous, code: value.code } : value))
      .catch(e => setSourceError(e instanceof Error ? e.message : "Không tải được mã nguồn."));
  }, [id, tab, canViewCode]);

  if (error) return <div className="error-card">{error}</div>;
  if (!submission) return <Loading label="Đang tải bài nộp..." />;

  const pending = !terminal.has(submission.verdict);
  const resultCount = submission.results.length;
  const total = submission.total_tests || resultCount;
  const progress = pending ? (total ? Math.min(100, resultCount / total * 100) : 4) : 100;
  const sumTime = submission.results.reduce((sum, r) => sum + (r.time_ms ?? 0), 0);
  const slowest = Math.max(0, ...submission.results.map(r => r.time_ms ?? 0));
  const maxMemory = Math.max(0, ...submission.results.map(r => r.memory_kb ?? 0));
  const compileLog = submission.verdict === "CE" ? submission.results.find(r => r.log)?.log : "";
  const languageExtension = submission.language === "cpp17" ? cpp() : submission.language === "java" ? java() : python();

  async function copySource() {
    if (!submission?.code) return;
    try { await navigator.clipboard.writeText(submission.code); setCopied(true); window.setTimeout(() => setCopied(false), 1500); }
    catch { setError("Không truy cập được clipboard; hãy chọn và sao chép mã nguồn."); }
  }

  async function openSource() {
    setTab("source"); setSourceError("");
  }

  return <>
    <header className="submission-page-heading">
      <div><h1>Bài nộp <Link to={`/problem/${submission.problem_slug}`}>{submission.problem_title ?? submission.problem_slug}</Link> của <Link to={`/user/${submission.username}`}>{submission.username}</Link></h1></div>
      <div className="submission-meta"><span>{new Date(submission.created_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}</span><span>{languageNames[submission.language] ?? submission.language}</span></div>
    </header>
    {attempts.length > 1 && <nav className="submission-attempts" aria-label="Các lần làm">{attempts.map(attempt => <Link key={attempt.id} className={attempt.id === submission.id ? "current" : ""} to={`/submissions/${attempt.id}`}>Lần {attempt.attempt_no} · {attempt.id === submission.id ? submission.verdict : attempt.verdict}</Link>)}</nav>}

    <nav className="submission-tabs" aria-label="Nội dung bài nộp">
      <button className={tab === "result" ? "selected" : ""} onClick={() => setTab("result")}><Check size={15} /> Xem kết quả</button>
      {canViewCode && <button className={tab === "source" ? "selected" : ""} onClick={() => void openSource()}><FileCode2 size={15} /> Xem mã nguồn thô</button>}
      <Link className="secondary-button" to="/submissions"><ArrowLeft size={15} /> Danh sách bài nộp</Link>
    </nav>

    {tab === "result" ? <section className="submission-detail-card">
      <div className="submission-live-status">
        {pending ? <div><span>{submission.verdict === "QUEUED" ? "Đang chờ" : progressText[submission.progress_phase] ?? "Đang chấm"}{submission.progress_phase === "TESTING" ? ` · ${submission.current_test}/${total}` : ""}</span><div className="submission-progress"><i style={{ width: `${progress}%` }} /></div></div> : <div className="submission-final-status">
          <PandaMood mood={submission.verdict === "AC" ? "happy" : "sad"} />
          <div><VerdictBadge verdict={submission.verdict} detailed /><b>{submission.passed_tests} / {total} test đạt · Điểm cuối cùng: {submission.score.toFixed(2)} / {submission.total_points.toFixed(2)} điểm</b></div>
          {submission.verdict === "AC" && <div className="submission-confetti" aria-hidden="true">{Array.from({ length: 14 }, (_, i) => <i key={i} style={{ left: `${((i * 41) % 190) - 95}px`, animationDelay: `${(i % 7) * 0.08}s` }} />)}</div>}
        </div>}
      </div>

      {compileLog && <div className="compile-error-box"><b>Lỗi biên dịch</b><pre>{compileLog}</pre></div>}

      <h2>Kết quả từng test</h2>
      <div className="live-test-list">
        {submission.results.map(result => <article className="live-test-row" key={result.test_idx}>
          <div className="live-test-summary"><b>Test case #{result.test_idx}:</b><VerdictBadge verdict={result.verdict} detailed /><span>{result.time_ms ?? "—"} ms</span><span>{result.memory_kb ?? "—"} KB</span></div>
          {(result.sample_input != null || result.sample_expected != null || result.sample_actual != null) && <details className="sample-diagnostic">
            <summary>Xem input, output mong đợi và output của bạn</summary>
            {result.sample_truncated && <p className="muted">Nội dung dài; phần xem trước được giới hạn 100 KB.</p>}
            <div><label>Input<pre>{result.sample_input}</pre></label><label>Output mong đợi<pre>{result.sample_expected}</pre></label><label>Output của bạn<pre>{result.sample_actual}</pre></label></div>
          </details>}
          {result.log && result.verdict !== "CE" && <pre className="test-log">{result.log}</pre>}
        </article>)}
        {pending && resultCount === 0 && <p className="muted">Judge đang chuẩn bị sandbox...</p>}
      </div>

      <div className="submission-resource-summary">
        <span><b>Tài nguyên tổng:</b> {sumTime} ms · {(maxMemory / 1024).toFixed(2)} MB bộ nhớ cao nhất</span>
        <span><b>Thời gian chạy test lâu nhất:</b> {slowest} ms</span>
        <b>Điểm cuối cùng: {submission.score.toFixed(2)} / {submission.total_points.toFixed(2)} điểm</b>
      </div>
    </section> : <section className="submission-detail-card source-tab-panel">
      <div className="source-tab-toolbar"><div><h2>Mã nguồn thô</h2><span>{submission.code?.split("\n").length ?? 0} dòng · {languageNames[submission.language] ?? submission.language}</span></div><button className="secondary-button" onClick={() => void copySource()}>{copied ? <Check size={15} /> : <Copy size={15} />}{copied ? "Đã copy" : "Copy"}</button></div>
      {sourceError ? <div className="error-card">{sourceError}</div> : submission.code ? <CodeMirror value={submission.code} height="min(72vh, 850px)" extensions={[languageExtension]} editable={false} readOnly basicSetup={{ lineNumbers: true, foldGutter: true, highlightActiveLine: false, autocompletion: false }} /> : <p className="muted">Đang tải mã nguồn...</p>}
    </section>}
  </>;
}
