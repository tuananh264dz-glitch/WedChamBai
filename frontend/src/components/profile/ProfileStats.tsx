import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getSolved } from "../../lib/api";
import { ratingColor } from "../../lib/rating";
import type { ProfileSummary, SolvedData } from "../../lib/types";
import { localDate } from "./ProfileHighlights";

const SkillRadar = lazy(() => import("./SkillRadar"));
const levels = ["Rất dễ", "Dễ", "Trung bình", "Khó", "Rất khó", "Khác"];
const difficultyNames: Record<string, string> = {
  "very easy": "Rất dễ", easy: "Dễ", medium: "Trung bình", hard: "Khó", "very hard": "Rất khó",
};
function difficulty(value: string | null) {
  const key = value?.trim().toLowerCase() ?? "";
  return levels.find(level => level.toLowerCase() === key) ??
    (Object.hasOwn(difficultyNames, key) ? difficultyNames[key] : "Khác");
}

function Pager({ page, count, change }: { page: number; count: number; change: (p: number) => void }) {
  if (count < 2) return null;
  return <div className="pf-row pf-pager">
    <button disabled={page <= 1} onClick={() => change(page - 1)}>Trước</button>
    <span>Trang {page}/{count}</span>
    <button disabled={page >= count} onClick={() => change(page + 1)}>Sau</button>
  </div>;
}

function SolvedBreakdown({ data }: { data: SolvedData }) {
  const [filter, setFilter] = useState<{ kind: "level" | "tag"; name: string }>();
  const [page, setPage] = useState(1);
  const { counts, tags, radar } = useMemo(() => {
    const counts = new Map<string, number>(), byTag = new Map<string, number>();
    for (const item of data.items) {
      const level = difficulty(item.difficulty);
      counts.set(level, (counts.get(level) ?? 0) + 1);
      for (const tag of item.tags) byTag.set(tag, (byTag.get(tag) ?? 0) + 1);
    }
    const tags = [...byTag].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "vi"));
    const radar = Object.entries(data.tag_totals).filter(([, total]) => total > 0)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "vi")).slice(0, 8)
      .map(([name, total]) => {
        const solved = byTag.get(name) ?? 0;
        return { name, total, solved, percent: 100 * solved / total };
      });
    return { counts, tags, radar };
  }, [data]);
  const rows = useMemo(() => !filter ? data.items : data.items.filter(item =>
    filter.kind === "level" ? difficulty(item.difficulty) === filter.name : item.tags.includes(filter.name)), [data, filter]);

  function bar(kind: "level" | "tag", name: string, count: number) {
    const selected = filter?.kind === kind && filter.name === name;
    return <button key={name} aria-pressed={selected} onClick={() => {
      setFilter(selected ? undefined : { kind, name }); setPage(1);
    }}>
      <span>{name}</span><progress value={count} max={data.items.length || 1} /><b>{count}</b>
    </button>;
  }

  return <>
    <div className="pf-columns">
      <section className="profile-section pf-bars"><h2>Độ khó</h2>
        {levels.map(level => bar("level", level, counts.get(level) ?? 0))}
      </section>
      <section className="profile-section pf-bars"><h2>Thuật toán</h2>
        {tags.length ? tags.map(([tag, count]) => bar("tag", tag, count)) : <p>Chưa có thẻ thuật toán.</p>}
      </section>
    </div>
    <section className="profile-section">
      <h2>Bài đã giải ({rows.length})</h2>
      {filter && <button className="pf-clear" onClick={() => { setFilter(undefined); setPage(1); }}>Bỏ lọc · {filter.name} ×</button>}
      {!rows.length && <p>Chưa có bài đã giải trong mục này.</p>}
      {rows.slice((page - 1) * 20, page * 20).map(item => <div className="pf-problem" key={item.slug}>
        <Link to={`/problems/${encodeURIComponent(item.slug)}`}>{item.title}</Link>
        <small>{difficulty(item.difficulty)} · {localDate(item.first_ac_at)}</small>
      </div>)}
      <Pager page={page} count={Math.ceil(rows.length / 20)} change={setPage} />
    </section>
    {radar.length >= 3 && <Suspense fallback={<div className="pf-skeleton" />}><SkillRadar data={radar} /></Suspense>}
  </>;
}

function ContestHistory({ history }: { history: ProfileSummary["rating_history"] }) {
  const [page, setPage] = useState(1);
  const entries = useMemo(() => [...history].reverse(), [history]);
  return <section className="profile-section"><h2>Lịch sử kỳ thi</h2>
    {!entries.length ? <p>Chưa tham gia kỳ thi nào.</p> : <div className="pf-history">
      <table><thead><tr><th>Kỳ thi</th><th>Hạng</th><th>Rating</th><th>Thay đổi</th><th>Ngày</th></tr></thead>
        <tbody>{entries.slice((page - 1) * 10, page * 10).map((row, i) => <tr key={row.contest_id ?? row.created_at + i}>
          <td>{row.contest_name}</td><td>{row.rank?.toLocaleString("vi-VN") ?? "—"}</td>
          <td><b style={{ color: ratingColor(row.rating) }}>{row.rating}</b></td>
          <td>{row.delta ? <b className={row.delta > 0 ? "pf-up" : "pf-down"}>{row.delta > 0 ? "▲" : "▼"} {Math.abs(row.delta)}</b> : row.delta ?? "—"}</td>
          <td>{localDate(row.created_at)}</td>
        </tr>)}</tbody>
      </table>
    </div>}
    <Pager page={page} count={Math.ceil(entries.length / 10)} change={setPage} />
  </section>;
}

export default function ProfileStats({ profile }: { profile: ProfileSummary }) {
  const [data, setData] = useState<SolvedData>();
  const [error, setError] = useState("");
  const pending = useRef<Promise<SolvedData> | null>(null);
  useEffect(() => {
    let active = true;
    pending.current ??= getSolved(profile.username);
    pending.current.then(result => { if (active) setData(result); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [profile.username]);
  return <>
    {data ? <SolvedBreakdown data={data} /> : error ? <p role="alert">{error}</p> :
      <div className="pf-skeleton" role="status" aria-label="Đang tải thống kê" />}
    <ContestHistory history={profile.rating_history} />
  </>;
}
