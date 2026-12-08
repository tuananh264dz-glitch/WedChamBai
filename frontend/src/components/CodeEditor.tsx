import { useEffect, useRef, useState } from "react";
import { Maximize, Minimize } from "lucide-react";
import CodeMirror from "@uiw/react-codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { python } from "@codemirror/lang-python";
import { java } from "@codemirror/lang-java";
import type { Extension } from "@codemirror/state";
import type { Language } from "../lib/types";

const defaults: Record<Language, string> = {
  cpp17: "#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    ios::sync_with_stdio(false);\n    cin.tie(nullptr);\n\n    return 0;\n}\n",
  python3: "import sys\n\ndata = sys.stdin.read().split()\n# Viết lời giải tại đây\n",
  java: "import java.io.*;\nimport java.util.*;\n\npublic class Main {\n    public static void main(String[] args) throws Exception {\n        // Viết lời giải tại đây\n    }\n}\n",
};

const extensions: Record<Language, Extension[]> = {
  cpp17: [cpp()], python3: [python()], java: [java()],
};

export function starterCode(language: Language) { return defaults[language]; }

export default function CodeEditor({ slug, language, onChange, onLanguage }: {
  slug: string;
  language: Language;
  onChange: (value: string) => void;
  onLanguage: (language: Language) => void;
}) {
  const key = `oj-draft:${slug}:${language}`;
  const [value, setValue] = useState(defaults[language]);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const upload = useRef<{ language: Language; text: string } | null>(null);
  const picker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!expanded) return;
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setExpanded(false); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [expanded]);

  useEffect(() => {
    const file = upload.current;
    upload.current = null;
    let next = defaults[language];
    if (file?.language === language) {
      next = file.text;
    } else {
      if (picker.current) picker.current.value = "";
      try { next = localStorage.getItem(key) ?? next; } catch { /* Bộ nhớ bị chặn. */ }
    }
    setValue(next);
    onChange(next);
  }, [key, language, onChange]);

  async function readFile(file: File) {
    setError("");
    try {
      if (file.size > 4_000_000) throw new Error("Tệp quá lớn.");
      const text = await file.text();
      if (picker.current?.files?.[0] !== file) return;
      if (!text.trim() || text.includes("\0")) throw new Error("Hãy chọn tệp mã nguồn dạng văn bản.");
      if (text.length > 1_000_000) throw new Error("Mã nguồn vượt quá 1.000.000 ký tự.");
      const ext = file.name.split(".").pop()?.toLowerCase();
      const target = ext === "py" ? "python3" : ext === "java" ? "java" :
        ["cpp", "cc", "cxx"].includes(ext ?? "") ? "cpp17" : language;
      if (target === language) change(text);
      else {
        upload.current = { language: target, text };
        try { localStorage.setItem(`oj-draft:${slug}:${target}`, text); } catch { setError("Không thể lưu bản nháp trên trình duyệt."); }
        onLanguage(target);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể đọc tệp.");
      if (picker.current) picker.current.value = "";
    }
  }

  function change(next: string) {
    setValue(next);
    try { localStorage.setItem(key, next); } catch { setError("Không thể lưu bản nháp trên trình duyệt."); }
    onChange(next);
  }

  return <>
    <label className="source-picker">Dán bài làm của bạn ở đây hoặc nhập từ file:
      <input ref={picker} type="file" accept=".cpp,.cc,.cxx,.java,.py,.txt" onChange={e => {
        const file = e.target.files?.[0];
        if (file) void readFile(file);
      }} />
    </label>
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className={expanded ? "editor-frame expanded" : "editor-frame"}>
      <div className="editor-bar">
        <button type="button" aria-label={expanded ? "Thu nhỏ" : "Toàn màn hình"} aria-pressed={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? <Minimize size={17} /> : <Maximize size={17} />}
        </button>
      </div>
    <CodeMirror key={language} value={value} height={expanded ? "calc(100dvh - 26px)" : "clamp(340px, 65vh, 700px)"} extensions={extensions[language]} onChange={change}
      theme="dark" basicSetup={{ lineNumbers: true, foldGutter: true, autocompletion: true }} />
    </div>
  </>;
}
