import { useEffect, useState } from "react";
import { Check, Clipboard, Play, Save, Sparkles } from "lucide-react";
import { applyGenerationRun, createGenerationRun, deleteBruteSolution, generateAiCode, getGenerationConfig, getGenerationRun, saveGenerationSolution, saveGenerator, type GenerationDraftTest } from "../lib/api";
import type { Language } from "../lib/types";

const languageLabel: Record<Language, string> = { python3: "Python 3", cpp17: "C++17", java: "Java" };
const groupLabel: Record<GenerationDraftTest["group"], string> = { small: "Nhỏ", boundary: "Biên", random: "Ngẫu nhiên", special: "Đặc biệt" };
const starterGenerator = `# Đọc JSON: seed, groups, params, problem từ stdin.\n# In JSON array: [{"group":"small","input":"...\\n"}, ...]\n# Dùng random.Random(seed) để kết quả tái lập.\nimport json, sys\nrequest = json.load(sys.stdin)\n# TODO: tạo input đúng định dạng của bài theo request["groups"]\nprint(json.dumps([]))\n`;
const initialGroups = { small: 2, boundary: 2, random: 4, special: 2 };

export default function GenerationPanel({ slug, onApplied }: { slug: string; onApplied: () => void }) {
  const [language, setLanguage] = useState<Language>("python3");
  const [referenceCode, setReferenceCode] = useState("");
  const [referenceSaved, setReferenceSaved] = useState(false);
  const [bruteLanguage, setBruteLanguage] = useState<Language>("python3");
  const [bruteCode, setBruteCode] = useState("");
  const [bruteSaved, setBruteSaved] = useState(false);
  const [generatorCode, setGeneratorCode] = useState(starterGenerator);
  const [generatorSaved, setGeneratorSaved] = useState(false);
  const [paramsText, setParamsText] = useState("{}");
  const [aiAvailable, setAiAvailable] = useState(false);
  const [maxTests, setMaxTests] = useState(30);
  const [existingTests, setExistingTests] = useState(0);
  const [seed, setSeed] = useState("1");
  const [groups, setGroups] = useState(initialGroups);
  const [runId, setRunId] = useState<number | null>(null);
  const [runStatus, setRunStatus] = useState("");
  const [draftTests, setDraftTests] = useState<GenerationDraftTest[]>([]);
  const [warning, setWarning] = useState("");
  const [prompt, setPrompt] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getGenerationConfig(slug).then(config => {
      if (!active) return;
      setAiAvailable(config.ai_available); setMaxTests(config.max_testcases); setExistingTests(config.existing_testcases);
      if (config.reference) { setReferenceCode(config.reference.code); setLanguage(config.reference.language); setReferenceSaved(true); }
      if (config.brute) { setBruteCode(config.brute.code); setBruteLanguage(config.brute.language); setBruteSaved(true); }
      if (config.generator) { setGeneratorCode(config.generator.code); setGeneratorSaved(true); setParamsText(JSON.stringify(config.generator.params, null, 2)); }
      const remaining = Math.max(0, config.max_testcases - config.existing_testcases);
      if (remaining < 10) setGroups({ small: Math.min(2, remaining), boundary: Math.min(2, Math.max(0, remaining - 2)), random: Math.max(0, remaining - 4), special: 0 });
    }).catch(e => { if (active) setError(e instanceof Error ? e.message : "Không tải được cấu hình sinh test."); });
    return () => { active = false; };
  }, [slug]);

  useEffect(() => {
    if (runId === null || !["QUEUED", "RUNNING"].includes(runStatus)) return;
    let active = true; let timer: number;
    const poll = async () => {
      try {
        const result = await getGenerationRun(slug, runId);
        if (!active) return;
        setRunStatus(result.status); setDraftTests(result.tests); setWarning(result.warning);
        if (result.error) setError(result.error);
        else if (result.status === "DRAFT") setMessage("Đã sinh xong bản nháp. Hãy kiểm tra và chọn test trước khi áp dụng.");
        if (["QUEUED", "RUNNING"].includes(result.status)) timer = window.setTimeout(poll, 1500);
      } catch (e) { if (active) setError(e instanceof Error ? e.message : "Không đọc được trạng thái lượt sinh."); }
    };
    timer = window.setTimeout(poll, 700);
    return () => { active = false; window.clearTimeout(timer); };
  }, [slug, runId, runStatus]);

  async function askAi(kind: "solution" | "generator") {
    setBusy(true); setError(""); setMessage(""); setPrompt("");
    try {
      const result = await generateAiCode(slug, kind, language);
      setPrompt(result.prompt);
      if (result.code) {
        if (kind === "solution") { setReferenceCode(result.code); setReferenceSaved(false); }
        else { setGeneratorCode(result.code); setGeneratorSaved(false); }
      }
      setMessage(result.message);
    } catch (e) { setError(e instanceof Error ? e.message : "Không tạo được mã AI."); }
    finally { setBusy(false); }
  }

  async function copyPrompt() {
    try { await navigator.clipboard.writeText(prompt); setMessage("Đã sao chép prompt."); }
    catch { setError("Không truy cập được clipboard. Hãy chọn và sao chép prompt trong ô bên dưới."); }
  }

  async function confirmReference() {
    setBusy(true); setError(""); setMessage("");
    try { await saveGenerationSolution(slug, "reference", language, referenceCode); setReferenceSaved(true); setMessage("Đã lưu lời giải mẫu bạn xác nhận. Judge sẽ chạy lời giải này để tạo output."); }
    catch (e) { setError(e instanceof Error ? e.message : "Không lưu được lời giải mẫu."); }
    finally { setBusy(false); }
  }

  async function saveBrute() {
    if (!bruteCode.trim()) { setBusy(true); setError(""); try { await deleteBruteSolution(slug); setBruteSaved(false); setMessage("Đã bỏ brute-force tùy chọn."); } catch (e) { setError(e instanceof Error ? e.message : "Không bỏ được brute-force."); } finally { setBusy(false); } return; }
    setBusy(true); setError("");
    try { await saveGenerationSolution(slug, "brute", bruteLanguage, bruteCode); setBruteSaved(true); setMessage("Đã lưu brute-force. Judge sẽ đối chiếu trên nhóm test nhỏ."); }
    catch (e) { setError(e instanceof Error ? e.message : "Không lưu được brute-force."); }
    finally { setBusy(false); }
  }

  async function saveGeneratorCode() {
    setBusy(true); setError(""); setMessage("");
    try { const params = JSON.parse(paramsText || "{}"); if (!params || Array.isArray(params) || typeof params !== "object") throw new Error("Tham số phải là JSON object."); await saveGenerator(slug, generatorCode, params); setGeneratorSaved(true); setMessage("Đã lưu generator Python."); }
    catch (e) { setError(e instanceof Error ? e.message : "Không lưu được generator."); }
    finally { setBusy(false); }
  }

  async function startGeneration() {
    setBusy(true); setError(""); setMessage(""); setDraftTests([]); setWarning("");
    try { const run = await createGenerationRun(slug, Number(seed), groups); setRunId(run.id); setRunStatus(run.status); }
    catch (e) { setError(e instanceof Error ? e.message : "Không đưa được job sinh test vào hàng đợi."); }
    finally { setBusy(false); }
  }

  async function applyDraft() {
    if (runId === null) return;
    const selected = draftTests.filter(test => test.keep);
    setBusy(true); setError(""); setMessage("");
    try { const result = await applyGenerationRun(slug, runId, selected); setRunStatus("APPLIED"); setMessage(`Đã áp dụng ${result.applied_count} testcase. Nguồn được đánh dấu tự sinh, cần kiểm tra.`); setExistingTests(result.testcase_count); onApplied(); }
    catch (e) { setError(e instanceof Error ? e.message : "Không áp dụng được testcase."); }
    finally { setBusy(false); }
  }

  const changeDraft = (index: number, patch: Partial<GenerationDraftTest>) => setDraftTests(current => current.map((test, i) => i === index ? { ...test, ...patch } : test));
  const total = Object.values(groups).reduce((sum, count) => sum + count, 0);
  const remaining = Math.max(0, maxTests - existingTests);

  return <section className="panel generation-panel">
    <div className="generation-title"><Sparkles size={18} /><h3>Tự sinh testcase</h3><span className="generation-limit">Tối đa {maxTests} test/bài</span></div>
    <p className="generation-note">Output luôn do lời giải mẫu chạy trong sandbox sinh ra; AI không tự đoán output. Test sinh ra chỉ là bản nháp đến khi bạn áp dụng.</p>
    <div className="generation-code-grid">
      <div className="generation-code-card">
        <div className="generation-card-heading"><b>1. Lời giải mẫu</b><label>Ngôn ngữ<select value={language} onChange={e => { setLanguage(e.target.value as Language); setReferenceSaved(false); }}>{Object.entries(languageLabel).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label></div>
        <textarea className="generation-code" rows={11} value={referenceCode} onChange={e => { setReferenceCode(e.target.value); setReferenceSaved(false); }} spellCheck={false} />
        <div className="generation-actions"><button className="secondary-button" disabled={busy} onClick={() => void askAi("solution")}><Sparkles size={14} /> AI viết lời giải mẫu</button><button className="primary-button" disabled={busy || !referenceCode.trim()} onClick={() => void confirmReference()}><Check size={14} />{referenceSaved ? "Đã xác nhận" : "Tôi xác nhận lời giải này"}</button></div>
        <small>{referenceSaved ? "Lời giải đã lưu; mọi output sẽ được tính bằng chương trình này trong sandbox." : "Dán hoặc sửa code rồi xác nhận trước khi dùng."}</small>
      </div>
      <div className="generation-code-card">
        <div className="generation-card-heading"><b>2. Generator Python</b><span>{generatorSaved ? "Đã lưu" : "Chưa lưu"}</span></div>
        <textarea className="generation-code" rows={11} value={generatorCode} onChange={e => { setGeneratorCode(e.target.value); setGeneratorSaved(false); }} spellCheck={false} />
        <label className="generation-params">Tham số generator (JSON)<textarea rows={3} value={paramsText} onChange={e => setParamsText(e.target.value)} /></label>
        <div className="generation-actions"><button className="secondary-button" disabled={busy} onClick={() => void askAi("generator")}><Sparkles size={14} /> AI viết generator từ đề bài</button><button className="primary-button" disabled={busy || !generatorCode.trim()} onClick={() => void saveGeneratorCode()}><Save size={14} /> Lưu generator</button></div>
        <small>Generator đọc JSON từ stdin gồm seed, groups, params, problem; in JSON array chứa group và input. Chỉ sinh input, không sinh output.</small>
      </div>
    </div>
    {!aiAvailable && <div className="generation-offline">Chưa cấu hình Claude API. Vẫn dùng được: bấm nút AI để lấy prompt, sao chép sang chatbot rồi dán code trở lại ô tương ứng.</div>}
    {prompt && <div className="generation-prompt"><div><b>Prompt để dùng với chatbot</b><button className="secondary-button" onClick={() => void copyPrompt()}><Clipboard size={14} /> Copy prompt</button></div><textarea rows={7} value={prompt} readOnly /></div>}
    <details className="generation-brute"><summary>Tuỳ chọn: lời giải brute-force đối chiếu test nhỏ</summary>
      <div className="generation-card-heading"><label>Ngôn ngữ<select value={bruteLanguage} onChange={e => { setBruteLanguage(e.target.value as Language); setBruteSaved(false); }}>{Object.entries(languageLabel).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label><button className="secondary-button" onClick={() => void saveBrute()} disabled={busy}>{bruteSaved ? "Đã lưu brute-force" : "Lưu brute-force"}</button></div>
      <textarea className="generation-code" rows={7} value={bruteCode} onChange={e => { setBruteCode(e.target.value); setBruteSaved(false); }} placeholder="Dán lời giải chậm nhưng đơn giản để đối chiếu nhóm test nhỏ." spellCheck={false} />
    </details>
    <div className="generation-run-config"><label>Seed<input type="number" min="0" value={seed} onChange={e => setSeed(e.target.value)} /></label>{(Object.keys(groupLabel) as GenerationDraftTest["group"][]).map(group => <label key={group}>{groupLabel[group]}<input type="number" min="0" max={remaining} value={groups[group]} onChange={e => setGroups({ ...groups, [group]: Number(e.target.value) })} /></label>)}<span>Còn {remaining} chỗ · đã chọn {total}</span><button className="primary-button" disabled={busy || !referenceSaved || !generatorSaved || !remaining || total < 1 || total > remaining} onClick={() => void startGeneration()}><Play size={15} /> Sinh nháp trong judge</button></div>
    {runStatus && <div className="generation-status">Trạng thái: <b>{({ QUEUED: "Đang chờ judge", RUNNING: "Đang chạy sandbox", DRAFT: "Bản nháp cần kiểm tra", APPLIED: "Đã áp dụng", FAILED: "Sinh thất bại" } as Record<string,string>)[runStatus] ?? runStatus}</b></div>}
    {warning && <div className="generation-warning">{warning}</div>}
    {draftTests.length > 0 && <div className="generation-draft"><h4>Bản nháp · tự sinh, cần kiểm tra</h4>{draftTests.map((test,index) => <article className="generation-draft-test" key={index}>
      <div className="generation-draft-heading"><label><input type="checkbox" checked={test.keep} onChange={e => changeDraft(index,{keep:e.target.checked})} /> Giữ test {index+1}</label><span>{groupLabel[test.group]}</span></div>
      <div className="generation-draft-fields"><label>Input<textarea rows={4} value={test.input} onChange={e => changeDraft(index,{input:e.target.value})} /></label><label>Output từ lời giải mẫu<textarea rows={4} value={test.output} onChange={e => changeDraft(index,{output:e.target.value})} /></label></div>
    </article>)}<button className="primary-button" disabled={busy || draftTests.filter(test=>test.keep).length===0 || runStatus==="APPLIED"} onClick={() => void applyDraft()}><Check size={15} /> Áp dụng {draftTests.filter(test=>test.keep).length} test đã chọn</button></div>}
    {message && <div className="form-success">{message}</div>}{error && <div className="form-error">{error}</div>}
  </section>;
}
