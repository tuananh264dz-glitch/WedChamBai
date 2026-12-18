import { useEffect, useState, type FormEvent } from "react";
import { Check, Download, Layers3, Plus, Save, Trash2 } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { createProblem, deleteProblem, deletionSummary, downloadBackup, getGroups, getProblemPage, importBulkZip, previewBulkZip, updateProblem } from "../lib/api";
import type { BulkImportPreview, GroupSummary, Problem } from "../lib/types";
import "./AdminPage.css";
import JudgeMonitor from "./JudgeMonitor";
import PresenceMonitor from "./PresenceMonitor";
import TestcaseEditor from "./TestcaseEditor";

type FormState = { weighted_scoring: boolean; slug: string; title: string; statement_md: string; input_format: string; output_format: string; constraints: string; time_limit_ms: string; memory_limit_mb: string; total_points: string; tags: string; samples: string; visibility: "public" | "private" | "group"; group_id: string };
const blank: FormState = { weighted_scoring: false, slug: "", title: "", statement_md: "", input_format: "", output_format: "", constraints: "", time_limit_ms: "1000", memory_limit_mb: "256", total_points: "100", tags: "", samples: "[]", visibility: "public", group_id: "" };

export default function AdminPage() {
  const [problems, setProblems] = useState<Problem[]>([]);
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [selected, setSelected] = useState("");
  const [form, setForm] = useState<FormState>(blank);
  const [activeTab, setActiveTab] = useState<"problem" | "testcases">("problem");
  const [bulkFile, setBulkFile] = useState<File | null>(null);
  const [bulkPreview, setBulkPreview] = useState<BulkImportPreview | null>(null);
  const [bulkMessage, setBulkMessage] = useState("");
  const [bulkError, setBulkError] = useState("");
  const [backupBusy, setBackupBusy] = useState(false);
  const [backupMessage, setBackupMessage] = useState("");
  const [backupError, setBackupError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function allProblems() {
    const items: Problem[] = [];
    for (let page = 1; ; page++) {
      const data = await getProblemPage({ page, limit: 100, q: "", sort: "id", order: "asc", tag: "", difficulty: "", hideSolved: false });
      items.push(...data.items);
      if (!data.items.length || items.length >= data.total) return items;
    }
  }

  async function refresh() { const [result, availableGroups] = await Promise.all([allProblems(), getGroups()]); setProblems(result); setGroups(availableGroups); return result; }
  useEffect(() => {
    refresh().then(result => {
      const requestedSlug = new URLSearchParams(window.location.search).get("problem");
      const requestedProblem = result.find(item => item.slug === requestedSlug);
      if (requestedProblem) {
        setSelected(requestedProblem.slug);
        setForm(formFromProblem(requestedProblem));
      }
    }).catch(e => setError(e instanceof Error ? e.message : "Không tải được trang quản trị."))
      .finally(() => setLoading(false));
  }, []);

  function choose(slug: string) {
    setActiveTab("problem");
    setSelected(slug); setMessage(""); setError("");
    const p = problems.find(item => item.slug === slug);
    setForm(p ? formFromProblem(p) : blank);
  }

  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setMessage(""); setError("");
    try {
      const data = { weighted_scoring: form.weighted_scoring, slug: form.slug.trim(), title: form.title.trim(), statement_md: form.statement_md, input_format: form.input_format, output_format: form.output_format, constraints: form.constraints, time_limit_ms: Number(form.time_limit_ms), memory_limit_mb: Number(form.memory_limit_mb), total_points: Number(form.total_points), tags: form.tags.split(",").map(t => t.trim()).filter(Boolean), samples: JSON.parse(form.samples || "[]"), visibility: form.visibility, group_id: form.visibility === "group" ? Number(form.group_id) : null };
      if (selected) await updateProblem(selected, data);
      else await createProblem(data);
      setMessage(selected ? "Đã cập nhật bài tập." : "Đã tạo bài tập mới.");
      await refresh();
      if (!selected) setForm(blank);
      else setSelected(data.slug);
    } catch (e) { setError(e instanceof Error ? e.message : "Không lưu được bài tập. Kiểm tra JSON ví dụ."); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!selected || busy) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const info = await deletionSummary(selected);
      const warning = [
        `Xóa vĩnh viễn “${info.title}” (${selected})?`,
        `Sẽ xóa toàn bộ ${info.total} bài nộp của mọi người, gồm ${info.accepted} lượt AC, cùng testcase và bình luận.`,
        info.contests ? `Bài sẽ bị gỡ khỏi ${info.contests} kỳ thi. Bảng xếp hạng có thể thay đổi.` : "",
        "Không thể hoàn tác trên web."
      ].filter(Boolean).join("\n\n");
      if (!window.confirm(warning)) return;
      await deleteProblem(selected, info.id);
      setSelected(""); setForm(blank); setMessage(`Đã xóa bài ${selected}.`);
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Không xóa được bài tập"); }
    finally { setBusy(false); }
  }

  async function previewBulk() {
    if (!bulkFile) return;
    setBusy(true); setBulkError(""); setBulkMessage(""); setBulkPreview(null);
    try { setBulkPreview(await previewBulkZip(bulkFile)); }
    catch (e) { setBulkError(e instanceof Error ? e.message : "Không kiểm tra được ZIP."); }
    finally { setBusy(false); }
  }

  async function importBulk() {
    if (!bulkFile || !bulkPreview || bulkPreview.conflicts.length > 0) return;
    setBusy(true); setBulkError(""); setBulkMessage("");
    try {
      const result = await importBulkZip(bulkFile);
      setBulkMessage(`Đã nhập ${result.imported_count} bài và ${result.testcase_count} testcase.`);
      setBulkFile(null); setBulkPreview(null);
      await refresh();
    } catch (e) { setBulkError(e instanceof Error ? e.message : "Không import được ZIP."); }
    finally { setBusy(false); }
  }

  async function exportBackup() {
    setBackupBusy(true); setBackupError(""); setBackupMessage("");
    try {
      const blob = await downloadBackup();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = `online-judge-backup-${new Date().toISOString().replace(/[:.]/g, "-")}.zip`;
      link.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setBackupMessage("Đã tạo bản sao lưu ZIP và bắt đầu tải xuống.");
    } catch (e) { setBackupError(e instanceof Error ? e.message : "Không tạo được bản sao lưu."); }
    finally { setBackupBusy(false); }
  }

  if (loading) return <Loading />;
  return <>
    <PageHeading title="Quản trị bài tập" subtitle="Tạo, sửa, xóa đề và tải bộ testcase ZIP." />
    <JudgeMonitor />
    <PresenceMonitor />
    <div className="admin-grid">
      <section className="panel admin-editor-panel">
        {selected && <div className="admin-tabs"><button type="button" className={activeTab === "problem" ? "active" : ""} onClick={() => setActiveTab("problem")}>Đề bài</button><button type="button" className={activeTab === "testcases" ? "active" : ""} onClick={() => setActiveTab("testcases")}>Testcase</button></div>}
        {activeTab === "problem" && <>
        <div className="editor-heading"><div><Plus size={18} /><h2>{selected ? "Sửa bài tập" : "Thêm bài tập"}</h2></div><select className="admin-select" disabled={busy} value={selected} onChange={e => choose(e.target.value)}><option value="">Bài mới</option>{problems.map(p => <option key={p.id} value={p.slug}>{p.visibility === "private" ? "🔒 " : ""}{p.slug} — {p.title}</option>)}</select></div>
        <form className="admin-form" onSubmit={save}>
          <div className="form-two"><label>ID / slug<input required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={form.slug} onChange={e => setForm({ ...form, slug: e.target.value })} /></label><label>Tiêu đề<input required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label></div>
          <label>Cách tính điểm<select value={form.weighted_scoring ? "weighted" : "full"} onChange={e => setForm({ ...form, weighted_scoring: e.target.value === "weighted" })}>
            <option value="full">Đúng toàn bộ mới có điểm</option>
            <option value="weighted">Theo trọng số từng test (trừ kỳ thi ICPC)</option>
          </select></label>
          <label>Quyền xem bài<select value={form.visibility} onChange={e => setForm({ ...form, visibility: e.target.value as FormState["visibility"] })}><option value="public">Công khai</option><option value="private">Riêng tư — chỉ mình tôi</option><option value="group">Nhóm</option></select></label>
          {form.visibility === "group" && <label>Nhóm được xem bài<select required value={form.group_id} onChange={e => setForm({ ...form, group_id: e.target.value })}><option value="">Chọn nhóm</option>{groups.map(group => <option key={group.id} value={group.id}>{group.name}</option>)}</select>{groups.length === 0 && <small className="muted">Tạo nhóm trước trong mục Nhóm của tôi.</small>}</label>}
          <label>Đề bài (Markdown + LaTeX)<textarea rows={8} value={form.statement_md} onChange={e => setForm({ ...form, statement_md: e.target.value })} /></label>
          <div className="form-two"><label>Đầu vào<textarea rows={3} value={form.input_format} onChange={e => setForm({ ...form, input_format: e.target.value })} /></label><label>Đầu ra<textarea rows={3} value={form.output_format} onChange={e => setForm({ ...form, output_format: e.target.value })} /></label></div>
          <label>Giới hạn<textarea rows={3} value={form.constraints} onChange={e => setForm({ ...form, constraints: e.target.value })} /></label>
          <div className="form-three"><label>Thời gian (ms) · C/C++ cố định 1 s<input type="number" min="1" value={form.time_limit_ms} onChange={e => setForm({ ...form, time_limit_ms: e.target.value })} /></label><label>Memory (MB)<input type="number" min="1" value={form.memory_limit_mb} onChange={e => setForm({ ...form, memory_limit_mb: e.target.value })} /></label><label>Tổng điểm<input type="number" min="0.01" step="any" value={form.total_points} onChange={e => setForm({ ...form, total_points: e.target.value })} /></label><label>Tags<input value={form.tags} onChange={e => setForm({ ...form, tags: e.target.value })} placeholder="array, math" /></label></div>
          <label>Ví dụ (JSON)<textarea rows={5} value={form.samples} onChange={e => setForm({ ...form, samples: e.target.value })} /></label>
          {message && <div className="form-success"><Check size={16} />{message}</div>}{error && <div className="form-error">{error}</div>}
          <div className="admin-actions"><button className="primary-button" disabled={busy}><Save size={16} /> {busy ? "Đang lưu..." : "Lưu bài tập"}</button>{selected && <button type="button" className="danger-button" disabled={busy} onClick={remove}><Trash2 size={16} /> Xóa bài</button>}</div>
        </form>
        </>}
        {activeTab === "testcases" && selected && <TestcaseEditor slug={selected} onChanged={refresh} />}
      </section>
    </div>
    <section className="panel bulk-import-panel">
      <h2><Layers3 size={19} /> Import hàng loạt từ ZIP</h2>
      <p>Mỗi thư mục trong ZIP là một bài. Hệ thống kiểm tra toàn bộ nội dung và slug trùng trước khi tạo bất kỳ bài nào.</p>
      <pre className="bulk-tree">batch.zip\n├── sum-two/\n│   ├── problem.json\n│   ├── statement.md\n│   └── tests/1.in, 1.out, 2.in, 2.out\n└── graph-bfs/\n    ├── problem.json\n    ├── statement.md\n    └── tests/1.in, 1.out</pre>
      <div className="bulk-controls"><input type="file" accept=".zip,application/zip" onChange={e => { setBulkFile(e.target.files?.[0] ?? null); setBulkPreview(null); setBulkError(""); setBulkMessage(""); }} /><button className="secondary-button" disabled={!bulkFile || busy} onClick={previewBulk}>Kiểm tra và xem trước</button></div>
      {bulkFile && <small className="muted">{bulkFile.name} · {(bulkFile.size / 1024 / 1024).toFixed(2)} MB</small>}
      {bulkError && <div className="form-error">{bulkError}</div>}{bulkMessage && <div className="form-success"><Check size={16} />{bulkMessage}</div>}
      {bulkPreview && <div className="bulk-preview">
        <div className="bulk-summary">Sẵn sàng: <b>{bulkPreview.problems.length} bài</b>, <b>{bulkPreview.total_testcases} testcase</b></div>
        {bulkPreview.conflicts.length > 0 && <div className="form-error">Slug đã có trong hệ thống: {bulkPreview.conflicts.join(", ")}. Đổi slug trong ZIP rồi kiểm tra lại.</div>}
        <div className="table-scroll"><table className="problem-table bulk-table"><thead><tr><th>Slug</th><th>Tiêu đề</th><th>Testcase</th></tr></thead><tbody>{bulkPreview.problems.map(item => <tr key={item.problem.slug}><td>{item.problem.slug}</td><td>{item.problem.title}</td><td>{item.testcase_count}</td></tr>)}</tbody></table></div>
        <button className="primary-button" disabled={busy || bulkPreview.conflicts.length > 0} onClick={importBulk}>{busy ? "Đang import..." : `Import ${bulkPreview.problems.length} bài`}</button>
      </div>}
      <small className="bulk-limit">Giới hạn ZIP: 50 MB. File metadata phải là JSON UTF-8; `statement.md` là Markdown; testcase cần đánh số liên tục từ 1.</small>
    </section>
    <section className="panel backup-panel">
      <h2><Download size={19} /> Sao lưu toàn bộ</h2>
      <p>Tải snapshot SQLite nhất quán cùng toàn bộ object testcase/code theo hash trong một ZIP. Mật khẩu, secret trong <code>.env</code>, Docker image và cache judge không nằm trong bản sao lưu.</p>
      <button className="primary-button" disabled={backupBusy} onClick={exportBackup}><Download size={16} />{backupBusy ? "Đang tạo bản sao..." : "Tải bản sao lưu ZIP"}</button>
      {backupMessage && <div className="form-success"><Check size={16} />{backupMessage}</div>}{backupError && <div className="form-error">{backupError}</div>}
      <small>ZIP có `MANIFEST.json` và `RESTORE.md`. Hãy giữ `.env` tương ứng riêng ở nơi an toàn để có thể khôi phục dịch vụ.</small>
    </section>
  </>;
}

function formFromProblem(problem: Problem): FormState {
  return {
    slug: problem.slug, title: problem.title, statement_md: problem.statement_md,
    input_format: problem.input_format, output_format: problem.output_format,
    constraints: problem.constraints, time_limit_ms: String(problem.time_limit_ms),
    weighted_scoring: Boolean(problem.weighted_scoring),
    memory_limit_mb: String(problem.memory_limit_mb), total_points: String(problem.total_points),
    tags: problem.tags.join(", "), samples: JSON.stringify(problem.samples, null, 2),
    visibility: problem.visibility ?? "public", group_id: problem.group_id ? String(problem.group_id) : "",
  };
}
