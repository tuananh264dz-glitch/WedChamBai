import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ChartColumn, ChartPie, CircleHelp, Info, ListChecks, LockKeyhole, Check } from "lucide-react";
import PandaLogo from "../components/PandaLogo";
import "./ContestView.css";
import Markdown from "../components/Markdown";
import { contestBoard, contestProblems, getContest, getSubmissions } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Contest, ContestBoard, ContestProblem, Submission } from "../lib/types";
import { Pager, Register, when } from "./ContestsPage";

export default function ContestPage() {
  const { slug = "" } = useParams();
  return <ContestView slug={slug} key={slug} />;
}

function ContestView({ slug }: { slug: string }) {
  const { user } = useAuth();
  const [tab, setTab] = useState("Thông tin");
  const [contest, setContest] = useState<Contest>();
  const [time, setTime] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const start = performance.now();
    let timer = 0, sync = 0;
    getContest(slug).then(c => {
      if (!active) return;
      const base = Date.parse(c.server_now) - (start + performance.now()) / 2;
      const tick = () => setTime(base + performance.now());
      tick(); setContest(c);
      timer = window.setInterval(tick, 1000);
      if (c.freeze_at && !c.unfrozen) {
        sync = window.setInterval(async () => {
          try {
            const next = await getContest(slug);
            if (!active) return;
            setContest(old => old && { ...old, unfrozen: next.unfrozen, freeze_at: next.freeze_at });
            if (next.unfrozen) window.clearInterval(sync);
          } catch { /* Thử lại ở lần đồng bộ tiếp theo. */ }
        }, 10000);
      }
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; window.clearInterval(timer); window.clearInterval(sync); };
  }, [slug]);
  if (!contest || !user) return <p>{error || "Đang tải kỳ thi…"}</p>;
  const start = Date.parse(contest.start_at), end = Date.parse(contest.end_at);
  const before = time < start, ended = time >= end;
  const frozen = contest.freeze_at && !contest.unfrozen && time >= Date.parse(contest.freeze_at);
  const seconds = Math.max(0, Math.ceil(((before ? start : end) - time) / 1000));
  const clock = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map(n => String(n).padStart(2, "0")).join(":");
  const duration = Math.floor((end - start) / 60000);
  const tabs = [["Thông tin", Info], ["Thống kê", ChartPie], ["Bảng xếp hạng", ChartColumn], ["Bài nộp của tôi", ListChecks]] as const;
  return <section className="problem-catalog contest-view">
    <h1>{contest.title}</h1>
    <nav aria-label="Kỳ thi">
      {tabs.map(([name, Icon]) => <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}><Icon size={16} /> {name}</button>)}
      {!ended && !contest.registered && <Register contest={contest} done={() => setContest({ ...contest, registered: true })} />}
      <Link to="/contests">Về các kỳ thi</Link>
    </nav>
    <div className="contest-timing">
      <span>{contest.group_id != null && <LockKeyhole size={13} />} {contest.rule.toUpperCase()}</span>
      <div>{ended ? "Kỳ thi đã kết thúc" : (before ? "Kỳ thi bắt đầu sau " : "Kỳ thi đang diễn ra, còn lại ") + clock}</div>
      <b>{Math.floor(duration / 60)} giờ, {duration % 60} phút</b> tính từ <b>{when(contest.start_at)} +07</b>
      {frozen && <strong> · Đã đóng băng</strong>}
    </div>
    {before && !user.is_admin ? <p>Đề bài sẽ mở khi kỳ thi bắt đầu.</p> :
      tab === "Bảng xếp hạng" ? <Board slug={slug} /> :
      tab === "Bài nộp của tôi" ? <Mine slug={slug} username={user.username} /> :
      !contest.registered && !user.is_admin ? <p>Bạn chưa đăng ký kỳ thi này.</p> :
      <Problems slug={slug} ended={ended} stats={tab === "Thống kê"} />}
    {tab === "Thông tin" && <>
      <div className="panda-contest-banner"><PandaLogo size={78} /><div><b>PandaCode</b><br />{contest.title}</div><span aria-hidden="true">&lt;/&gt;</span></div>
      <Markdown>{contest.description_md}</Markdown>
    </>}
    {!before && !ended && contest.registered && tab !== "Bảng xếp hạng" &&
      <button className="contest-float" onClick={() => { setTab("Bảng xếp hạng"); window.scrollTo(0, 0); }}>
        {contest.title} · {clock}<small>Tới bảng xếp hạng</small>
      </button>}
  </section>;
}

