import { useEffect, useState } from "react";
import { Landmark, ThumbsUp, CircleDot, UsersRound } from "lucide-react";
import { Link } from "react-router-dom";
import DirectoryPager from "../components/DirectoryPager";
import { ratingColor } from "../lib/rating";
import Loading from "../components/Loading";
import type { LeaderboardEntry } from "../lib/api";

export default function UsersPage() {
  const [users, setUsers] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<"rating" | "points" | "contribution">("rating");
  const [search, setSearch] = useState("");

  const [total, setTotal] = useState(0);
  const query = search.trim();
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ page: String(page), sort, q: query });
    setLoading(true);
    async function refresh() {
      try {
        const response = await fetch(`${import.meta.env.VITE_API_BASE ?? ""}/api/leaderboard/members?${params}`, {
          credentials: "include", signal: controller.signal
        });
        if (!response.ok) throw new Error("Không tải được bảng xếp hạng.");
        const data: { items: LeaderboardEntry[]; total: number } = await response.json();
        if (controller.signal.aborted) return;
        setUsers(data.items); setTotal(data.total); setError("");
        if (page > 1 && !data.items.length) setPage(Math.max(1, Math.ceil(data.total / 20)));
      } catch {
        if (!controller.signal.aborted) setError("Không tải được bảng xếp hạng.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    const initial = window.setTimeout(refresh, query ? 250 : 0);
    const timer = window.setInterval(refresh, 60_000);
    return () => { controller.abort(); window.clearTimeout(initial); window.clearInterval(timer); };
  }, [page, sort, query]);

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
      <DirectoryPager page={page} total={total} change={setPage} />
      <input type="search" value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} placeholder="Tìm kiếm bằng username" />
    </div>
    {loading ? <Loading /> : <div className="directory-scroll"><table className="members"><thead><tr><th>Hạng</th>
      <th><button title="Xếp theo rating" onClick={() => { setSort("rating"); setPage(1); }}><CircleDot size={19}/> {sort === "rating" && "▾"}</button></th>
      <th>Tên truy cập</th><th>{contributions ? "Đóng góp" : <button onClick={() => { setSort("points"); setPage(1); }}>Điểm{sort === "points" && " ▾"}</button>}</th><th>Số bài</th></tr></thead><tbody>
      {users.map(user => <tr key={user.username}>
        <td>{user.rank}</td>
        <td><b className="member-rating" style={{ color: ratingColor(user.rating) }}><i />{user.rating}</b></td>
        <td><Link style={{ color: ratingColor(user.rating) }} to={`/user/${encodeURIComponent(user.username)}`}>{user.username}</Link><small>{user.display_name !== user.username ? user.display_name : ""}{user.is_owner && " ★"}</small></td>
        <td>{contributions ? user.contribution : new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(user.points)}</td>
        <td>{user.solved}</td>
      </tr>)}
      {users.length === 0 && <tr><td colSpan={5} className="empty-state">{error || (query ? "Không tìm thấy thành viên." : "Chưa có tài khoản nào.")}</td></tr>}
      {users.length > 0 && error && <tr><td colSpan={5} className="personal-rank">Không làm mới được bảng xếp hạng: {error}</td></tr>}
    </tbody></table></div>}
  </div>;
}
