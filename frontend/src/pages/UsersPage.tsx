import { useEffect, useState } from "react";
import { Landmark, ThumbsUp, CircleDot, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";
import DirectoryPager from "../components/DirectoryPager";
import { ratingColor } from "../lib/rating";
import Loading from "../components/Loading";
import { getLeaderboard } from "../lib/api";
import type { LeaderboardEntry } from "../lib/api";

export default function UsersPage() {
  const [users, setUsers] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<"rating" | "points" | "contribution">("rating");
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
  let rank = 0;
  const visibleUsers = [...users].sort((a,b) => b[sort] - a[sort]).map((user, i, sorted) => {
    if (!i || sorted[i - 1][sort] !== user[sort]) rank = i + 1;
    return { ...user, rank };
  }).filter(user =>
    !query || user.username.toLocaleLowerCase().includes(query)
      || user.display_name.toLocaleLowerCase().includes(query));

  const current = Math.min(page, Math.max(1, Math.ceil(visibleUsers.length / 20)));
  const contributions = sort === "contribution";
  return <div className="problem-catalog directory">
    <div className="catalog-heading"><h1>{contributions ? "Đóng góp" : "Bảng xếp hạng"}</h1>
      <nav>
        <button aria-pressed={!contributions} onClick={() => { setSort("rating"); setPage(1); }}><UsersRound size={17} /> Bảng xếp hạng</button>
        <button aria-pressed={contributions} onClick={() => { setSort("contribution"); setPage(1); }}><ThumbsUp size={15} /> Đóng góp</button>
        <Link to="/groups"><Landmark size={17} /> Tổ chức</Link>
      </nav>
    </div>
    <div className="directory-tools">
      <DirectoryPager page={current} total={visibleUsers.length} change={setPage} />
      <input type="search" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} placeholder="Tìm kiếm bằng username" />
    </div>
    {loading ? <Loading /> : <div className="directory-scroll"><table className="members"><thead><tr><th>Hạng</th>
      <th><button title="Xếp theo rating" onClick={() => { setSort("rating"); setPage(1); }}><CircleDot size={19}/> {sort === "rating" && "▾"}</button></th>
      <th>Tên truy cập</th><th>{contributions ? "Đóng góp" : <button onClick={() => { setSort("points"); setPage(1); }}>Điểm{sort === "points" && " ▾"}</button>}</th><th>Số bài</th></tr></thead><tbody>
      {visibleUsers.slice((current - 1) * 20, current * 20).map(user => <tr key={user.username}>
        <td>{user.rank}</td>
        <td><b className="member-rating" style={{ color: ratingColor(user.rating) }}><i />{user.rating}</b></td>
        <td><Link style={{ color: ratingColor(user.rating) }} to={`/user/${encodeURIComponent(user.username)}`}>{user.username}</Link><small>{user.display_name !== user.username ? user.display_name : ""}{user.is_owner && " ★"}</small></td>
        <td>{contributions ? user.contribution : new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(user.points)}</td>
        <td>{user.solved}</td>
      </tr>)}
      {visibleUsers.length === 0 && <tr><td colSpan={5} className="empty-state">{error || (query ? "Không tìm thấy thành viên." : "Chưa có tài khoản nào.")}</td></tr>}
      {visibleUsers.length > 0 && error && <tr><td colSpan={5} className="personal-rank">Không làm mới được bảng xếp hạng: {error}</td></tr>}
    </tbody></table></div>}
  </div>;
}
