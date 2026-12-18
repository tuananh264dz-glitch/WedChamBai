import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { askTutor, tutorStatus } from "../lib/api";
import type { Language } from "../lib/types";
import "./Tutor.css";

export default function Tutor({ slug, language, code }: { slug: string; language: Language; code: string }) {
  const [available, setAvailable] = useState<boolean>();
  const [external, setExternal] = useState(false);
  const [include, setInclude] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Awaited<ReturnType<typeof askTutor>>>();
  const [reviewed, setReviewed] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    tutorStatus(slug).then(r => { if (active) setAvailable(r.external); }).catch(() => { if (active) setError("Trợ giảng chưa khả dụng cho bài này."); });
    return () => { active = false; };
  }, [slug]);
  async function ask(mode: "hint" | "complexity" | "debug") {
    if (busy) return;
    setBusy(true); setError(""); setAnswer(undefined);
    const source = include ? code : "";
    try {
      setAnswer(await askTutor(slug, { external, language, mode, code: source, question }));
      setReviewed(source);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  const oversized = include && code.length > 16000;
  return <details className="panda-tutor">
    <summary><Sparkles size={16}/> Trợ giảng Panda</summary>
    {available !== undefined && <>
      <p>Chọn một hướng hỗ trợ. Gợi ý cục bộ dựa trên chủ đề, giới hạn và kết quả nộp gần nhất.</p>
      <fieldset disabled={busy}>
        {available && <label><input type="checkbox" checked={external} onChange={e => { setExternal(e.target.checked); setInclude(false); }}/> Dùng Claude đến khi bỏ chọn</label>}
        {external &&
          <p>Claude sẽ nhận đề công khai, ngôn ngữ, kết quả gần nhất, câu hỏi và code nếu bạn chọn gửi. Không đưa mật khẩu hay khóa API vào yêu cầu.</p>}
          <textarea rows={3} maxLength={600} value={question} placeholder="Bạn đang vướng ở bước nào?" aria-label="Câu hỏi cho trợ giảng" onChange={e => setQuestion(e.target.value)}/>
        {!external && <p>Tra cứu cục bộ theo từ khóa, ví dụ “BFS là gì?” hoặc “Lỗi TLE”.</p>}
        <label><input type="checkbox" checked={include} onChange={e => setInclude(e.target.checked)}/> {external ? "Gửi code đang viết cho Claude" : "Phân tích code đang viết trên máy chủ PandaCode"}</label>
        {oversized && <p role="alert">Giới hạn 16.000 ký tự. Bỏ chọn code để tiếp tục.</p>}
        <div>{([["hint", "Gợi ý cách làm"], ["debug", "Tìm lỗi"], ["complexity", "Độ phức tạp"]] as const).map(([key, title]) =>
          <button key={key} className="secondary-button" type="button" disabled={oversized} onClick={() => ask(key)}>{title}</button>)}</div>
      </fieldset>
    </>}
    {busy && <p role="status">Đang chuẩn bị gợi ý…</p>}
    {error && <p role="alert">{error}</p>}
    {answer && <article aria-live="polite"><b>{answer.source}</b>
      {reviewed && reviewed !== code && <p>Gợi ý dành cho bản code trước.</p>}
      <p>{answer.answer}</p><small>Hãy kiểm chứng gợi ý bằng test của bạn.</small></article>}
  </details>;
}
