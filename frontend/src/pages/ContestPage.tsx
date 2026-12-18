import { useEffect, useState } from "react";
import { VirtualPanel, ReviewPanel } from "./VirtualPanel";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ChartColumn, ChartPie, CircleHelp, Info, ListChecks, Users, Filter, LockKeyhole, Check } from "lucide-react";
import { ratingColor } from "../lib/rating";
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
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.has("virtual") ? "Thi ảo" : "Thông tin");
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
  const tabs = [["Thông tin", Info], ["Thống kê", ChartPie], ["Bảng xếp hạng", ChartColumn], ["Tham gia", Users], ["Bài nộp của tôi", ListChecks]] as const;
  const board = tab === "Bảng xếp hạng" || tab === "Tham gia";
  return <section className="problem-catalog contest-view">
    <h1>{contest.title}</h1>
    <nav aria-label="Kỳ thi">
      {tabs.map(([name, Icon]) => <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}><Icon size={16} /> {name}</button>)}
      {ended && <button aria-pressed={tab === "Thi ảo"} onClick={() => setTab("Thi ảo")}>Thi ảo</button>}
      {user.is_admin && <button aria-pressed={tab === "Rà soát"} onClick={() => setTab("Rà soát")}>Rà soát code</button>}
      {!ended && !contest.registered && <Register contest={contest} done={() => setContest({ ...contest, registered: true })} />}
      <Link to="/contests">Về các kỳ thi</Link>
    </nav>
    {!board && tab !== "Thi ảo" && <div className="contest-timing">
      <span>{contest.group_id != null && <LockKeyhole size={13} />} {contest.rule.toUpperCase()}</span>
      <div>{ended ? "Kỳ thi đã kết thúc" : (before ? "Kỳ thi bắt đầu sau " : "Kỳ thi đang diễn ra, còn lại ") + clock}</div>
      <b>{Math.floor(duration / 60)} giờ, {duration % 60} phút</b> tính từ <b>{when(contest.start_at)} +07</b>
      {frozen && <strong> · Đã đóng băng</strong>}
    </div>}
    {before && !user.is_admin ? <p>Đề bài sẽ mở khi kỳ thi bắt đầu.</p> :
      ended && tab === "Thi ảo" ? <VirtualPanel slug={slug} time={time} rule={contest.rule} minutes={duration} /> :
      user.is_admin && tab === "Rà soát" ? <ReviewPanel slug={slug} /> :
      board ? <Board key={tab} slug={slug} participants={tab === "Tham gia"} /> :
      tab === "Bài nộp của tôi" ? <Mine slug={slug} username={user.username} /> :
      !contest.registered && !user.is_admin ? <p>Bạn chưa đăng ký kỳ thi này.</p> :
      <Problems slug={slug} ended={ended} stats={tab === "Thống kê"} />}
    {tab === "Thông tin" && <>
      <div className="panda-contest-banner"><PandaLogo size={78} /><div><b>PandaCode</b><br />{contest.title}</div><span aria-hidden="true">&lt;/&gt;</span></div>
      <Markdown>{contest.description_md}</Markdown>
    </>}
    {!before && !ended && contest.registered && !board &&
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

function elapsed(seconds: number) {
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(n => String(n).padStart(2, "0")).join(":");
}

function Board({ slug, participants }: { slug: string; participants: boolean }) {
  const [filter, setFilter] = useState("");
  const [filterOpen, setFilterOpen] = useState(participants);
  const [names, setNames] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ContestBoard>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true, timer = 0;
    setData(undefined);
    async function refresh() {
      try {
        const next = await contestBoard(slug, page, filter);
        if (active) { setData(next); setError(""); }
      } catch (e) { if (active) setError(e instanceof Error ? e.message : "Không tải được bảng xếp hạng."); }
      if (active) timer = window.setTimeout(refresh, 10000);
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [slug, page, filter]);
  async function exportCsv() {
    setExporting(true);
    try {
      const lines: (string | number)[][] = [];
      for (let n = 1; ; n++) {
        const board = await contestBoard(slug, n, filter);
        const icpc = board.rule === "icpc";
        if (n === 1) lines.push(["Hạng", "Tên truy cập", icpc ? "Đã giải" : "Điểm", ...(icpc ? ["Phạt"] : []), ...board.problems.map(p => p.label), "Rating"]);
        for (const row of board.rows) {
          lines.push([row.rank, row.username, icpc ? row.solved : row.score, ...(icpc ? [row.penalty] : []),
            ...board.problems.map(p => cellText(row.cells[p.problem_id], icpc)), row.rating ?? ""]);
        }
        if (!board.more) break;
      }
      const csv = lines.map(row => row.map(value => {
        const text = String(value);
        return '"' + (/^[\s]*[=+@-]/.test(text) ? "'" : "") + text.replaceAll('"', '""') + '"';
      }).join(",")).join("\r\n");
      const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
      const a = document.createElement("a");
      a.href = url; a.download = slug + ".csv"; a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { setError("Không thể tải bảng xếp hạng."); }
    finally { setExporting(false); }
  }

  const icpc = data?.rule === "icpc";
  return <>
    <div className="board-tools">
      {!participants && <button className="primary-button" aria-expanded={filterOpen} onClick={() => {
        setFilterOpen(!filterOpen); setFilter(""); setPage(1);
      }}><Filter size={15} /> Lọc</button>}
      {filterOpen && <input type="search" aria-label="Tìm thành viên theo tên truy cập" placeholder="Xem thành viên tham gia" maxLength={120} value={filter}
        onChange={e => { setFilter(e.target.value); setPage(1); }} />}
      <label><input type="checkbox" checked={names} onChange={e => setNames(e.target.checked)} /> Hiển thị tên/tổ chức</label>
      {!participants && <button className="board-download" disabled={!data || exporting} onClick={exportCsv}>{exporting ? "Đang tải…" : "Tải bảng xếp hạng dưới dạng CSV"}</button>}
    </div>
    {error && <p className="form-error">{error}</p>}
    {!data ? !error && <p>Đang tải bảng xếp hạng…</p> : <>
      {data.frozen && <p>Đã đóng băng · Dấu ? kèm số lần nộp đang chờ công bố.</p>}
      <div className="ct-scroll"><table className="contest-board"><thead><tr>
        <th>Hạng</th><th>Tên truy cập</th><th>{icpc ? "Đã giải" : "Điểm"}</th>{icpc && <th>Phạt</th>}
        {data.problems.map(p => <th key={p.problem_id}>{p.label}{!icpc && <small>{p.total_points}</small>}</th>)}<th>Rating</th>
      </tr></thead><tbody>{data.rows.map(row => <tr key={row.username}>
        <td>{row.rank}</td><td className="board-user"><Link style={{ color: row.rating == null ? undefined : ratingColor(row.rating) }} to={"/user/" + encodeURIComponent(row.username)}>{row.username}</Link>
          {names && <small>{[row.display_name, row.organization].filter(Boolean).join(" · ")}</small>}</td>
        <td><b>{icpc ? row.solved : row.score}</b></td>{icpc && <td>{row.penalty}</td>}
        {data.problems.map(p => {
          const cell = row.cells[p.problem_id];
          const solved = cell?.seconds != null;
          return <td key={p.problem_id} className={solved ? cell.seconds === p.first_seconds ? "board-first" : "board-ac" : ""}>
            <b>{cellText(cell, icpc)}</b>{solved && <small>{elapsed(cell.seconds!)}</small>}
          </td>;
        })}
        <td><b style={{ color: row.rating == null ? undefined : ratingColor(row.rating) }}>{row.rating ?? "—"}</b></td>
      </tr>)}</tbody>
      {participants && <tfoot><tr><td colSpan={icpc ? 4 : 3}>Total AC</td>{data.problems.map(p => <td key={p.problem_id}>{p.accepted}</td>)}<td /></tr></tfoot>}
      </table></div>
      {data.rows.length === 0 && <p>{filter ? "Không tìm thấy thành viên." : "Chưa có thành viên tham gia."}</p>}
      <Pager page={page} more={data.more} change={setPage} />
    </>}
  </>;
}

function cellText(cell: ContestBoard["rows"][number]["cells"][number] | undefined, icpc: boolean) {
  if (!cell) return "";
  const score = icpc ? cell.minutes != null ? "+" + (cell.wrong || "") : cell.wrong ? "-" + cell.wrong : "" : String(cell.score);
  return [score, cell.pending ? "?" + cell.pending : ""].filter(Boolean).join(" ");
}
