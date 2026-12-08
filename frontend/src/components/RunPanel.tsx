import { useEffect, useRef, useState } from "react";
import { Play } from "lucide-react";
import { createRun, getRun } from "../lib/api";
import type { Language, RunResult } from "../lib/types";
import "./RunPanel.css";

export default function RunPanel({ language, code, sample }: { language: Language; code: string; sample: string }) {
  const [input, setInput] = useState(sample);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState("");
  const timer = useRef(0);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => {
    controller.current?.abort();
    window.clearTimeout(timer.current);
  }, []);

  async function run() {
    if (busy) return;
    const { signal } = controller.current = new AbortController();
    setBusy(true);
    setError("");
    setResult(null);
    function fail(reason: unknown) {
      if (signal.aborted) return;
      setError(reason instanceof Error ? reason.message : "Không thể chạy thử.");
      setBusy(false);
    }
    try {
      const { id } = await createRun(language, code, input, signal);
      async function poll() {
        try {
          const next = await getRun(id, signal);
          if (signal.aborted) return;
          setResult(next);
          if (next.status === "DONE") setBusy(false);
          else timer.current = window.setTimeout(poll, 800);
        } catch (reason) { fail(reason); }
      }
      if (!signal.aborted) timer.current = window.setTimeout(poll, 800);
    } catch (reason) { fail(reason); }
  }

  return <details className="run-panel">
    <summary>Chạy thử</summary>
    <label>Dữ liệu vào<textarea rows={5} spellCheck={false} value={input} onChange={e => setInput(e.target.value)} /></label>
    <button type="button" className="primary-button" disabled={busy} onClick={run}>
      <Play size={15} /> {busy ? result?.status === "RUNNING" ? "Đang chạy…" : "Đang chờ…" : "Chạy thử"}
    </button>
    {error && <p className="form-error" role="alert">{error}</p>}
    {result?.status === "DONE" && <div aria-live="polite">
      <p><b>{result.verdict}</b> · {result.time_ms ?? "—"} ms · {result.memory_kb ?? "—"} KB</p>
      <b>Kết quả (stdout)</b><pre>{result.stdout || "Không có dữ liệu"}</pre>
      {result.stderr && <><b>Lỗi (stderr)</b><pre>{result.stderr}</pre></>}
    </div>}
  </details>;
}
