import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { BookOpen, Check, Clock3, Code2, FileText, HardDrive, Send, Terminal, Trophy } from "lucide-react";
import Loading from "../components/Loading";
import Markdown from "../components/Markdown";
import CodeEditor, { starterCode } from "../components/CodeEditor";
import VerdictBadge from "../components/VerdictBadge";
import { getProblem, getSubmission, submitCode } from "../lib/api";
import type { Language, Problem, SubmissionDetail } from "../lib/types";

const languageNames: Record<Language, string> = { cpp17: "C++17", python3: "Python 3", java: "Java" };

export default function ProblemDetailPage() {
  const { slug = "" } = useParams();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [language, setLanguage] = useState<Language>("cpp17");
  const [code, setCode] = useState(() => starterCode("cpp17"));
  const [submission, setSubmission] = useState<SubmissionDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getProblem(slug).then(p => active && setProblem(p)).catch(e => active && setError(e instanceof Error ? e.message : "Không tải được đề bài"));
    return () => { active = false; };
  }, [slug]);

  async function sendSubmission() {
    if (!problem || busy) return;
    setBusy(true); setError(""); setSubmission(null);
    try {
      const queued = await submitCode(problem.slug, language, code);
      let result = await getSubmission(queued.id);
      setSubmission(result);
      while (result.verdict === "QUEUED" || result.verdict === "RUNNING") {
        await new Promise(resolve => setTimeout(resolve, 1200));
        result = await getSubmission(queued.id);
        setSubmission(result);
      }
      setSubmission(await getSubmission(queued.id, true));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không gửi được bài giải");
    } finally { setBusy(false); }
  }

  if (!problem && !error) return <Loading label="Đang tải đề bài..." />;
  if (error && !problem) return <div className="error-card">{error}</div>;
  if (!problem) return null;

  return <>
    <div className="detail-heading">
      <div><h1>{problem.title}</h1><div className="detail-tags"><span className="locked-tag">🔒 DSA</span>{problem.tags.map(tag => <span className="tag-pill" key={tag}>{tag}</span>)}</div></div>
      <button className="pdf-link" onClick={() => window.print()}><FileText size={22} /> Xem / in đề</button>
    </div>
    <div className="problem-detail-grid">
      <article className="problem-statement">
        <div className="statement-meta"><span><Clock3 size={16} /> Giới hạn thời gian: <b>{(problem.time_limit_ms / 1000).toFixed(problem.time_limit_ms % 1000 ? 1 : 0)}s</b></span><span><HardDrive size={16} /> Bộ nhớ: <b>{problem.memory_limit_mb} MB</b></span></div>
        <Markdown>{problem.statement_md || "Đề bài chưa có nội dung."}</Markdown>
        {problem.input_format && <section className="statement-section"><h2>Đầu vào</h2><Markdown>{problem.input_format}</Markdown></section>}
        {problem.constraints && <section className="statement-section"><h2>Giới hạn</h2><Markdown>{problem.constraints}</Markdown></section>}
        {problem.output_format && <section className="statement-section"><h2>Đầu ra</h2><Markdown>{problem.output_format}</Markdown></section>}
        {problem.samples.length > 0 && <section className="samples-section"><h2>Ví dụ</h2>{problem.samples.map((sample, i) => <div className="sample-pair" key={i}>
          <div><b>Input {String(i + 1).padStart(2, "0")}</b><pre>{sample.input}</pre></div>
          <div><b>Output {String(i + 1).padStart(2, "0")}</b><pre>{sample.output}</pre></div>
          {sample.explanation && <p><b>Giải thích:</b> {sample.explanation}</p>}
        </div>)}</section>}

        <section className="editor-section" id="submit">
          <div className="editor-heading"><div><Code2 size={19} /><h2>Nộp bài giải</h2></div><label>Ngôn ngữ<select value={language} onChange={e => setLanguage(e.target.value as Language)}>{Object.entries(languageNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label></div>
          <CodeEditor key={`${problem.slug}:${language}`} slug={problem.slug} language={language} onChange={setCode} />
          <div className="submit-row"><span><Check size={15} /> Code được tự lưu trên trình duyệt</span><button className="primary-button submit-button" onClick={sendSubmission} disabled={busy}><Send size={16} /> {busy ? "Đang chấm..." : "Gửi bài giải"}</button></div>
          {error && <div className="form-error">{error}</div>}
          {submission && <div className="result-card">
            <div className="result-heading"><div><Trophy size={19} /><b>Kết quả bài nộp #{submission.id}</b></div><VerdictBadge verdict={submission.verdict} /></div>
            <div className="result-summary"><span>Điểm: <b>{submission.score.toFixed(2)}</b></span><span><Clock3 size={15} /> {submission.time_ms ?? 0} ms</span><span><HardDrive size={15} /> {((submission.memory_kb ?? 0) / 1024).toFixed(1)} MB</span><Link to={`/submissions/${submission.id}`}>Xem chi tiết</Link></div>
            <div className="test-results">{submission.results?.map(result => <div className="test-result" key={result.test_idx}><span>Test {result.test_idx}</span><VerdictBadge verdict={result.verdict} /><span>{result.time_ms ?? "—"} ms</span><span>{result.memory_kb ?? "—"} KB</span>{result.log && <pre>{result.log}</pre>}</div>)}</div>
          </div>}
        </section>
      </article>
      <aside className="problem-side">
        <button className="primary-button side-submit" onClick={() => document.querySelector("#submit")?.scrollIntoView({ behavior: "smooth" })}><Send size={16} /> Gửi bài giải</button>
        <div className="side-links"><Link to={`/submissions?problem=${problem.slug}`}>Danh sách bài nộp</Link><Link to={`/submissions?problem=${problem.slug}&verdict=AC`}>Bài nộp tốt nhất</Link></div>
        <div className="problem-facts"><b><Trophy size={16} /> Điểm:</b><span>{problem.difficulty ?? "1,00 (OI)"}</span><b><Clock3 size={16} /> Thời gian:</b><span>{(problem.time_limit_ms / 1000).toFixed(1)}s</span><b><HardDrive size={16} /> Bộ nhớ:</b><span>{problem.memory_limit_mb}M</span><b><Terminal size={16} /> Input:</b><span>stdin</span><b><FileText size={16} /> Output:</b><span>stdout</span></div>
        <div className="problem-facts source-fact"><b><BookOpen size={16} /> Nguồn bài:</b><span>28TECH</span><b>Ngôn ngữ cho phép</b><span>C, C++, Java, Python</span></div>
      </aside>
    </div>
  </>;
}
