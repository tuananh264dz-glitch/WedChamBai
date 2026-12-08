import { useRef, useState } from "react";
import Markdown from "./Markdown";
import "./Discussion.css";

export default function MarkdownEditor({ value, onChange, blog = false }: {
  value: string; onChange: (value: string) => void; blog?: boolean;
}) {
  const input = useRef<HTMLTextAreaElement>(null);
  function format(left: string, right: string) {
    const field = input.current;
    if (!field) return;
    const { selectionStart: start, selectionEnd: end } = field;
    onChange(value.slice(0, start) + left + value.slice(start, end) + right + value.slice(end));
    requestAnimationFrame(() => {
      field.focus();
      field.setSelectionRange(start + left.length, end + left.length);
    });
  }
  const [preview, setPreview] = useState(false);
  return <div className="md-compose">
    <div className="talk-actions">
      <button type="button" aria-pressed={!preview} onClick={() => setPreview(false)}>Viết</button>
      <button type="button" aria-pressed={preview} onClick={() => setPreview(true)}>Xem trước</button>
      {!blog && !preview && <div className="comment-tools">
        {[["B", "In đậm", "**", "**"], ["I", "In nghiêng", "*", "*"], ["x²", "Công thức", "$", "$"],
          ["↗", "Liên kết", "[", "](https://)"], ["❝", "Trích dẫn", "\n> ", ""], ["</>", "Khối code", "\n```\n", "\n```\n"],
          ["1.", "Danh sách số", "\n1. ", ""], ["•", "Danh sách", "\n- ", ""]].map(([icon, title, left, right]) =>
          <button key={title} type="button" title={title} aria-label={title} onClick={() => format(left, right)}>{icon}</button>)}
      </div>}
      <small>Markdown · LaTeX</small>
    </div>
    {preview ? <div className="md-preview"><Markdown>{value || "*Chưa có nội dung.*"}</Markdown></div> :
      <textarea ref={input} aria-label={blog ? "Nội dung bài viết" : "Nội dung bình luận"} rows={blog ? 16 : 4}
        value={value} onChange={e => onChange(e.target.value)} placeholder={blog ? "Viết bài của bạn…" : "Viết bình luận…"} />}
  </div>;
}
