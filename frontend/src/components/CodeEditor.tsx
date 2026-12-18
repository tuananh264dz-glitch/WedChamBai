import { extensions } from "../lib/languageExtensions";
import { useEffect, useRef, useState } from "react";
import { Maximize, Minimize } from "lucide-react";
import CodeMirror from "@uiw/react-codemirror";
import type { Language } from "../lib/types";

const defaults: Record<Language, string> = {
  c: "#include <stdio.h>\n\nint main(void) {\n    return 0;\n}\n",
  csharp: "using System;\n\nclass Program {\n    static void Main() {\n        // Viết lời giải tại đây\n    }\n}\n",
  cpp17: "#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    ios::sync_with_stdio(false);\n    cin.tie(nullptr);\n\n    return 0;\n}\n",
  python3: "import sys\n\ndata = sys.stdin.read().split()\n# Viết lời giải tại đây\n",
  java: "import java.io.*;\nimport java.util.*;\n\npublic class Main {\n    public static void main(String[] args) throws Exception {\n        // Viết lời giải tại đây\n    }\n}\n",
};

export function starterCode(language: Language) { return defaults[language]; }

export default function CodeEditor({ value, language, onChange, onLanguage }: {
  value: string;
  language: Language;
  onChange: (value: string) => void;
  onLanguage: (language: Language) => void;
}) {
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!expanded) return;
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setExpanded(false); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [expanded]);

  async function readFile(file: File) {
    setError("");
    try {
      if (file.size > 4_000_000) throw new Error("Tệp quá lớn.");
      const text = await file.text();
      if (picker.current?.files?.[0] !== file) return;
      if (!text.trim() || text.includes("\0")) throw new Error("Hãy chọn tệp mã nguồn dạng văn bản.");
      if (text.length > 1_000_000) throw new Error("Mã nguồn vượt quá 1.000.000 ký tự.");
      const ext = file.name.split(".").pop()?.toLowerCase();
      const target = ext === "c" ? "c" : ext === "cs" ? "csharp" : ext === "py" ? "python3" : ext === "java" ? "java" :
        ["cpp", "cc", "cxx"].includes(ext ?? "") ? "cpp17" : language;
      onLanguage(target);
      onChange(text);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể đọc tệp.");
      if (picker.current) picker.current.value = "";
    }
  }

  return <>
    <label className="source-picker">Dán bài làm của bạn ở đây hoặc nhập từ file:
      <input ref={picker} type="file" accept=".c,.cs,.cpp,.cc,.cxx,.java,.py,.txt" onChange={e => {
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
    <CodeMirror key={language} value={value} height={expanded ? "calc(100dvh - 26px)" : "clamp(340px, 65vh, 700px)"} extensions={extensions[language]} onChange={onChange}
      theme="dark" basicSetup={{ lineNumbers: true, foldGutter: true, autocompletion: true }} />
    </div>
  </>;
}
