import { languageNames } from "../lib/types";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CircleCheck, LockKeyhole, BookOpen, Clock3, Download, FileText, HardDrive, Pencil, Send, Terminal, Trophy } from "lucide-react";
import Loading from "../components/Loading";
import Markdown from "../components/Markdown";
import { VirtualClock } from "./VirtualPanel";
import "./ContestView.css";
import Tutor from "../components/Tutor";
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



function StatementSection({ title, text }: { title: string; text: string }) {
  if (!text?.trim()) return null;
  // Only turn plain lines into bullets. Keep existing Markdown blocks intact.
  const hasBlocks = /^(?: {4}|\t| *([#>]|[-+*•]\s|\d+[.)]\s|~~~|\x60{3}|\$\$|---|===|\[.+\]:))|\|/m.test(text);
  const content = hasBlocks ? text : text.split(/\r?\n/)
    .map(line => line.trim()).filter(Boolean).map(line => "- " + line).join("\n");
  return <section className="statement-section">
    <h2>{title}</h2>
    <Markdown>{content}</Markdown>
  </section>;
}

function SampleText({ value }: { value: string }) {
  const [label, setLabel] = useState("Copy");
  return <div className="sample-box"><button type="button" aria-live="polite" onClick={async () => {
    try { await navigator.clipboard.writeText(value); setLabel("Đã chép"); }
    catch { setLabel("Hãy chép thủ công"); }
  }}>{label}</button><pre>{value}</pre></div>;
}

export default function ProblemDetailPage({ submit = false }: { submit?: boolean }) {
  const location = useLocation();
  const [restored, setRestored] = useState(0);
  useEffect(() => {
    if (!submit) return;
    const reset = () => setRestored(n => n + 1);
    const restore = (event: PageTransitionEvent) => { if (event.persisted) reset(); };
    window.addEventListener("pageshow", restore);
    window.addEventListener("popstate", reset);
    return () => {
      window.removeEventListener("pageshow", restore);
      window.removeEventListener("popstate", reset);
    };
  }, [submit]);
  return <ProblemView key={location.key + ":" + restored} submit={submit} />;
}

function ProblemView({ submit }: { submit: boolean }) {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const virtual = params.get("virtual") || undefined;
  const contest = params.get("contest") || undefined;
  const { user } = useAuth();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [mySubmissions, setMySubmissions] = useState<Submission[]>([]);
  const [problemMe, setProblemMe] = useState<ProblemMe | null>(null);
  const [personalLoading, setPersonalLoading] = useState(true);
  const [personalError, setPersonalError] = useState("");
  const [discussionId, setDiscussionId] = useState<number>();
  const [virtualActive, setVirtualActive] = useState(false);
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
  const [language, setLanguage] = useState<Language>("cpp17");
  const [code, setCode] = useState(() => starterCode(language));
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setProblem(null); setMySubmissions([]); setProblemMe(null);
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
      const queued = await submitCode(problem.slug, language, code, contest, virtual);
      setLanguage("cpp17");
      setCode(starterCode("cpp17"));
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
  if (!problem || !user) return null;

  const nativeSeconds = 1;
  const defaultSeconds = problem.time_limit_ms / 1000;
  const problemPath = "/problem/" + encodeURIComponent(problem.slug);
  const suffix = contest ? "?contest=" + encodeURIComponent(contest) : virtual ? "?virtual=" + encodeURIComponent(virtual) : "";
  const statement = <>
        <Markdown>{problem.statement_md || "Đề bài chưa có nội dung."}</Markdown>
        <StatementSection title="Đầu vào" text={problem.input_format} />
        <StatementSection title="Giới hạn" text={problem.constraints} />
        <StatementSection title="Đầu ra" text={problem.output_format} />
        {problem.samples.length > 0 && <section className="samples-section"><h2>Ví dụ</h2>{problem.samples.map((sample, i) => <div className="sample-pair" key={i}>
          <div><b>Input {String(i + 1).padStart(2, "0")}</b><SampleText value={sample.input} /></div>
          <div><b>Output {String(i + 1).padStart(2, "0")}</b><SampleText value={sample.output} /></div>
          {sample.explanation && <p><b>Giải thích:</b> {sample.explanation}</p>}
        </div>)}</section>}

  </>;
  if (submit) return <div className="problem-catalog problem-view submission-form">
    {virtual && <VirtualClock key={virtual} slug={virtual} onActive={setVirtualActive} />}
    <h1>Nộp bài <Link to={problemPath + suffix}>{problem.title}</Link></h1>
    <div className="submission-sheet">
      <CodeEditor value={code} language={language} onChange={setCode} onLanguage={setLanguage} />
      <select aria-label="Ngôn ngữ lập trình" value={language} onChange={e => {
        const next = e.target.value as Language;
        setLanguage(next);
        setCode(starterCode(next));
      }}>{Object.entries(languageNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select>
      <p className="muted" aria-live="polite">Giới hạn mỗi test cho {languageNames[language]} là {language === "c" || language === "cpp17" ? nativeSeconds : defaultSeconds} giây.</p>
      <div className="submit-row">
        <button className="primary-button" onClick={sendSubmission} disabled={busy || !code.trim() || (!!virtual && !virtualActive)}>{busy ? "Đang gửi…" : "Nộp bài!"}</button>
      </div>
      {error && <p role="alert" className="form-error">{error}</p>}
    </div>
          {!contest && !virtual && <Tutor key={problem.slug + language} slug={problem.slug} language={language} code={code} />}
          <RunPanel key={`run:${problem.slug}`} language={language} code={code} samples={problem.samples} />
          {!contest && !virtual && <AcceptedSolutions key={`solutions:${problem.slug}`} slug={problem.slug} />}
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
    {virtual && <VirtualClock key={virtual} slug={virtual} />}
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
        <div className="statement-content">{statement}</div>
        {!contest && !virtual && <div ref={discussion} className="problem-discussion">
          {discussionId === problem.id && <Suspense fallback={<p>Đang tải bình luận…</p>}>
            <Comments targetType="problem" targetId={problem.id} />
          </Suspense>}
        </div>}
      </article>
      <aside className="problem-side">
        <Link className="primary-button side-submit" to={problemPath + "/submit" + suffix}><Send size={16} /> Gửi bài giải</Link>
        <div className="problem-info">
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
            <div><b><Trophy size={15} /> Điểm:</b><span>{problem.total_points.toLocaleString("vi-VN", { minimumFractionDigits: 2 })}</span></div>
            <div><b><Clock3 size={15} /> {defaultSeconds === nativeSeconds ? "Giới hạn thời gian" : "C / C++"}</b><span>{nativeSeconds} s/test</span></div>
            {defaultSeconds !== nativeSeconds && <div><b>Ngôn ngữ khác</b><span>{defaultSeconds} s/test</span></div>}
            <div><b><HardDrive size={15} /> Giới hạn bộ nhớ:</b><span>{problem.memory_limit_mb}M</span></div>
            <div><b><Terminal size={15} /> Input:</b><span>stdin</span></div><div><b><FileText size={15} /> Output:</b><span>stdout</span></div>
          </div>
          <div className="source-fact"><b><BookOpen size={15} /> Nguồn bài:</b><div>PandaCode</div>
            <details><summary>Dạng bài</summary><div>{[...problem.tags, problem.difficulty].filter(Boolean).join(", ") || "Chưa phân loại"}</div></details>
            <details open><summary>Ngôn ngữ cho phép</summary><div>{Object.values(languageNames).join(", ")}</div></details>
          </div>
        </div>
      </aside>
    </div>
  </div>;
}
