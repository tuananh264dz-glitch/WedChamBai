import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Link } from "react-router-dom";
import { useParams } from "react-router-dom";
import { Trophy } from "lucide-react";
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import Loading from "../components/Loading";
import { getUserProfile, getUserPointsHistory, getUserActivity } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { ActivityDay, PointHistoryDay, ProfileSummary } from "../lib/types";
import "./ProfilePage.css";

const localIso = (day: Date) => `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
const shiftDay = (day: Date, amount: number) => { const next = new Date(day); next.setDate(next.getDate() + amount); return next; };

export default function ProfilePage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { username: routeUsername } = useParams();
  const username = routeUsername ?? user?.username ?? "owner";
  const [profile, setProfile] = useState<ProfileSummary | null>(null);
  const [activity, setActivity] = useState<ActivityDay[]>([]);
  const [points, setPoints] = useState<PointHistoryDay[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const today = useMemo(() => {
    const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
    const part = (type: string) => parts.find(item => item.type === type)?.value ?? "1970";
    return new Date(Number(part("year")), Number(part("month")) - 1, Number(part("day")));
  }, []);
  const calendarStart = useMemo(() => shiftDay(today, -364), [today]);
  const todayIso = localIso(today);
  const startIso = localIso(calendarStart);

  useEffect(() => {
    let active = true;
    Promise.all([getUserProfile(username), getUserActivity(username, startIso, todayIso), getUserPointsHistory(username, startIso, todayIso)])
      .then(([summary, days, history]) => {
        if (!active) return;
        setProfile(summary); setActivity(days); setPoints(history);
      })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : String(reason)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [startIso, todayIso, username]);

  const activityMap = useMemo(() => new Map(activity.map(day => [day.date, day])), [activity]);
  const weeks = useMemo(() => {
    const columns: (Date | null)[][] = [];
    for (let offset = 0; offset < 365; offset++) {
      const day = shiftDay(calendarStart, offset);
      const weekIndex = Math.floor((calendarStart.getDay() + offset) / 7);
      if (!columns[weekIndex]) columns[weekIndex] = Array(7).fill(null);
      columns[weekIndex][day.getDay()] = day;
    }
    return columns;
  }, [calendarStart, today]);

  if (loading) return <Loading />;
  if (error) return <div className="error-card">Không tải được hồ sơ: {error}</div>;
  if (!profile) return <div className="empty-state">Không tìm thấy hồ sơ.</div>;

  const badges = profile.badges.filter(badge => badge.earned);
  const isOwn = user?.username === profile.username;
  return <>
    {username !== profile.username && <div className="error-card">Không tìm thấy người dùng: {username}</div>}
    {username === profile.username && <>
    <div className="profile-title-tabs">
      <h1>{profile.username}</h1>
      <nav aria-label="Hồ sơ">
        <button type="button" className="profile-create-blog" disabled title="Tính năng blog chưa được bật">＋ Tạo blog mới</button>
        <Link className="selected" to={`/user/${profile.username}`}>ⓘ Thông tin</Link>
        <Link to="/stats">▦ Thống kê</Link>
        {isOwn && <Link to="/settings#profile">✎ Chỉnh sửa hồ sơ</Link>}
      </nav>
    </div>
    <div className="profile-legacy-layout">
      <aside className="profile-legacy-sidebar">
        <div className="profile-avatar" aria-label="Ảnh đại diện">{profile.avatar_url ? <img src={profile.avatar_url} alt="Ảnh đại diện" /> : profile.display_name.slice(0, 1)}</div>
        {isOwn && <p><b>Email:</b><br />{profile.email || "Chưa cập nhật"}</p>}
        <p><b>Số bài đã giải: {profile.solved_problems}</b></p>
        <p><b>Hạng điểm: {profile.rank ? `#${profile.rank}` : "—"}</b></p>
        <p><b>Tổng điểm: {profile.total_points.toLocaleString("vi-VN")}</b></p>
        <Link to={`/submissions?username=${encodeURIComponent(profile.username)}`}>Xem các bài nộp</Link>
        <p><b>Đã tham gia {profile.contests} kỳ thi</b></p>
        {profile.rating == null ? <p>Rating: —</p> : <><p>Rating: <b>{profile.rating}</b></p><p>Min rating: {profile.min_rating} · Max rating: {profile.max_rating}</p></>}
        <p><b>{profile.current_streak} ngày hoạt động liên tiếp</b></p>
      </aside>
      <div className="profile-legacy-main">
        <p className={`profile-bio-line ${profile.bio ? "" : "empty-bio"}`}>{profile.bio || "Bạn chưa cung cấp thông tin về bản thân."}</p>
        <section className="profile-section profile-badge-section">
          <h2>Huy hiệu</h2>
          {badges.length ? <div className="profile-badges">{badges.map(badge => <span className="profile-badge" key={badge.id}><Trophy size={16} />{badge.title}</span>)}</div> : <p className="muted">Người dùng này không có huy hiệu nào.</p>}
        </section>
        <section className="profile-section profile-activity-section">
          <h2>{profile.total_last_year.toLocaleString("vi-VN")} submissions in the last year</h2>
      <div className="heatmap-scroll">
        <div className="heatmap-labels">{["CN", "T2", "T3", "T4", "T5", "T6", "T7"].map(day => <span key={day}>{day}</span>)}</div>
        <div className="activity-heatmap" role="group" aria-label="Lịch hoạt động 1 năm qua">
          {weeks.map((week, weekIndex) => <div className="activity-week" key={weekIndex}>{week.map((day, dayIndex) => {
            if (!day) return <span className="activity-empty" key={`empty-${dayIndex}`} />;
            const iso = localIso(day); const stats = activityMap.get(iso); const count = stats?.submissions ?? 0;
            const title = `Ngày ${day.toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}: ${count} bài nộp, ${stats?.accepted ?? 0} AC`;
            return <button key={iso} type="button" className={`activity-cell level-${activityLevel(count)}`}
              title={title} aria-label={title} onClick={() => navigate(`/submissions?date=${iso}`)} />;
          })}</div>)}
        </div>
      </div>
      <div className="heatmap-legend"><span>Ít</span>{[0, 1, 2, 3, 4].map(level => <i className={`activity-cell level-${level}`} key={level} />)}<span>Nhiều</span></div>
        </section>
        <section className="profile-section profile-points-section">
          <h2><Trophy size={19} /> Lịch sử điểm</h2><PointsChart points={points} />
        </section>
        <section className="profile-section profile-rating-section"><h2>Lịch sử rating</h2>{profile.rating_history.length ? <div className="rating-chart"><ResponsiveContainer width="100%" height={280}><LineChart data={profile.rating_history} margin={{ top: 12, right: 18, bottom: 24, left: 0 }}>
          <ReferenceArea y1={0} y2={1200} fill="#a5a5a5" fillOpacity={0.28} /><ReferenceArea y1={1200} y2={1400} fill="#48a65c" fillOpacity={0.26} /><ReferenceArea y1={1400} y2={1600} fill="#3bb5aa" fillOpacity={0.25} /><ReferenceArea y1={1600} y2={1900} fill="#5b6ee1" fillOpacity={0.25} />
          <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="contest_name" tick={{ fontSize: 11 }} /><YAxis domain={[0, "dataMax + 100"]} /><Tooltip /><Line type="monotone" dataKey="rating" stroke="#b42318" strokeWidth={2} dot={{ r: 4, fill: "white", stroke: "#b42318" }} />
        </LineChart></ResponsiveContainer></div> : <p className="muted">Chưa tham gia kỳ thi nào.</p>}</section>
      </div>
    </div>
    </>}
  </>;
}

