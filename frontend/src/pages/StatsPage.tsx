import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Activity, CheckCircle2, Code2, Target, Trophy } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import VerdictBadge from "../components/VerdictBadge";
import { getSubmissions } from "../lib/api";
import { useAuth } from "../lib/auth";
import { loadOwnSubmissions } from "../lib/personalSubmissions";
import type { Submission } from "../lib/types";

export default function StatsPage() {
  const { user } = useAuth();
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!user) { setLoading(false); return; }
    loadOwnSubmissions(user.username, getSubmissions)
      .then(setSubmissions).finally(() => setLoading(false));
  }, [user]);
  const solved = new Set(submissions.filter(s => s.verdict === "AC").map(s => s.problem_slug));
  const accepted = submissions.filter(s => s.verdict === "AC").length;
  const rate = submissions.length ? Math.round(accepted * 100 / submissions.length) : 0;
  const verdicts = useMemo(() => submissions.reduce<Record<string, number>>((acc, s) => { acc[s.verdict] = (acc[s.verdict] ?? 0) + 1; return acc; }, {}), [submissions]);
  const languages = useMemo(() => submissions.reduce<Record<string, number>>((acc, s) => { acc[s.language] = (acc[s.language] ?? 0) + 1; return acc; }, {}), [submissions]);

  if (loading) return <Loading />;
  return <>
    <PageHeading title="Thống kê cá nhân" subtitle="Tiến độ luyện tập và kết quả chấm của bạn." />
    <div className="stat-cards"><Stat icon={<CheckCircle2 />} label="Bài đã AC" value={String(solved.size)} /><Stat icon={<Activity />} label="Lần nộp" value={String(submissions.length)} /><Stat icon={<Target />} label="Tỉ lệ AC" value={`${rate}%`} /><Stat icon={<Trophy />} label="Tổng điểm" value={submissions.filter(s => s.is_first_ac).reduce((v, s) => v + s.score, 0).toFixed(2)} /></div>
    <div className="stats-panels">
      <section className="panel"><h2><Activity size={18} /> Kết quả chấm</h2><div className="verdict-breakdown">{["AC", "WA", "TLE", "MLE", "OLE", "RE", "CE", "SE", "RUNNING", "QUEUED"].map(v => <div key={v}><VerdictBadge verdict={v} /><div className="bar-track"><i style={{ width: `${Math.max(verdicts[v] ? 6 : 0, (verdicts[v] ?? 0) / Math.max(1, submissions.length) * 100)}%` }} /></div><b>{verdicts[v] ?? 0}</b></div>)}</div></section>
      <section className="panel"><h2><Code2 size={18} /> Ngôn ngữ đã dùng</h2><div className="language-breakdown">{Object.entries(languages).map(([lang, count]) => <div key={lang}><span>{lang === "cpp17" ? "C++17" : lang === "python3" ? "Python 3" : lang}</span><b>{count} bài nộp</b></div>)}{submissions.length === 0 && <p className="muted">Chưa có bài nộp.</p>}</div></section>
    </div>
    <section className="panel solved-panel"><h2><CheckCircle2 size={18} /> Bài đã giải ({solved.size})</h2>{Array.from(solved).map(slug => <span className="solved-chip" key={slug}>{slug}</span>)}{solved.size === 0 && <p className="muted">Các bài được AC sẽ xuất hiện ở đây.</p>}</section>
  </>;
}

function Stat({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return <div className="stat-card"><span>{icon}</span><div><small>{label}</small><b>{value}</b></div></div>;
}
