import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { contestAction, contestProblems, contestsPage, getGroups, getProblems, removeContest, saveContest } from "../lib/api";
import type { Contest, ContestInput, ContestProblem, GroupSummary, Problem } from "../lib/types";
import { Pager, when } from "./ContestsPage";

const empty: ContestInput = { slug: "", title: "", description_md: "", rule: "icpc", group_id: null,
  start_at: "", end_at: "", freeze_at: null, hide_problems: false };
const local = (iso: string | null) => iso ? new Date(Date.parse(iso) + 7 * 3600000).toISOString().slice(0, 16) : "";
const fail = (e: unknown) => e instanceof Error ? e.message : "Không thể cập nhật kỳ thi.";

export default function AdminContestsPage() {
  const [data, setData] = useState<ContestInput>(empty);
  const [editing, setEditing] = useState("");
  const [problems, setProblems] = useState<ContestProblem[]>([]);
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<Problem[]>([]);
  const [page, setPage] = useState(1);
  const [list, setList] = useState<{ items: Contest[]; more: boolean }>({ items: [], more: false });
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    getGroups().then(g => { if (active) setGroups(g); }).catch(e => { if (active) setNotice(fail(e)); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    contestsPage(page).then(res => { if (active) setList(res); }).catch(e => { if (active) setNotice(fail(e)); });
    return () => { active = false; };
  }, [version, page]);
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      getProblems(search).then(items => { if (active) setResults(items); }).catch(e => { if (active) setNotice(fail(e)); });
    }, 350);
    return () => { active = false; window.clearTimeout(timer); };
  }, [search]);
  function reset() {
    setData(empty); setEditing(""); setProblems([]); setSearch("");
  }
  async function perform(task: () => Promise<string>) {
    if (busy) return;
    setBusy(true); setNotice("");
    try { setNotice(await task()); setVersion(n => n + 1); }
    catch (e) { setNotice(fail(e)); }
    finally { setBusy(false); }
  }
  async function save() {
    await saveContest(data, problems, editing || undefined);
    reset(); setPage(1);
    return "Đã lưu kỳ thi.";
  }
  return <section className="ct-shell">
    <Link to="/contests">← Danh sách kỳ thi</Link>
    <h1>{editing ? "Chỉnh sửa kỳ thi" : "Tạo kỳ thi"}</h1>
    <form onSubmit={e => { e.preventDefault(); void perform(save); }}>
      <fieldset disabled={busy} className="ct-form">
        <label>Tên kỳ thi<input required value={data.title} onChange={e => setData({ ...data, title: e.target.value })} /></label>
        <label>Mã kỳ thi<input required pattern="[a-zA-Z0-9_\-]+" value={data.slug} onChange={e => setData({ ...data, slug: e.target.value })} /></label>
        <label className="ct-wide">Mô tả Markdown<textarea rows={3} value={data.description_md} onChange={e => setData({ ...data, description_md: e.target.value })} /></label>
        <label>Thể thức<select value={data.rule} onChange={e => setData({ ...data, rule: e.target.value as Contest["rule"] })}>
          <option value="icpc">ICPC</option><option value="ioi">IOI</option></select></label>
        <label>Đối tượng<select value={data.group_id ?? ""} onChange={e => setData({ ...data, group_id: Number(e.target.value) || null })}>
          <option value="">Mọi người</option>{groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
        {(["start_at", "end_at", "freeze_at"] as const).map((key, i) => <label key={key}>
          {["Bắt đầu", "Kết thúc", "Đóng băng (tùy chọn)"][i]} · UTC+7
          <input type="datetime-local" required={i < 2} value={local(data[key])}
            onChange={e => setData({ ...data, [key]: e.target.value ? new Date(e.target.value + "+07:00").toISOString() : null })} />
        </label>)}
        <label className="ct-wide"><input type="checkbox" checked={data.hide_problems}
          onChange={e => setData({ ...data, hide_problems: e.target.checked })} /> Ẩn bài khỏi danh sách chung tới khi kỳ thi kết thúc</label>
        <label>Tìm bài tập<input type="search" placeholder="Tên hoặc mã bài" value={search} onChange={e => setSearch(e.target.value)} /></label>
        <label>Thêm bài<select value="" onChange={e => {
          const p = results.find(r => r.id === Number(e.target.value));
          if (!p) return;
          let index = 0;
          const label = () => index < 26 ? String.fromCharCode(65 + index) : "P" + (index + 1);
          while (problems.some(item => item.label === label())) index++;
          setProblems([...problems, { problem_id: p.id, title: p.title, slug: p.slug, position: problems.length, label: label() }]);
        }}><option value="">Chọn bài tập…</option>
          {results.filter(p => !problems.some(i => i.problem_id === p.id)).map(p => <option key={p.id} value={p.id}>{p.slug} · {p.title}</option>)}
        </select></label>
        {problems.map((p, i) => <div className="ct-actions ct-wide" key={p.problem_id}>
          <input required aria-label={`Nhãn bài ${p.title}`} value={p.label} onChange={e => setProblems(problems.map((row, j) => i === j ? { ...row, label: e.target.value } : row))} />
          <span>{p.title}</span><button type="button" onClick={() => setProblems(problems.filter(row => row !== p))}>Bỏ bài</button>
        </div>)}
        <div className="ct-actions ct-wide"><button className="primary-button" type="submit">Lưu kỳ thi</button>
          {editing && <button type="button" onClick={reset}>Hủy sửa</button>}</div>
      </fieldset>
    </form>
    <p role="status">{notice}</p>
    {list.items.map(c => <div key={c.id} className="ct-entry">
      <div><Link to={`/contests/${c.slug}`}>{c.title}</Link><p>{when(c.start_at)} · {c.rule.toUpperCase()}</p></div>
      <div className="ct-actions">
        <button disabled={busy} onClick={() => perform(async () => {
          const items = await contestProblems(c.slug);
          setProblems(items); setData(c); setEditing(c.slug); window.scrollTo(0, 0); return "";
        })}>Sửa</button>
        <button disabled={busy} onClick={() => {
          if (window.confirm("Chấm lại toàn bộ bài nộp của kỳ thi này?")) void perform(async () =>
            `Đã đưa ${(await contestAction(c.slug, "rejudge")).queued_count} bài vào hàng đợi.`);
        }}>Chấm lại</button>
        {c.finalized ? <strong>Đã chốt rating</strong> :
          <button disabled={busy || Date.parse(c.server_now) < Date.parse(c.end_at)} onClick={() => {
            if (window.confirm("Chốt rating theo kết quả cuối cùng? Chỉ được thực hiện một lần.")) void perform(async () => {
              const result = await contestAction(c.slug, "finalize");
              return `Đã chốt rating cho ${result.rated_count} thí sinh.`;
            });
          }}>Chốt rating</button>}
        {c.freeze_at && !c.unfrozen && <button disabled={busy} onClick={() => {
          if (window.confirm("Công bố toàn bộ kết quả kỳ thi?")) void perform(async () => {
            await contestAction(c.slug, "unfreeze"); return "Đã mở đóng băng.";
          });
        }}>Mở đóng băng</button>}
        <button disabled={busy} onClick={() => {
          if (window.confirm("Xóa kỳ thi này? Bài nộp được giữ lại dưới dạng luyện tập.")) void perform(async () => {
            await removeContest(c.slug); if (editing === c.slug) reset(); return "Đã xóa kỳ thi.";
          });
        }}>Xóa</button>
      </div>
    </div>)}
    <Pager page={page} more={list.more} change={setPage} />
  </section>;
}