function activityLevel(count: number) {
  if (count === 0) return 0;
  if (count <= 2) return 1;
  if (count <= 5) return 2;
  if (count <= 10) return 3;
  return 4;
}

function PointsChart({ points }: { points: PointHistoryDay[] }) {
  if (!points.length) return <p className="muted">Chưa có dữ liệu điểm.</p>;
  const width = 1000; const height = 220; const pad = 22;
  const values = points.map(item => item.total_points);
  const min = Math.min(0, ...values); const max = Math.max(1, ...values);
  const coords = points.map((item, index) => {
    const x = points.length <= 1 ? width / 2 : pad + index * (width - 2 * pad) / (points.length - 1);
    const y = height - pad - (item.total_points - min) * (height - 2 * pad) / (max - min || 1);
    return `${x},${y}`;
  }).join(" ");
  return <div className="points-chart-wrap"><svg className="points-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Đồ thị tổng điểm tích lũy theo ngày" preserveAspectRatio="none">
    {[0, 0.5, 1].map((fraction, i) => <line key={i} x1={pad} x2={width - pad} y1={pad + fraction * (height - 2 * pad)} y2={pad + fraction * (height - 2 * pad)} className="chart-gridline" />)}
    <polyline points={coords} className="points-line" />
  </svg><div className="points-chart-labels"><span>{points[0].date}</span><b>{points[points.length - 1].total_points.toLocaleString("vi-VN")} điểm</b><span>{points[points.length - 1].date}</span></div></div>;
}
