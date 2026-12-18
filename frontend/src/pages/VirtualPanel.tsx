import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { contestProblems, reviewCode, startVirtual, virtualBoard } from "../lib/api";
import type { ContestProblem } from "../lib/types";
import { useAuth } from "../lib/auth";

function duration(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map(n => String(n).padStart(2, "0")).join(":");
}

export function VirtualClock({ slug, onActive }: { slug: string; onActive?: (active: boolean) => void }) {
  const [left, setLeft] = useState<number>();
  useEffect(() => {
    onActive?.(false);
    let active = true, timer = 0;
    virtualBoard(slug).then(data => {
      if (!active) return;
      const deadline = performance.now() + (data.end_at ? Date.parse(data.end_at) - Date.parse(data.server_now) : 0);
      const tick = () => {
        const remaining = deadline - performance.now();
        setLeft(remaining);
        onActive?.(remaining > 0);
      };
      tick();
      timer = window.setInterval(tick, 1000);
    }).catch(() => { if (active) setLeft(Number.NaN); });
    return () => { active = false; window.clearInterval(timer); };
  }, [slug, onActive]);
  return <div className="virtual-clock"><Link to={"/contests/" + encodeURIComponent(slug) + "?virtual=1"}>← Thi ảo · {slug}</Link>
    <b>{left == null ? "Đang đồng bộ giờ…" : Number.isNaN(left) ? "Không đồng bộ được giờ. Hãy tải lại trang." : left > 0 ? duration(left) : "Không còn lượt đang chạy"}</b></div>;
}

export function VirtualPanel({ slug, time, rule, minutes }: { slug: string; time: number; rule: string; minutes: number }) {
  const { user } = useAuth();
  const [data, setData] = useState<Awaited<ReturnType<typeof virtualBoard>>>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true, timer = 0;
    async function load() {
      try {
        const result = await virtualBoard(slug);
        if (!active) return;
        setData(result); setError("");
        if (result.end_at) timer = window.setTimeout(load, 10000);
      } catch (e) { if (active) setError((e as Error).message); }
    }
    void load();
    return () => { active = false; window.clearTimeout(timer); };
  }, [slug, refresh]);
  async function start() {
    setBusy(true);
    try { await startVirtual(slug); setRefresh(n => n + 1); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  const left = data?.end_at ? Date.parse(data.end_at) - time : 0;
  return <section className="virtual-panel">
    <h2>Thi ảo · {rule.toUpperCase()}</h2>
    <p>Mỗi tài khoản có một lượt {minutes} phút. Đồng hồ vẫn chạy khi đóng trang. Bài nộp tính vào luyện tập, không thay đổi rating hay bảng thi chính thức.</p>
    {error && <p className="form-error" role="alert">{error}</p>}
    {data && (!data.end_at ? <button className="primary-button" disabled={busy} onClick={start}>Bắt đầu tính giờ</button> : <>
      <div className="virtual-clock"><b>{left > 0 ? "Còn " + duration(left) : "Đã hết giờ"}</b><button className="secondary-button" onClick={() => setRefresh(n => n + 1)}>Cập nhật</button></div>
      {data.tasks.map(t => {
        const last = data.entries.find(r => r.problem_id === t.id);
        return <div className="virtual-task" key={t.id}>
          <b>{t.label}</b><span>{t.title}</span>
          {last && <Link to={"/submissions/" + last.id}>{last.verdict} · {last.score} điểm</Link>}
          {left > 0 && <Link to={"/problem/" + encodeURIComponent(t.slug) + "/submit?virtual=" + encodeURIComponent(slug)}>Làm bài</Link>}
        </div>;
      })}
      <h2>Xếp hạng thi ảo</h2>
      <div className="ct-scroll"><table className="virtual-board"><thead><tr><th>Hạng</th><th>Thành viên</th><th>Đã giải</th><th>{rule === "icpc" ? "Phạt (phút)" : "Điểm"}</th></tr></thead>
        <tbody>{data.rows.map(r => <tr key={r.username} className={r.username === user?.username ? "virtual-self" : ""}>
          <td>{r.rank}</td><td>{r.username}</td><td>{r.solved}</td><td>{rule === "icpc" ? r.penalty : r.score}</td>
        </tr>)}</tbody></table></div>
      <small>50 vị trí đầu và thứ hạng của bạn · Cập nhật mỗi 10 giây</small>
      <details><summary>Bài nộp thi ảo gần nhất</summary>{data.entries.map(r => <p key={r.id}><Link to={"/submissions/" + r.id}>#{r.id} · {data.tasks.find(t => t.id === r.problem_id)?.title} · {r.verdict} · {r.score} điểm</Link></p>)}</details>
    </>)}
  </section>;
}

export function ReviewPanel({ slug }: { slug: string }) {
  const [tasks, setTasks] = useState<ContestProblem[]>([]);
  const [data, setData] = useState<Awaited<ReturnType<typeof reviewCode>>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { void contestProblems(slug).then(setTasks).catch(e => setError(e.message)); }, [slug]);
  async function scan(id: number) {
    setData(undefined); setError("");
    if (!id) return;
    setBusy(true);
    try { setData(await reviewCode(slug, id)); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="virtual-panel">
    <h2>Rà soát tương đồng</h2>
    <p>Chọn một đề để so sánh bài AC chính thức mới nhất của mỗi thí sinh cùng ngôn ngữ. Tỷ lệ cao có thể do code mẫu hoặc thuật toán giống nhau. Hãy đọc cả hai lời giải trước khi kết luận.</p>
    <select aria-label="Bài cần rà soát" disabled={busy} onChange={e => scan(Number(e.target.value))}>
      <option value="">Chọn bài thi</option>{tasks.map(t => <option key={t.problem_id} value={t.problem_id}>{t.label} · {t.title}</option>)}
    </select>
    {busy && <p>Đang so sánh…</p>}
    {error && <p role="alert">{error}</p>}
    {data && <><p>{data.compared} bài đủ độ dài · {data.matches} cặp từ 65% · Hiển thị tối đa 30 cặp</p>
      <small>{data.limited && "Chỉ lấy 100 bài mới nhất. "}Đối chiếu tối đa 4.000 token đầu, bỏ qua bài dưới 40 token. Không tự động trừ điểm.</small>
      {data.pairs.map(r => <div className="virtual-task" key={r.a + "-" + r.b}>
        <b>{r.percent}%</b><span>{r.left} và {r.right} · {r.language}</span>
        <Link to={"/compare?a=" + r.a + "&b=" + r.b}>Đối chiếu code</Link>
      </div>)}</>}
  </section>;
}
