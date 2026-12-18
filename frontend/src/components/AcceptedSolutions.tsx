import { languageNames } from "../lib/types";
import { extensions } from "../lib/languageExtensions";
import { useEffect, useState } from "react";
import CodeMirror from "@uiw/react-codemirror";
import { Code2, Eye } from "lucide-react";
import { getAcceptedSolutions, getSubmission } from "../lib/api";
import type { AcceptedSolution, Language } from "../lib/types";


export default function AcceptedSolutions({ slug }: { slug: string }) {
  const [solutions, setSolutions] = useState<AcceptedSolution[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [source, setSource] = useState<{ language: Language; code: string; username: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setSolutions([]);
    setSelectedId(null);
    setSource(null);
    setError("");
    setLoading(true);
    void getAcceptedSolutions(slug).then(rows => {
      if (active) setSolutions(rows);
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : "Không tải được danh sách lời giải.");
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [slug]);

  async function openSolution(solution: AcceptedSolution) {
    setSelectedId(solution.submission_id);
    setSource(null);
    setError("");
    setSourceLoading(true);
    try {
      const result = await getSubmission(solution.submission_id, true);
      if (!result.code) throw new Error("Bài nộp không có mã nguồn để hiển thị.");
      setSource({ language: solution.language, code: result.code, username: solution.username });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không tải được mã nguồn.");
    } finally {
      setSourceLoading(false);
    }
  }

  return <section className="accepted-solutions">
    <h3><Code2 size={17} /> Lời giải của người đã AC</h3>
    {loading && <p className="muted" role="status">Đang tải lời giải...</p>}
    {error && <div className="form-error">{error}</div>}
    {!loading && !error && solutions.length === 0 && <p className="muted">Chưa có lời giải AC để xem.</p>}
    {solutions.length > 0 && <div className="accepted-solution-list">
      {solutions.map(solution => <button type="button" key={solution.submission_id}
        className={selectedId === solution.submission_id ? "selected" : ""}
        onClick={() => void openSolution(solution)}>
        <span><Eye size={14} /> {solution.display_name || solution.username}</span>
        <span>{languageNames[solution.language] ?? solution.language}</span>
        <span>{solution.time_ms == null ? "—" : `${solution.time_ms} ms`}</span>
      </button>)}
    </div>}
    {sourceLoading && <p className="muted" role="status">Đang tải mã nguồn...</p>}
    {source && <div className="accepted-solution-source">
      <div><b>Mã nguồn của {source.username}</b><span>{languageNames[source.language]}</span></div>
      <CodeMirror value={source.code} height="390px" extensions={extensions[source.language]}
        editable={false} readOnly theme="dark"
        basicSetup={{ lineNumbers: true, foldGutter: true, highlightActiveLine: false, autocompletion: false }} />
    </div>}
  </section>;
}
