import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, ChevronDown, CircleCheck, Flame, Medal, Route, Sparkles, Trophy } from "lucide-react";
import { getLearning, getProfile } from "../lib/api";
import type { ProfileSummary } from "../lib/types";
import Loading from "../components/Loading";
import "./ProblemsPage.css";
import "./LearnPage.css";

type Plan = Awaited<ReturnType<typeof getLearning>>;
const path = (slug: string) => "/problem/" + encodeURIComponent(slug);

export default function LearnPage() {
  const [plan, setPlan] = useState<Plan>();
  const [badges, setBadges] = useState<ProfileSummary["badges"]>([]);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  useEffect(() => {
    let active = true, timer = 0;
    async function load() {
      try {
        const next = await getLearning();
        if (!active) return;
        setPlan(next);
        const midnight = Date.parse(next.day + "T00:00:00+07:00") + 86400000;
        timer = window.setTimeout(load, Math.max(60000, midnight - Date.now() + 1000));
      } catch (e) { if (active) setError((e as Error).message); }
    }
    void load();
    void getProfile().then(p => { if (active) setBadges(p.badges ?? []); }).catch(() => {});
    return () => { active = false; clearTimeout(timer); };
  }, []);
  if (error) return <p role="alert">{error}</p>;
  if (!plan) return <Loading />;
  const { daily, tracks } = plan;
  const total = tracks.reduce((n,t) => n + t.items.length, 0);
  const solved = tracks.reduce((n,t) => n + t.solved, 0);
  const awards = [1, 7, 30].map(n => ({
    id: "daily-" + n, title: n + " thử thách", earned: plan.completed >= n,
    description: "Đạt AC cho thử thách trong " + n + " ngày.", progress: Math.min(plan.completed/n,1),
    current: plan.completed, target: n
  })).concat(badges);
  const open = tracks.findIndex(t => t.solved < t.items.length);
  return <main className="problem-catalog study">
    <div className="study-title"><h1>Góc học tập</h1><Link to="/problems">Danh sách bài <ArrowRight size={16}/></Link></div>
    <section className="study-hero">
      <div>
        <b className="study-label"><Flame size={17}/> Thử thách hôm nay · {plan.day.split("-").reverse().join("/")}</b>
        <h2>{daily?.title ?? "Chưa có bài phù hợp"}</h2>
        {daily && <><p>{daily.topic} · {plan.done ? "Đã hoàn thành hôm nay" : "Nộp bài đạt AC trước 00:00 giờ Việt Nam"}</p>
        <Link to={path(daily.slug)}>{plan.done ? "Xem lại bài" : "Giải thử thách"} <ArrowRight size={16}/></Link></>}
      </div>
      <div className="study-week">
        <b>{plan.streak} ngày liên tiếp</b><span>{plan.completed} thử thách đã hoàn thành</span>
        <div>{plan.week.map(w => <span key={w.day} title={w.day} className={w.done ? "won" : w.day === plan.day ? "today" : ""}>
          {w.done ? <Check size={15} aria-label="Hoàn thành"/> : Number(w.day.slice(-2))}</span>)}</div>
      </div>
    </section>
    <div className="study-columns"><section>
      <h2><Route size={21}/> Lộ trình học <small>{solved}/{total} bài</small></h2>
      {!total && <p>Chưa có bài tập có thể chấm.</p>}
      {tracks.map((t,i) => <details key={t.title} className="study-track" open={i === open}>
        <summary><b>{String(i+1).padStart(2,"0")}</b><strong>{t.title}</strong>
          <progress max={t.items.length} value={t.solved} aria-label={t.title}/><span>{t.solved}/{t.items.length}</span><ChevronDown size={16}/></summary>
        <p>{t.tip}</p>
        {t.items.map(item => <Link key={item.id} to={path(item.slug)}>
          {item.solved ? <CircleCheck size={17} color="#1a9b69"/> : <span className="study-dot"/>}
          {item.title}<small>{item.solved ? "AC" : item.verdict ?? item.level ?? "Chưa làm"}</small></Link>)}
      </details>)}
    </section><aside>
      <h2><Sparkles size={20}/> Gợi ý cho bạn</h2>
      <div className="study-box">{plan.recommendations.map(t => <Link key={t.id} to={path(t.slug)}>
        <small>{t.topic}</small><b>{t.title}</b><span>{t.reason}</span></Link>)}
        {!plan.recommendations.length && <p>{total ? "Bạn đã giải hết các bài trong lộ trình." : "Chưa có gợi ý."}</p>}
      </div>
      <p>Gợi ý dựa trên nội dung đề, độ khó và các lần nộp gần đây. Mở trang nộp bài để dùng Trợ giảng Panda.</p>
    </aside></div>
    <section><h2><Trophy size={20}/> Thành tích <small>{awards.filter(a => a.earned).length}/{awards.length}</small></h2>
      <label><input type="checkbox" checked={pending} onChange={e => setPending(e.target.checked)}/> Chỉ xem mục tiêu chưa đạt</label>
      <div className="study-awards">{awards.filter(a => !pending || !a.earned).map(a =>
        <article key={a.id} className={a.earned ? "won" : ""}><Medal size={22}/><b>{a.title}</b><p>{a.description}</p>
        <progress value={a.progress} max={1} aria-label={a.title}/><small>{a.earned ? "Đã đạt" : a.current + "/" + a.target}</small></article>)}</div>
    </section>
  </main>;
}
