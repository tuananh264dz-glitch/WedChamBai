import { BookOpen, CheckCircle, Flame, Medal, Send, TrendingUp, Trophy, Users } from "lucide-react";
import type { ProfileSummary } from "../../lib/types";

const icons = { BookOpen, CheckCircle, Flame, Medal, Send, TrendingUp, Trophy, Users };
const relative = new Intl.RelativeTimeFormat("vi", { numeric: "auto" });
const date = (iso: string) => new Date(/Z$|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
const calendar = new Intl.DateTimeFormat("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", year: "numeric" });
export const localDate = (iso: string) => calendar.format(date(iso));

function lastSeen(iso: string) {
  const elapsed = (Date.now() - date(iso).getTime()) / 1000;
  if (elapsed < 60) return "vừa xong";
  if (elapsed < 3600) return relative.format(-Math.floor(elapsed / 60), "minute");
  if (elapsed < 86400) return relative.format(-Math.floor(elapsed / 3600), "hour");
  return relative.format(-Math.floor(elapsed / 86400), "day");
}

export function SidebarExtra({ profile: p }: { profile: ProfileSummary }) {
  const { blogs, comments, blog_score } = p.contribution;
  return <>
    <p><b>Tham gia:</b> {localDate(p.created_at)}</p>
    <p><b>Hoạt động gần nhất:</b> {p.last_active_at ? lastSeen(p.last_active_at) : "Chưa có dữ liệu"}</p>
    <p><b>Đóng góp:</b> {blog_score} ({blogs} blog, {comments} bình luận)</p>
  </>;
}

export function StreakCard({ profile, remind }: { profile: ProfileSummary; remind: boolean }) {
  return <div className="pf-streak">
    <Flame size={25} aria-hidden="true" />
    <span>Chuỗi hiện tại <b>{profile.current_streak} ngày</b></span>
    <span>Dài nhất <b>{profile.longest_streak} ngày</b></span>
    {remind && <small>Hôm nay bạn chưa luyện tập</small>}
  </div>;
}

export function BadgeGrid({ badges }: { badges: ProfileSummary["badges"] }) {
  return <div className="pf-badges">{badges.map(b => {
    const Icon = icons[b.icon as keyof typeof icons] ?? Trophy;
    return <div key={b.id} title={b.description} className={b.earned ? "pf-earned" : "pf-locked"}>
      <Icon size={19} /><b>{b.title}</b>
      {b.earned ? <small>Đã mở khóa</small> : <><progress aria-label={b.description} value={b.progress} max={1} />
        <small>{b.current}/{b.target}</small></>}
    </div>;
  })}</div>;
}
