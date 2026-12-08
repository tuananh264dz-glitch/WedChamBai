import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Link } from "react-router-dom";
import { useParams } from "react-router-dom";
import { ChartColumn, Info, Pencil, Plus, Rss, Trophy } from "lucide-react";
import Loading from "../components/Loading";
import { getUserProfile, getUserPointsHistory, getUserActivity } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ratingColor, ratingDelta } from "../lib/rating";
import type { ActivityDay, PointHistoryDay, ProfileSummary } from "../lib/types";
import ProfileHeader from "../components/profile/ProfileHeader";
import { BadgeGrid, SidebarExtra, StreakCard } from "../components/profile/ProfileHighlights";
import "./ProblemsPage.css";
import "./ProfilePage.css";
import "../components/profile/ProfileExtra.css";

const ProfileStats = lazy(() => import("../components/profile/ProfileStats"));

const localIso = (day: Date) => `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
const shiftDay = (day: Date, amount: number) => { const next = new Date(day); next.setDate(next.getDate() + amount); return next; };

function RatingValue({ value }: { value: number | null }) {
  if (value == null) return <>—</>;
  return <b className="profile-rating-value" style={{ color: ratingColor(value) }}>
    <svg width="16" height="16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="currentColor" stroke="currentColor" /></svg>
    {value}
  </b>;
}

const RatingChart = lazy(async () => {
  const { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } = await import("recharts");
  function RatingChart({ history }: { history: ProfileSummary["rating_history"] }) {
    const { data, domain } = useMemo(() => {
      const data = history.map(({ contest_name, rating, delta, rank }) => ({ contest_name, rating, delta, rank }));
      const values = data.map(point => point.rating);
      const domain: [number, number] = [
        Math.floor((Math.min(...values) - 100) / 100) * 100,
        Math.ceil((Math.max(...values) + 100) / 100) * 100,
      ];
      return { data, domain };
    }, [history]);
    const [low, high] = domain;
    const bands = [
      [low, 1200, "#c8c8c8"], [1200, 1400, "#99cc99"],
      [1400, 1600, "#99dcd8"], [1600, high, "#a0a0ff"],
    ] as const;
    return <div className="rating-chart"><ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 10, right: 12, bottom: 8, left: 0 }}>
        {bands.map(([from, to, fill]) => Math.max(low, from) < Math.min(high, to) &&
          <ReferenceArea key={fill} y1={Math.max(low, from)} y2={Math.min(high, to)} fill={fill} fillOpacity={1} />)}
        <CartesianGrid stroke="#222" strokeOpacity={0.13} />
        <XAxis dataKey="contest_name" hide={data.length > 8} tick={{ fontSize: 11, fill: "currentColor" }} />
        <YAxis width={48} domain={domain} allowDataOverflow tick={{ fill: "currentColor" }} />
        <Tooltip content={({ active, payload }) => {
          const point = payload?.[0]?.payload;
          return active && point ? <div className="profile-rating-tooltip">{point.contest_name}<br />
            Rating: <RatingValue value={point.rating} />{ratingDelta(point.delta)}
            {point.rank != null && <div>Hạng: #{point.rank.toLocaleString("vi-VN")}</div>}</div> : null;
        }} />
        <Line type="linear" dataKey="rating" stroke="#a01818" strokeWidth={2}
          dot={{ r: 5, fill: "#fff", stroke: "#a01818" }} />
      </LineChart>
    </ResponsiveContainer></div>;
  }
  return { default: RatingChart };
});

export default function ProfilePage() {
  const { user } = useAuth();
  const { username } = useParams();
  const name = username ?? user?.username ?? "owner";
  return <ProfileView key={name} username={name} />;
}

function ProfileView({ username }: { username: string }) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [tab, setTab] = useState<"info" | "stats">("info");
  const [loadedStats, setLoadedStats] = useState(false);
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

  const cells = useMemo(() => {
    const activityMap = new Map(activity.map(day => [day.date, day]));
    const leading = calendarStart.getDay();
    return Array.from({ length: leading + 365 }, (_, index) => {
      if (index < leading) return <span key={index} aria-hidden="true" />;
      const day = shiftDay(calendarStart, index - leading);
      const iso = localIso(day);
      const stats = activityMap.get(iso);
      const count = stats?.submissions ?? 0;
      const title = `Ngày ${day.toLocaleDateString("vi-VN")}: ${count} bài nộp, ${stats?.accepted ?? 0} AC`;
      return <button key={iso} type="button" className={`activity-cell level-${activityLevel(count)}`}
        title={title} aria-label={title} onClick={() => navigate(`/submissions?date=${iso}`)} />;
    });
  }, [activity, calendarStart, navigate]);

  if (loading) return <Loading />;
  if (error) return <div className="error-card">Không tải được hồ sơ: {error}</div>;
  if (!profile) return <div className="empty-state">Không tìm thấy hồ sơ.</div>;

  const stats = tab === "stats";
  const isOwn = user?.username === profile.username;
  return <>
    {username !== profile.username && <div className="error-card">Không tìm thấy người dùng: {username}</div>}
    {username === profile.username && <div className="problem-catalog profile-directory">
    <div className="profile-title-tabs">
      <h1>{profile.username}</h1>
      <nav aria-label="Hồ sơ">
        <Link className="profile-create-blog" to="/blogs/new"><Plus size={16} /> Tạo blog mới</Link>
        <button type="button" aria-pressed={!stats} onClick={() => setTab("info")}><Info size={15} /> Thông tin</button>
        <button type="button" aria-pressed={stats} onClick={() => { setLoadedStats(true); setTab("stats"); }}><ChartColumn size={15} /> Thống kê</button>
        <Link to={`/blogs?author=${encodeURIComponent(profile.username)}`}><Rss size={15} /> Blog</Link>
        {isOwn && <Link to="/settings#profile"><Pencil size={15} /> Chỉnh sửa hồ sơ</Link>}
      </nav>
    </div>
    <div className="profile-legacy-layout">
      <aside className="profile-legacy-sidebar">
        <div className="profile-avatar" aria-label="Ảnh đại diện">{profile.avatar_url ? <img src={profile.avatar_url} alt="Ảnh đại diện" /> : profile.display_name.slice(0, 1)}</div>
        {isOwn && <p><b>Email:</b><br />{profile.email || "Chưa cập nhật"}</p>}
        <p><b>Số bài đã giải:</b> {profile.solved_problems}</p>
        <p><b>Hạng điểm:</b> {profile.rank ? `#${profile.rank}` : "—"}</p>
        <p><b>Tổng điểm:</b> {profile.total_points.toLocaleString("vi-VN", {minimumFractionDigits: 2, maximumFractionDigits: 2})}</p>
        <p><b>Đóng góp:</b> {profile.contribution.blog_score}</p>
        <Link to={`/submissions?username=${encodeURIComponent(profile.username)}`}>Xem các bài nộp</Link>
        <p><b>Đã tham gia</b> {profile.contests} kỳ thi</p>
        <p><b>Hạng rating:</b> {profile.rating_rank == null ? "—" : `#${profile.rating_rank}`}</p>
        <p><b>Rating:</b> <RatingValue value={profile.rating} />{ratingDelta(profile.rating_history[profile.rating_history.length - 1]?.delta)}</p>
        <p><b>Min rating:</b> <RatingValue value={profile.min_rating} /></p>
        <p><b>Max rating:</b> <RatingValue value={profile.max_rating} /></p>
        <ProfileHeader profile={profile} own={isOwn} />
        <details><summary>Thông tin thêm</summary><SidebarExtra profile={profile} /></details>
      </aside>
      <div className="profile-legacy-main">
        {loadedStats && <div hidden={!stats}>
          <Suspense fallback={<div className="pf-skeleton" />}><ProfileStats profile={profile} /></Suspense>
        </div>}
        {!stats && <>
        <p className={`profile-bio-line ${profile.bio ? "" : "empty-bio"}`}>{profile.bio || "Bạn chưa cung cấp thông tin về bản thân."}</p>
        <section className="profile-section profile-badge-section">
          <h2>Huy hiệu</h2>
          {profile.badges.some(b => b.earned) ? <BadgeGrid badges={profile.badges.filter(b => b.earned)} /> : <p><i>Người dùng này không có huy hiệu nào.</i></p>}
        </section>
        <section className="profile-section profile-activity-section">
          <h2>{profile.total_last_year.toLocaleString("vi-VN")} submissions in the last year</h2>
          <div className="heatmap-period">past year</div>
          <div className="heatmap-frame">
            <div className="heatmap-scroll">
              <div className="heatmap-labels">{["CN", "T2", "T3", "T4", "T5", "T6", "T7"].map(day => <span key={day}>{day}</span>)}</div>
              <div className="activity-heatmap" role="group" aria-label="Lịch hoạt động 1 năm qua">{cells}</div>
            </div>
            <div className="heatmap-legend">
              <span>{profile.total_last_year} total submissions</span>
              <span>Ít</span>{[0, 1, 2, 3, 4].map(level => <i className={`activity-cell level-${level}`} key={level} />)}<span>Nhiều</span>
            </div>
          </div>
        </section>
        <section className="profile-section profile-rating-section">
          <h2>Lịch sử rating</h2>
          {profile.rating_history.length ? <Suspense fallback={<div className="rating-skeleton" role="status" aria-label="Đang tải biểu đồ" />}>
            <RatingChart history={profile.rating_history} />
          </Suspense> : <p className="muted">Chưa tham gia kỳ thi nào.</p>}
        </section>
        <details><summary>Tất cả huy hiệu</summary><BadgeGrid badges={profile.badges} /></details>
        <StreakCard profile={profile} remind={isOwn && !activity.some(day => day.date === todayIso && day.submissions > 0)} />
        <section className="profile-section profile-points-section">
          <h2><Trophy size={19} /> Lịch sử điểm</h2><PointsChart points={points} />
        </section>
        </>}
      </div>
    </div>
    </div>}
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