function Problems({ slug, ended, stats }: { slug: string; ended: boolean; stats: boolean }) {
  const [items, setItems] = useState<ContestProblem[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    contestProblems(slug).then(rows => { if (active) setItems(rows); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [slug]);
  if (!items) return <p>{error || "Đang tải đề…"}</p>;
  return items.length ? <>
    <h2><CircleHelp size={26} /> {stats ? "Thống kê của tôi" : "Bài"}</h2>
    <div className="ct-scroll"><table className="exam-list">
      <thead><tr><th>#</th><th aria-label="Trạng thái"><Check size={17} /></th><th>Bài</th>
        {stats ? <><th>Lượt nộp</th><th>AC</th></> : <th>Điểm</th>}{ended && <th>Luyện tập</th>}</tr></thead>
      <tbody>{items.map(p => <tr key={p.problem_id}>
        <td>{p.label}</td><td>{p.attempts ? <LockKeyhole size={14} color={p.accepted ? "#29a643" : "#ed9800"} aria-label={p.accepted ? "Đã giải" : "Đã thử"} /> : null}</td>
        <td><Link to={`/problem/${p.slug}?contest=${slug}`}>{p.title}</Link></td>
        {stats ? <><td>{p.attempts ?? 0}</td><td>{p.accepted ?? 0}</td></> : <td>{p.total_points ?? "—"}</td>}
        {ended && <td><Link to={`/problem/${p.slug}`}>Luyện tập</Link></td>}
      </tr>)}</tbody>
    </table></div>
    <Link className="primary-button" to="/problems">Tất cả bài tập</Link>
  </> : <p>Chưa có bài tập.</p>;
}

function Mine({ slug, username }: { slug: string; username: string }) {
  const [rows, setRows] = useState<Submission[]>([]);
  const [cursor, setCursor] = useState<number>();
  const [more, setMore] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    getSubmissions(`&contest_slug=${slug}&username=${encodeURIComponent(username)}${cursor ? "&cursor=" + cursor : ""}`)
      .then(items => { if (active) { setRows(old => cursor ? [...old, ...items] : items); setMore(items.length === 100); } })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [slug, username, cursor]);
  return <>{!rows.length && <p>{error || "Bạn chưa nộp bài."}</p>}
    {rows.map(s => <div key={s.id} className="ct-entry"><Link to={`/submissions/${s.id}`}>#{s.id} · {s.problem_title}</Link>
      <b>{s.verdict} · {s.score}/{s.total_points}</b></div>)}
    {more && <button onClick={() => setCursor(rows[rows.length - 1].id)}>Xem thêm</button>}</>;
}

function Board({ slug }: { slug: string }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ContestBoard>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true, timer = 0;
    setData(undefined);
    async function refresh() {
      try {
        const next = await contestBoard(slug, page);
        if (active) { setData(next); setError(""); }
      } catch (e) { if (active) setError(e instanceof Error ? e.message : "Không tải được bảng xếp hạng."); }
      if (active) timer = window.setTimeout(refresh, 10000);
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [slug, page]);
  if (!data) return <p>{error || "Đang tải bảng xếp hạng…"}</p>;
  const icpc = data.rule === "icpc";
  return <>
    {error && <p className="form-error">{error}</p>}
    {data.frozen && <p>Đã đóng băng · Dấu ? kèm số lần nộp đang chờ công bố.</p>}
    <div className="ct-scroll"><table><thead><tr>
      <th>Hạng</th><th>Thí sinh</th><th>{icpc ? "Đã giải" : "Điểm"}</th>{icpc && <th>Phạt</th>}
      {data.problems.map(p => <th key={p.problem_id}>{p.label}</th>)}
    </tr></thead><tbody>{data.rows.map(row => <tr key={row.username}>
      <td>{row.rank}</td><td>{row.username}</td><td><b>{icpc ? row.solved : row.score}</b></td>{icpc && <td>{row.penalty}</td>}
      {data.problems.map(p => {
        const cell = row.cells[p.problem_id];
        return <td key={p.problem_id} className={cell?.minutes != null ? "ct-ac" : ""}>
          {!cell ? "—" : !icpc ? cell.score : cell.minutes != null ? `+${cell.wrong || ""} (${cell.minutes}′)` : cell.wrong ? "-" + cell.wrong : "—"}
          {cell?.pending > 0 && <strong> ?{cell.pending}</strong>}
        </td>;
      })}
    </tr>)}</tbody></table></div>
    <Pager page={page} more={data.more} change={setPage} />
  </>;
}
