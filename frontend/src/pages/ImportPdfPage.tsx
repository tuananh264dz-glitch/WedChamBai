import { useState, type ChangeEvent } from "react";
import { Check, Clipboard, FileText, FileUp, Plus, LoaderCircle, Sparkles, Trash2 } from "lucide-react";
import { strToU8, zipSync } from "fflate";
import PageHeading from "../components/PageHeading";
import Markdown from "../components/Markdown";
import { createProblem, extractPdf, generateTestSuggestions, importPdfWithClaude, validatePdfDrafts } from "../lib/api";
import type { GeneratedTests, PdfDraftsResponse, PdfExtraction, DraftTest } from "../lib/types";
import "./ImportPdfPage.css";

type ImportedProblem = PdfDraftsResponse["drafts"][number];
type Draft = ImportedProblem & { samplesText: string; saved: boolean; generated?: GeneratedTests };

function toDraft(problem: ImportedProblem): Draft {
  return { ...problem, testcases: problem.testcases ?? [], samplesText: JSON.stringify(problem.samples, null, 2), saved: false };
}

export default function ImportPdfPage() {
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<PdfExtraction | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [jsonText, setJsonText] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  function setPdf(event: ChangeEvent<HTMLInputElement>) {
    const next = event.target.files?.[0] ?? null;
    setFile(next); setExtraction(null); setError(""); setNotice("");
  }

  async function extract() {
    if (!file) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await extractPdf(file);
      setExtraction(result);
      setNotice(`Đã đọc ${result.page_count} trang từ ${result.filename}.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Không trích xuất được PDF."); }
    finally { setBusy(false); }
  }

  async function askClaude() {
    if (!file) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await importPdfWithClaude(file);
      addDrafts(result);
      setNotice(`Claude (${result.model}) đã tạo ${result.drafts.length} bản nháp. Hãy kiểm tra nội dung trước khi lưu.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Không import được bằng Claude."); }
    finally { setBusy(false); }
  }

  function addDrafts(result: PdfDraftsResponse) {
    setDrafts(current => [...current, ...result.drafts.map(toDraft)]);
  }

  async function validateJson() {
    setBusy(true); setError(""); setNotice("");
    try {
      const parsed: unknown = JSON.parse(jsonText);
      const candidates = Array.isArray(parsed) ? parsed : parsed && typeof parsed === "object"
        ? ((parsed as { problems?: unknown; drafts?: unknown }).problems ?? (parsed as { drafts?: unknown }).drafts)
        : undefined;
      if (!Array.isArray(candidates)) throw new Error("JSON cần là một mảng, hoặc object có thuộc tính problems/drafts là mảng.");
      const result = await validatePdfDrafts(candidates);
      addDrafts(result);
      setNotice(`JSON hợp lệ: đã nạp ${result.drafts.length} bản nháp để xem trước.`);
    } catch (e) { setError(e instanceof Error ? e.message : "JSON không hợp lệ."); }
    finally { setBusy(false); }
  }

  async function copyPrompt() {
    if (!extraction) return;
    try {
      await navigator.clipboard.writeText(extraction.prompt);
      setCopied(true); window.setTimeout(() => setCopied(false), 1800);
    } catch { setError("Trình duyệt không cho phép copy tự động. Hãy chọn và copy nội dung prompt bên dưới."); }
  }

  function updateDraft(index: number, patch: Partial<Draft>) {
    setDrafts(current => current.map((draft, i) => i === index ? {
      ...draft, ...patch,
      ...(Object.keys(patch).some(key => key !== "generated" && key !== "saved" && key !== "testcases") ? { generated: undefined } : {}),
    } : draft));
  }

  function editTest(index: number, position: number, patch: Partial<DraftTest>) {
    const testcases = drafts[index].testcases.map((test, i) => i === position ? { ...test, ...patch } : test);
    updateDraft(index, { testcases });
  }

  async function saveDraft(index: number) {
    const draft = drafts[index];
    if (!draft || draft.saved) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const samples = JSON.parse(draft.samplesText || "[]");
      const empty = draft.testcases.findIndex(test => !test.input.trim() && !test.output.trim());
      if (empty >= 0) throw new Error(`Test ${empty + 1} đang trống. Hãy nhập dữ liệu hoặc xóa test này.`);
      if (!Array.isArray(samples)) throw new Error("Ví dụ phải là một mảng JSON.");
      const { samplesText: _samplesText, saved: _saved, generated: _generated, ...payload } = draft;
      const result = await createProblem({ ...payload, samples });
      updateDraft(index, { saved: true });
      setNotice(`Đã lưu bài “${draft.title}” với ${result.testcase_count} test.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Không lưu được bài tập."); }
    finally { setBusy(false); }
  }

  async function generateTests(index: number) {
    const draft = drafts[index];
    if (!draft) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const { samplesText: _samplesText, saved: _saved, generated: _generated, testcases: _tests, ...problem } = draft;
      const result = await generateTestSuggestions(problem, 5);
      updateDraft(index, { generated: result });
      setNotice(`Đã sinh gợi ý test bằng ${result.model}. Tất cả đều chưa được kiểm chứng.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Không sinh được gợi ý test."); }
    finally { setBusy(false); }
  }

  function downloadGeneratedZip(generated: GeneratedTests) {
    const files: Record<string, Uint8Array> = {
      "AI-GENERATED-UNVERIFIED.txt": strToU8("Các testcase này do AI sinh và chưa được kiểm chứng. Hãy chạy generator/lời giải tham chiếu và tự xác nhận trước khi dùng để chấm.\n"),
    };
    generated.testcases.forEach((test, i) => {
      files[`${i + 1}.in`] = strToU8(test.input);
      files[`${i + 1}.out`] = strToU8(test.output);
    });
    const blob = new Blob([zipSync(files)], { type: "application/zip" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob); link.download = "ai-generated-tests-unverified.zip"; link.click();
    URL.revokeObjectURL(link.href);
  }

  function downloadCode(filename: string, code: string) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([code], { type: "text/x-python" }));
    link.download = filename; link.click(); URL.revokeObjectURL(link.href);
  }

  return <>
    <PageHeading title="Import đề từ PDF" subtitle="Tải PDF, xem nội dung trích xuất và kiểm tra từng bản nháp trước khi lưu." />
    <div className="pdf-import-layout">
      <section className="panel pdf-upload-panel">
        <h2><FileUp size={19} /> Tài liệu nguồn</h2>
        <p>Hỗ trợ PDF tối đa 15 MB và 50 trang. PDF scan có thể dùng Claude để đọc trực tiếp nội dung hình ảnh.</p>
        <div className="pdf-upload-controls"><input type="file" accept="application/pdf,.pdf" onChange={setPdf} /><button className="primary-button" disabled={!file || busy} onClick={extract}>{busy ? <LoaderCircle className="spin" size={16} /> : <FileText size={16} />} Trích xuất văn bản</button><button className="primary-button ai-button" disabled={!file || busy} onClick={askClaude}>{busy ? <LoaderCircle className="spin" size={16} /> : <Sparkles size={16} />} Phân tích bằng Claude</button></div>
        {file && <div className="muted file-picked">Đã chọn: {file.name} · {(file.size / 1024 / 1024).toFixed(2)} MB</div>}
        {extraction && <>
          {extraction.likely_scanned && <div className="scan-note">PDF này có vẻ là bản scan hoặc không có lớp văn bản. Trích xuất thủ công có thể trống; nút Claude gửi PDF gốc để đọc nội dung trang.</div>}
          <label className="field-label">Văn bản trích xuất<textarea className="extracted-text" rows={12} readOnly value={extraction.extracted_text} placeholder="Không tìm thấy văn bản có thể chọn trong PDF." /></label>
          <div className="prompt-controls"><h3>Chế độ không cần API key</h3><p>Copy prompt, dán vào chatbot bạn đang dùng, rồi dán JSON trả về vào ô phía dưới. Prompt yêu cầu không bịa ví dụ hay dữ kiện thiếu.</p><button className="secondary-button" onClick={copyPrompt}><Clipboard size={16} /> {copied ? "Đã copy" : "Copy prompt"}</button></div>
          <label className="field-label">Prompt để gửi chatbot<textarea className="prompt-box" rows={7} readOnly value={extraction.prompt} /></label>
        </>}
      </section>
      <aside className="panel pdf-json-panel">
        <h2><FileText size={19} /> Dán JSON từ chatbot</h2>
        <p>Chấp nhận mảng bài tập, hoặc object dạng <code>{'{"problems":[...]}'}</code>. Mỗi bài có thể kèm test ẩn theo mẫu <code>{'"testcases": [{"input":"24","output":"75.20"}]'}</code>.</p>
        <textarea className="json-input" rows={19} value={jsonText} onChange={e => setJsonText(e.target.value)} placeholder={'{\n  "problems": [\n    { "title": "...", "statement_md": "..." }\n  ]\n}'} />
        <button className="primary-button" disabled={!jsonText.trim() || busy} onClick={validateJson}>Kiểm tra JSON và xem trước</button>
      </aside>
    </div>

    {notice && <div className="form-success import-message"><Check size={17} />{notice}</div>}
    {error && <div className="form-error import-message">{error}</div>}

    {drafts.length > 0 && <section className="pdf-drafts-section">
      <PageHeading title={`Bản xem trước (${drafts.length})`} subtitle="Sửa lại thông tin đã nhận diện. Chỉ lưu sau khi bạn đã kiểm tra nội dung." />
      <div className="pdf-drafts-list">{drafts.map((draft, index) => <article className="panel pdf-draft-card" key={`${draft.slug}-${index}`}>
        <header><div><span className="draft-number">Bài {index + 1}</span><h2>{draft.title || "Bài chưa có tiêu đề"}</h2></div><div className="draft-actions">{draft.saved ? <span className="form-success"><Check size={15} /> Đã lưu</span> : <><button className="primary-button" disabled={busy || !draft.title.trim() || !draft.statement_md.trim()} onClick={() => saveDraft(index)}><Check size={16} /> Lưu bài này</button><button className="danger-button" disabled={busy} title="Bỏ bản nháp" onClick={() => setDrafts(current => current.filter((_, i) => i !== index))}><Trash2 size={16} /></button></>}</div></header>
        <fieldset disabled={busy || draft.saved} className="admin-form pdf-draft-form">
          <div className="form-two"><label>Slug<input value={draft.slug} onChange={e => updateDraft(index, { slug: e.target.value })} /></label><label>Tiêu đề<input value={draft.title} onChange={e => updateDraft(index, { title: e.target.value })} /></label></div>
          <label>Đề bài<textarea rows={9} value={draft.statement_md} onChange={e => updateDraft(index, { statement_md: e.target.value })} /></label>
          <div className="form-two"><label>Đầu vào<textarea rows={4} value={draft.input_format} onChange={e => updateDraft(index, { input_format: e.target.value })} /></label><label>Đầu ra<textarea rows={4} value={draft.output_format} onChange={e => updateDraft(index, { output_format: e.target.value })} /></label></div>
          <label>Giới hạn<textarea rows={3} value={draft.constraints} onChange={e => updateDraft(index, { constraints: e.target.value })} /></label>
          <div className="form-three"><label>Thời gian (ms) · C/C++ cố định 1 s<input type="number" min="1" value={draft.time_limit_ms} onChange={e => updateDraft(index, { time_limit_ms: Number(e.target.value) })} /></label><label>Bộ nhớ (MB)<input type="number" min="1" value={draft.memory_limit_mb} onChange={e => updateDraft(index, { memory_limit_mb: Number(e.target.value) })} /></label><label>Độ khó<input value={draft.difficulty ?? ""} onChange={e => updateDraft(index, { difficulty: e.target.value || null })} /></label></div>
          <label>Tags, phân cách bằng dấu phẩy<input value={draft.tags.join(", ")} onChange={e => updateDraft(index, { tags: e.target.value.split(",").map(tag => tag.trim()).filter(Boolean) })} /></label>
          <label>Ví dụ (JSON)<textarea rows={6} value={draft.samplesText} onChange={e => updateDraft(index, { samplesText: e.target.value })} /></label>
          <details><summary>Xem trước nội dung đề</summary><div className="markdown-preview"><Markdown>{draft.statement_md}</Markdown></div></details>
          <section className="draft-tests">
            <div className="draft-test-heading"><strong>Test chấm ẩn ({draft.testcases.length})</strong>
              {!draft.saved && <button type="button" className="secondary-button" onClick={() =>
                updateDraft(index, { testcases: [...draft.testcases, { input: "", output: "" }] })}>
                <Plus size={16} /> Thêm test
              </button>}
            </div>
            {!draft.testcases.length && <small className="muted">Chưa có test để chấm. Bạn có thể thêm tại đây hoặc tải ZIP trong Quản trị sau khi lưu.</small>}
            {draft.testcases.map((test, i) => <div className="draft-test" key={i}>
              <div className="draft-test-heading"><b>Test {i + 1}</b>
                {!draft.saved && <button type="button" className="danger-button" aria-label={`Xóa test ${i + 1}`}
                  onClick={() => updateDraft(index, { testcases: draft.testcases.filter((_, j) => i !== j) })}>
                  <Trash2 size={15} /> Xóa
                </button>}
              </div>
              <div className="form-two">
                <label>Input<textarea rows={4} spellCheck={false} value={test.input}
                  onChange={e => editTest(index, i, { input: e.target.value })} /></label>
                <label>Output mong đợi<textarea rows={4} spellCheck={false} value={test.output}
                  onChange={e => editTest(index, i, { output: e.target.value })} /></label>
              </div>
            </div>)}
            {!!draft.testcases.length && !draft.saved && <div className="generated-test-actions">
              <button type="button" className="secondary-button" onClick={() =>
                updateDraft(index, { testcases: [...draft.testcases, { input: "", output: "" }] })}><Plus size={16} /> Thêm test</button>
              <button type="button" className="primary-button" disabled={!draft.title.trim() || !draft.statement_md.trim()}
                onClick={() => saveDraft(index)}><Check size={16} /> Lưu bài và {draft.testcases.length} test</button>
            </div>}
          </section>
        </fieldset>
        <div className="pdf-generated">
          {!draft.generated && <div className="generated-test-action"><div><b>Không có testcase trong PDF?</b><p>Nếu đã cấu hình Claude, có thể sinh lời giải tham chiếu Python, generator và vài cặp test gợi ý. Các file do AI sinh không được chạy tự động.</p></div><button className="secondary-button" disabled={busy} onClick={() => generateTests(index)}><Sparkles size={16} /> Sinh gợi ý test</button></div>}
          {draft.generated && <div className="generated-tests-panel"><div className="scan-note"><b>AI GENERATED · CHƯA KIỂM CHỨNG.</b> {draft.generated.warning} Hãy chạy generator, so sánh bằng lời giải tham chiếu và kiểm tra từng cặp trước khi tải lên hệ thống chấm.</div><div className="generated-test-actions"><button className="primary-button" onClick={() => downloadGeneratedZip(draft.generated!)}>Tải ZIP testcase gợi ý ({draft.generated.testcases.length})</button><button className="secondary-button" onClick={() => downloadCode(`${draft.slug}-generator.py`, draft.generated!.generator_python)}>Tải generator.py</button><button className="secondary-button" onClick={() => downloadCode(`${draft.slug}-solution.py`, draft.generated!.solution_python)}>Tải solution.py</button></div><details><summary>Xem generator và lời giải tham chiếu</summary><label>Generator Python<textarea rows={12} readOnly value={draft.generated.generator_python} /></label><label>Lời giải tham chiếu Python<textarea rows={12} readOnly value={draft.generated.solution_python} /></label></details></div>}
        </div>
      </article>)}</div>
    </section>}
  </>;
}
