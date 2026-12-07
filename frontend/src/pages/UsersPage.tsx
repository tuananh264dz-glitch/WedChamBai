import { useEffect, useState } from "react";
import { Medal, Search, Trophy, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { getLeaderboard } from "../lib/api";
import type { LeaderboardEntry } from "../lib/api";

export default function UsersPage() {
  const [users, setUsers] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    const refresh = () => {
      void getLeaderboard().then(rows => {
        if (active) { setUsers(rows); setError(""); }
      }).catch(e => {
        if (active) setError(e instanceof Error ? e.message : "Không tải được bảng xếp hạng.");
      }).finally(() => { if (active) setLoading(false); });
    };
    refresh();
    const timer = window.setInterval(refresh, 30_000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const query = search.trim().toLocaleLowerCase();
  const visibleUsers = users.filter(user =>
    !query || user.username.toLocaleLowerCase().includes(query)
      || user.display_name.toLocaleLowerCase().includes(query));

  return <>
    <PageHeading title="Bảng xếp hạng" subtitle="Thành tích luyện tập của các thành viên." />
    <div className="tab-row ranking-tabs"><button className="selected"><UsersRound size={17} /> Bảng xếp hạng</button><button><Medal size={17} /> Đóng góp</button><button><Trophy size={17} /> Tổ chức</button><label className="ranking-search"><Search size={15} /><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Tìm kiếm bằng username" /></label></div>
    {loading ? <Loading /> : <div className="table-scroll ranking-table-wrap"><table className="ranking-table"><thead><tr><th>Hạng</th><th>●</th><th>Tên truy cập</th><th>Điểm</th><th>Số bài</th></tr></thead><tbody>
      {visibleUsers.map(user => <tr key={user.username}>
        <td>{user.rank}</td>
        <td><span className="rating-dot">● {user.rating}</span></td>
        <td><Link className="rank-name" to={`/user/${encodeURIComponent(user.username)}`}>{user.display_name}</Link><small>{user.is_owner ? "Chủ sở hữu PandaCode" : `@${user.username}`}</small></td>
        <td>{new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(user.points)}</td>
        <td>{user.solved}</td>
      </tr>)}
      {visibleUsers.length === 0 && <tr><td colSpan={5} className="empty-state">{error || (query ? "Không tìm thấy thành viên." : "Chưa có tài khoản nào.")}</td></tr>}
      {visibleUsers.length > 0 && error && <tr><td colSpan={5} className="personal-rank">Không làm mới được bảng xếp hạng: {error}</td></tr>}
    </tbody></table></div>}
  </>;
}
