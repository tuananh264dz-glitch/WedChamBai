import { useEffect, useRef, useState } from "react";
import { Play } from "lucide-react";
import { createRun, getRun } from "../lib/api";
import type { Language, RunResult } from "../lib/types";
import "./RunPanel.css";

type Test = { input: string; output: string; compare: boolean; result?: RunResult; error?: string };
const blank = (): Test => ({ input: "", output: "", compare: false });
const normalize = (text: string) => text.replace(/\r\n?/g, "\n").split("\n").map(s => s.trimEnd()).join("\n").trimEnd();

function Output({ test }: { test: Test }) {
  const r = test.result;
  if (!r) return null;
  if (r.status !== "DONE") return <p>{r.status === "RUNNING" ? "Đang chạy…" : "Đang chờ…"}</p>;
  const actual = normalize(r.stdout);
  const expected = normalize(test.output);
  const clipped = new TextEncoder().encode(r.stdout).length >= 65533;
  const compare = test.compare && r.verdict === "OK" && !clipped;
  const lines = actual.split("\n"), target = expected.split("\n");
  const difference = compare && actual !== expected ? Array.from({ length: Math.max(lines.length, target.length) },
    (_, i) => i).filter(i => lines[i] !== target[i]) : [];
  return <div aria-live="polite">
    <p><b>{r.verdict}</b> · {r.time_ms ?? "—"} ms · {r.memory_kb ?? "—"} KB</p>
    {clipped && <p>Đầu ra có thể bị cắt ở 64 KB. Không thể đối chiếu đầy đủ.</p>}
    {compare && (difference.length ? <div className="run-diff">
      <strong>Khác {difference.length} dòng · Hiển thị tối đa 10 dòng</strong>
      {difference.slice(0, 10).map(i => <div key={i}>Dòng {i + 1}
        <pre>− Nhận được   {lines[i] ?? "∅"}{"\n"}+ Mong đợi    {target[i] ?? "∅"}</pre>
      </div>)}
    </div> : <strong className="run-match">✓ Khớp kết quả</strong>)}
    <pre>{r.stdout || "Không có đầu ra"}</pre>
    {r.stderr && <><b>Thông báo lỗi</b><pre>{r.stderr}</pre></>}
  </div>;
}

export default function RunPanel({ language, code, samples }: {
  language: Language; code: string; samples: { input: string; output: string }[];
}) {
  const [tests, setTests] = useState<Test[]>(() => samples.length
    ? samples.slice(0, 5).map(s => ({ ...s, compare: true })) : [blank()]);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState({ language, code });
  const panel = useRef<HTMLDetailsElement>(null);
  const controller = useRef<AbortController | null>(null);
  const nextAllowed = useRef(0);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (e.ctrlKey && e.key === "Enter" && !e.repeat) {
        e.preventDefault();
        button.current?.click();
      }
    }
    window.addEventListener("keydown", shortcut, true);
    return () => {
      window.removeEventListener("keydown", shortcut, true);
      controller.current?.abort();
    };
  }, []);

  function update(index: number, patch: Partial<Test>) {
    setTests(rows => rows.map((t, i) => i === index ? { ...t, ...patch } : t));
  }

  async function run() {
    if (busy || !code.trim()) return;
    if (panel.current) {
      panel.current.open = true;
      panel.current.scrollIntoView({ block: "nearest" });
    }
    const { signal } = controller.current = new AbortController();
    const wait = (ms: number) => new Promise<void>(resolve => window.setTimeout(resolve, ms));
    setBusy(true);
    setSource({ language, code });
    setTests(tests.map(t => ({ ...t, result: undefined, error: undefined })));
    for (const [index, test] of tests.entries()) {
      try {
        await wait(Math.max(0, nextAllowed.current - Date.now()));
        if (signal.aborted) return;
        const { id } = await createRun(language, code, test.input, signal);
        nextAllowed.current = Date.now() + 3100;
        while (!signal.aborted) {
          await wait(650);
          if (signal.aborted) return;
          const result = await getRun(id, signal);
          if (signal.aborted) return;
          update(index, { result });
          if (result.status === "DONE") break;
        }
      } catch (e) {
        if (signal.aborted) return;
        update(index, { error: e instanceof Error ? e.message : "Không thể chạy thử." });
      }
    }
    if (!signal.aborted) setBusy(false);
  }

  return <details ref={panel} className="run-panel" open>
    <summary>Chạy thử · Ctrl + Enter</summary>
    <div className="run-controls">
      <button ref={button} type="button" className="primary-button" disabled={busy || !code.trim()} onClick={run}>
        <Play size={15} /> {busy ? "Đang chạy…" : "Chạy " + tests.length + " test"}
      </button>
      <button className="secondary-button" disabled={busy || tests.length >= 5} onClick={() => setTests([...tests, blank()])}>+ Thêm test</button>
      {busy && <button className="secondary-button" onClick={() => { controller.current?.abort(); setBusy(false); }}>Dừng theo dõi</button>}
    </div>
    {tests.length > 1 && <small>Chạy lần lượt, cách nhau ít nhất 3 giây. Tối đa 5 test.</small>}
    {tests.some(t => t.result) && (source.language !== language || source.code !== code) && <p role="status">Kết quả bên dưới thuộc phiên bản code trước.</p>}
    {tests.map((test, i) => <fieldset key={i} disabled={busy}>
      <legend>Test {i + 1}</legend>
      <label>Dữ liệu vào<textarea rows={3} spellCheck={false} value={test.input}
        onChange={e => update(i, { input: e.target.value, result: undefined, error: undefined })} /></label>
      <label><input type="checkbox" checked={test.compare} onChange={e => update(i, { compare: e.target.checked })} /> Đối chiếu kết quả</label>
      {test.compare && <label>Đầu ra mong đợi<textarea rows={2} value={test.output} onChange={e => update(i, { output: e.target.value })} /></label>}
      {test.error && <p role="alert" className="form-error">{test.error}</p>}
      <Output test={test} />
      {tests.length > 1 && <button className="secondary-button" onClick={() => setTests(tests.filter((_, j) => i !== j))}>Xóa test {i + 1}</button>}
    </fieldset>)}
  </details>;
}
