import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, FileArchive, Plus, Save, Trash2 } from "lucide-react";
import { addTestcase, deleteTestcase, downloadTestcaseFile, downloadTestcasesZip, getTestcase, getTestcases, rejudgeProblem, reorderTestcases, replaceTestcaseFile, saveTestcase, uploadTestcases, type TestcaseDetail, type TestcaseRow } from "../lib/api";
import GenerationPanel from "./GenerationPanel";

const sourceName: Record<TestcaseRow["source"], string> = { manual: "Tay", generated: "Tự sinh · cần kiểm tra", import: "Import" };
const blankDetail: TestcaseDetail = { id: 0, idx: 0, source: "manual", locked: true, is_sample: false, weight: 1, size_bytes: 0, input: "", output: "", input_truncated: false, output_truncated: false, input_size_bytes: 0, output_size_bytes: 0 };

export default function TestcaseEditor({ slug, onChanged }: { slug: string; onChanged: () => void }) {
  const [tests, setTests] = useState<TestcaseRow[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [detail, setDetail] = useState<TestcaseDetail>(blankDetail);
  const [isNew, setIsNew] = useState(false);
  const [zip, setZip] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function refresh(selectId?: number) {
    const rows = await getTestcases(slug);
    setTests(rows);
    const next = selectId ?? (rows.some(row => row.id === activeId) ? activeId : rows[0]?.id ?? null);
    setActiveId(next);
    if (next !== null) setDetail(await getTestcase(slug, rows.find(row => row.id === next)!.idx));
    else setDetail(blankDetail);
  }
  useEffect(() => { setError(""); refresh().catch(e => setError(e instanceof Error ? e.message : "Không tải được testcase.")); }, [slug]);

  const active = useMemo(() => tests.find(row => row.id === activeId), [tests, activeId]);
  async function select(row: TestcaseRow) {
    setIsNew(false); setActiveId(row.id); setMessage(""); setError("");
    try { setDetail(await getTestcase(slug, row.idx)); }
    catch (e) { setError(e instanceof Error ? e.message : "Không tải được testcase."); }
  }
  function newTest() { setIsNew(true); setActiveId(null); setDetail(blankDetail); setMessage(""); setError(""); }

  async function save() {
    setBusy(true); setMessage(""); setError("");
    try {
      const data = { input: detail.input_truncated ? undefined : detail.input, output: detail.output_truncated ? undefined : detail.output, weight: detail.weight, is_sample: detail.is_sample };
      if (isNew) {
        const created = await addTestcase(slug, { input: detail.input, output: detail.output, weight: detail.weight, is_sample: detail.is_sample });
        await refresh(created.id); setIsNew(false);
      } else if (active) {
        await saveTestcase(slug, active.idx, data);
        await refresh(active.id);
      }
      setMessage("Đã lưu testcase; test sửa tay đã được khóa."); onChanged();
    } catch (e) { setError(e instanceof Error ? e.message : "Không lưu được testcase."); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!active || !window.confirm(`Xóa testcase ${active.idx}?`)) return;
    setBusy(true); setMessage(""); setError("");
    try { await deleteTestcase(slug, active.idx); await refresh(); setMessage("Đã xóa testcase."); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : "Không xóa được testcase."); }
    finally { setBusy(false); }
  }

  async function move(offset: number) {
    if (!active) return;
    const target = active.idx - 1 + offset;
    if (target < 0 || target >= tests.length) return;
    const reordered = [...tests]; [reordered[active.idx - 1], reordered[target]] = [reordered[target], reordered[active.idx - 1]];
    setBusy(true); setError("");
    try { await reorderTestcases(slug, reordered.map(row => row.id)); await refresh(active.id); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : "Không đổi được thứ tự."); }
    finally { setBusy(false); }
  }

  async function replaceFile(field: "input" | "output", file?: File) {
    if (!active || !file) return;
    setBusy(true); setError(""); setMessage("");
    try { await replaceTestcaseFile(slug, active.idx, field, file); await refresh(active.id); setMessage(`Đã thay file ${field === "input" ? "Input" : "Output"}.`); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : "Không thay được file testcase."); }
    finally { setBusy(false); }
  }

  async function replaceZip() {
    if (!zip || !window.confirm("Thay toàn bộ testcase của bài bằng nội dung ZIP này?")) return;
    setBusy(true); setError(""); setMessage("");
    try { const result = await uploadTestcases(slug, zip); setZip(null); setIsNew(false); await refresh(); setMessage(`Đã thay toàn bộ bằng ${result.testcase_count} testcase từ ZIP.`); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : "Không thay được testcase từ ZIP."); }
    finally { setBusy(false); }
  }

  async function rejudge() {
    if (!window.confirm("Đưa toàn bộ bài nộp cũ của bài này vào hàng đợi chấm lại?")) return;
    setBusy(true); setError(""); setMessage("");
    try { const result = await rejudgeProblem(slug); setMessage(`Đã đưa ${result.queued_count} bài nộp vào hàng đợi chấm lại.`); }
    catch (e) { setError(e instanceof Error ? e.message : "Không chấm lại được bài nộp."); }
    finally { setBusy(false); }
  }

  const textarea = (field: "input" | "output", title: string, truncated: boolean, size: number) => <label className="testcase-content-field">{title}
    <textarea rows={11} value={detail[field]} readOnly={truncated} onChange={event => setDetail({ ...detail, [field]: event.target.value })} />
    {truncated && <small>File có {(size / 1024).toFixed(1)} KB; đang hiển thị 100 KB đầu.</small>}
    <div className="testcase-file-actions"><button className="secondary-button" type="button" disabled={!active || busy} onClick={() => active && downloadTestcaseFile(slug, active.idx, field).catch(e => setError(e.message))}><Download size={14} /> Tải xuống</button>
      <label className="secondary-button upload-replacement">Thay bằng file<input type="file" disabled={!active || busy} onChange={event => { void replaceFile(field, event.target.files?.[0]); event.target.value = ""; }} /></label></div>
  </label>;

  return <div className="testcase-editor">
    <div className="testcase-tools"><div><b>{tests.length}</b> testcase · test sửa tay được khóa khi sinh lại</div><button className="secondary-button" type="button" disabled={busy} onClick={() => downloadTestcasesZip(slug).catch(e => setError(e.message))}><FileArchive size={15} /> Tải toàn bộ ZIP</button></div>
    <div className="testcase-management-grid">
      <div className="testcase-list-panel"><div className="testcase-list-heading"><b>Danh sách test</b><button type="button" className="secondary-button" disabled={busy} onClick={newTest}><Plus size={15} /> Thêm test</button></div>
        <div className="table-scroll"><table className="problem-table testcase-table"><thead><tr><th>#</th><th>Nguồn</th><th>Kích thước</th><th>Điểm</th><th>Ví dụ</th><th>Khóa</th></tr></thead><tbody>
          {tests.map(row => <tr key={row.id} className={row.id === activeId && !isNew ? "selected-testcase" : ""} onClick={() => void select(row)}><td>{row.idx}</td><td>{sourceName[row.source]}</td><td>{(row.size_bytes / 1024).toFixed(1)} KB</td><td>{row.weight}</td><td>{row.is_sample ? "Có" : "—"}</td><td>{row.locked ? "🔒" : "—"}</td></tr>)}
          {!tests.length && <tr><td colSpan={6}>Chưa có testcase.</td></tr>}
        </tbody></table></div>
        <div className="testcase-zip-replace"><input type="file" accept=".zip,application/zip" onChange={event => setZip(event.target.files?.[0] ?? null)} /><button type="button" className="danger-button" disabled={!zip || busy} onClick={() => void replaceZip()}>Thay toàn bộ bằng ZIP</button></div>
      </div>
      <div className="testcase-detail-panel">
        <div className="testcase-edit-heading"><b>{isNew ? "Testcase mới" : active ? `Testcase ${active.idx}` : "Chọn testcase để xem và sửa"}</b>
          {!isNew && active && <div className="testcase-order-actions"><button className="secondary-button icon-button" title="Lên" disabled={busy || active.idx === 1} onClick={() => void move(-1)}><ArrowUp size={15} /></button><button className="secondary-button icon-button" title="Xuống" disabled={busy || active.idx === tests.length} onClick={() => void move(1)}><ArrowDown size={15} /></button></div>}
        </div>
        {(isNew || active) && <>
          <div className="testcase-edit-meta"><label>Điểm<input type="number" min="0.01" max="10000" step="any" value={detail.weight} onChange={event => setDetail({ ...detail, weight: Number(event.target.value) })} /></label><label className="sample-check"><input type="checkbox" checked={detail.is_sample} onChange={event => setDetail({ ...detail, is_sample: event.target.checked })} /> Hiện như ví dụ trong đề</label></div>
          <div className="testcase-input-output">{textarea("input", "Input", detail.input_truncated, detail.input_size_bytes)}{textarea("output", "Output", detail.output_truncated, detail.output_size_bytes)}</div>
          <div className="testcase-save-actions"><button className="primary-button" type="button" disabled={busy} onClick={() => void save()}><Save size={15} />{busy ? "Đang lưu..." : isNew ? "Thêm testcase" : "Lưu thay đổi"}</button>{active && <button className="danger-button" type="button" disabled={busy} onClick={() => void remove()}><Trash2 size={15} /> Xóa test</button>}</div>
        </>}
      </div>
    </div>
    <div className="testcase-rejudge"><div><b>Đã sửa testcase?</b><small>Đưa các bài nộp cũ của bài này vào hàng đợi hiện có.</small></div><button className="secondary-button" type="button" disabled={busy} onClick={() => void rejudge()}>Chấm lại các bài nộp cũ của bài này</button></div>
    <GenerationPanel slug={slug} onApplied={onChanged} />
    {message && <div className="form-success">{message}</div>}{error && <div className="form-error">{error}</div>}
  </div>;
}
