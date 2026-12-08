import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Trophy } from "lucide-react";
import { getGroups, getRanking } from "../lib/api";
import { ratingColor } from "../lib/rating";
import type { GroupSummary, RankingPageData, RankingRow, RankingScope } from "../lib/types";
import "./RankingPage.css";

const tabs = { rating: "Rating", points: "Tổng điểm", month: "Tháng", week: "Tuần" };
const format = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });

function Row({ row, mine }: { row: RankingRow; mine: boolean }) {
  return <tr className={mine ? "ranking-me" : undefined}>
    <td>#{row.rank}</td>
    <td><Link to={`/user/${encodeURIComponent(row.username)}`} className="ranking-name">
      {row.avatar_url ? <img alt="" src={row.avatar_url} loading="lazy" /> :
        <span className="ranking-initial">{row.display_name.slice(0, 1).toUpperCase()}</span>}
      <span><b style={{ color: row.rating == null ? undefined : ratingColor(row.rating) }}>{row.username}</b>
        {row.display_name !== row.username && <small>{row.display_name}</small>}</span>
      {mine && <small>Bạn</small>}
    </Link></td>
    <td>{format.format(row.value)}</td>
  </tr>;
}

export default function RankingPage() {
  const [scope, setScope] = useState<RankingScope>("rating");
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [group, setGroup] = useState<number>();
  const [page, setPage] = useState(1);
  const [data, setData] = useState<RankingPageData>();
  const [error, setError] = useState("");
  const [groupError, setGroupError] = useState("");
  useEffect(() => {
    let active = true;
    getGroups().then(items => { if (active) setGroups(items.filter(g => g.role != null)); })
      .catch(() => { if (active) setGroupError("Không tải được nhóm của bạn."); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    setData(undefined); setError("");
    getRanking(scope, page, group).then(rows => { if (active) setData(rows); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [scope, page, group]);

  const me = data?.me;
  const outside = me && !data?.items.some(item => item.username === me.username);
  return <section className="ranking-page">
    <header><h1><Trophy size={24} /> Bảng xếp hạng</h1>
      <label>Nhóm <select value={group ?? ""} onChange={e => { setGroup(Number(e.target.value) || undefined); setPage(1); }}>
        <option value="">Tất cả thành viên</option>
        {groups.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
      </select></label>
    </header>
    <div className="ranking-tabs">{(Object.keys(tabs) as RankingScope[]).map(key =>
      <button key={key} aria-pressed={key === scope} onClick={() => { setScope(key); setPage(1); }}>{tabs[key]}</button>)}</div>
    {groupError && <p role="alert">{groupError}</p>}
    {!data ? <p role="status">{error || "Đang tải bảng xếp hạng…"}</p> :
      !data.total ? <p>{scope === "rating" ? "Chưa có thí sinh được tính rating." : "Chưa có dữ liệu."}</p> : <>
        <table><thead><tr><th>Hạng</th><th>Thành viên</th><th>{scope === "rating" ? "Rating" : "Điểm"}</th></tr></thead>
          <tbody>{data.items.map(row => <Row key={row.username} row={row} mine={row.username === me?.username} />)}</tbody>
          {outside && <tfoot><Row row={me} mine /></tfoot>}
        </table>
        <footer>
          <button aria-label="Trang trước" disabled={page === 1} onClick={() => setPage(page - 1)}><ChevronLeft size={18} /></button>
          <span>Trang {page} / {Math.ceil(data.total / data.limit)}</span>
          <button aria-label="Trang sau" disabled={page * data.limit >= data.total} onClick={() => setPage(page + 1)}><ChevronRight size={18} /></button>
        </footer>
      </>}
  </section>;
}
