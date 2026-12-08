import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarDays, Settings, List, LockKeyhole, ChartColumn } from "lucide-react";
import { contestAction, contestsPage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Contest, ContestPhase } from "../lib/types";
import "./Contests.css";
import DirectoryPager from "../components/DirectoryPager";

const phases = { running: "Các kỳ thi đang diễn ra", upcoming: "Các kỳ thi sắp tới", ended: "Các kỳ thi đã qua" };
export const when = (value: string) => new Date(value).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", dateStyle: "short", timeStyle: "short" });

export function Pager({ page, more, change }: { page: number; more: boolean; change: (page: number) => void }) {
  return page > 1 || more ? <div className="ct-actions">
    <button disabled={page === 1} onClick={() => change(page - 1)}>Trang trước</button>
    <span>Trang {page}</span><button disabled={!more} onClick={() => change(page + 1)}>Trang sau</button>
  </div> : null;
}

export function Register({ contest, done }: { contest: Contest; done: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (contest.registered) return <strong>Đã đăng ký</strong>;
  if (Date.parse(contest.server_now) >= Date.parse(contest.end_at)) return null;
  return <div>
    <button className="primary-button" disabled={busy} onClick={async () => {
      setBusy(true);
      try { await contestAction(contest.slug, "register"); done(); }
      catch (e) { setError(e instanceof Error ? e.message : "Không thể đăng ký."); }
      finally { setBusy(false); }
    }}>Đăng ký</button>
    {error && <p className="form-error">{error}</p>}
  </div>;
}

export default function ContestsPage() {
  const { user } = useAuth();
  const [calendar, setCalendar] = useState(false);
  const [publicOnly, setPublicOnly] = useState(false);
  return <section className="problem-catalog directory">
    <div className="catalog-heading"><h1>Các kỳ thi</h1>
      <nav>
        {user?.is_admin && <Link to="/admin/contests"><Settings size={15} /> Quản lý kỳ thi</Link>}
        <label><input type="checkbox" checked={publicOnly} onChange={e => setPublicOnly(e.target.checked)} /> Ẩn các kỳ thi riêng tư</label>
        <button aria-pressed={!calendar} onClick={() => setCalendar(false)}><List size={16}/> Danh sách</button>
        <button aria-pressed={calendar} onClick={() => setCalendar(true)}><CalendarDays size={16}/> Lịch</button>
      </nav>
    </div>
    {(Object.keys(phases) as ContestPhase[]).map(phase =>
      <ContestSection key={phase + publicOnly} phase={phase} publicOnly={publicOnly} calendar={calendar} />)}
  </section>;
}

function ContestSection({ phase, publicOnly, calendar }: { phase: ContestPhase; publicOnly: boolean; calendar: boolean }) {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [data, setData] = useState<Awaited<ReturnType<typeof contestsPage>>>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setError("");
      contestsPage(page, phase, search, publicOnly).then(value => {
        if (active) setData(value);
      }).catch(e => { if (active) setError(e.message); });
    }, search ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [phase, page, search, publicOnly]);
  if (phase === "running" && !error && !data?.total) return null;
  const past = phase === "ended";
  return <section className="contest-section">
    <h2>{phases[phase]}</h2>
    {(past || (data?.total ?? 0) > 20) && <div className="directory-tools">
      <DirectoryPager page={page} total={data?.total ?? 0} change={setPage} />
      {past && <input type="search" maxLength={150} placeholder="Tìm kỳ thi..." value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} />}
    </div>}
    {error ? <p role="alert">{error}</p> : !data ? <p>Đang tải kỳ thi…</p> : !data.items.length ?
      <p><i>{past ? "Không tìm thấy kỳ thi." : "Chưa có kỳ thi được lên lịch trong tương lai."}</i></p> :
      <div className="directory-scroll"><table className="contest-list">
        <thead><tr><th>{calendar ? "Ngày thi" : "Kỳ thi"}</th><th>{calendar ? "Lịch thi" : "Thành viên"}</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{data.items.map(c => {
          const minutes = Math.round((Date.parse(c.end_at) - Date.parse(c.start_at)) / 60000);
          const path = "/contests/" + c.slug;
          const title = <Link to={path}>{c.title}</Link>;
          return <tr key={c.id}>
            {calendar ? <><td>{when(c.start_at)}</td><td>{title}<br/>Kết thúc lúc {when(c.end_at)}</td></> :
              <><td>{title}
                {c.group_id != null && <b><LockKeyhole size={13} /> {c.group_name || "Riêng tư"}</b>}
                <b className="rule">{c.rule.toUpperCase()}</b>
                {c.finalized && <b className="rated"><ChartColumn size={14} /> rated</b>}
                <div>{when(c.start_at)}{c.frozen && " · Đã đóng băng"}</div>
                <div>Thời gian làm bài: {String(Math.floor(minutes / 60)).padStart(2, "0")} giờ, {String(minutes % 60).padStart(2, "0")} phút</div>
              </td><td><Link to={path}>{c.participants ?? "—"}</Link></td></>}
            <td>{past ? <Link className="contest-open" to={path}>Xem kỳ thi</Link> :
              <Register contest={c} done={() => setData(old => old && ({ ...old, items: old.items.map(row => row.id === c.id ?
                { ...row, registered: true, participants: (row.participants ?? 0) + 1 } : row) }))} />}</td>
          </tr>;
        })}</tbody>
      </table></div>}
  </section>;
}
