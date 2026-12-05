import { useEffect, useState } from "react";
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

export default function CodeEditor({ slug, language, onChange }: {
  slug: string;
  language: Language;
  onChange?: (value: string) => void;
}) {
  const key = `oj-draft:${slug}:${language}`;
  const [value, setValue] = useState(() => localStorage.getItem(key) ?? defaults[language]);

  useEffect(() => {
    const draft = localStorage.getItem(key);
    const next = draft ?? defaults[language];
    setValue(next);
    onChange?.(next);
  }, [key, language]);

  function change(next: string) {
    setValue(next);
    localStorage.setItem(key, next);
    onChange?.(next);
  }

  return <div className="editor-frame">
    <CodeMirror value={value} height="390px" extensions={extensions[language]} onChange={change}
      theme="dark" basicSetup={{ lineNumbers: true, foldGutter: true, autocompletion: true }} />
    <div className="editor-foot"><span>Đã tự lưu bản nháp cho bài này</span><span>{value.split("\n").length} dòng</span></div>
  </div>;
}
