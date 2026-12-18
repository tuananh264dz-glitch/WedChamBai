import { useEffect, useState } from "react";
import { getPerformance, type Metric } from "../lib/api";
import type { SubmissionDetail } from "../lib/types";
import "./Performance.css";

function Histogram({ metric, memory }: { metric: Metric; memory: boolean }) {
  const [hover, setHover] = useState<number>();
  const mine = Math.floor(metric.value / metric.width);
  const index = hover ?? mine;
  const peak = Math.max(1, ...metric.counts);
  const unit = memory ? "KB" : "ms";
  const label = (i: number) => {
    const start = i * metric.width;
    return (metric.width === 1 ? start : start + "–" + (start + metric.width - 1)) + " " + unit;
  };
  return <div className="metric">
    <b>{memory ? "Bộ nhớ" : "Thời gian"} · {metric.value.toLocaleString("vi-VN")} {unit}</b>
    <p>{memory ? "Dùng ít bộ nhớ hơn" : "Nhanh hơn"} <strong>{metric.better.toLocaleString("vi-VN")}%</strong> bài đối chiếu</p>
    <div className="distribution" onMouseLeave={() => setHover(undefined)}>
      {metric.counts.map((n, i) => <button key={i} className={i === mine ? "mine" : ""}
        aria-label={label(i) + ", " + n + " bài" + (i === mine ? ", khoảng của bài này" : "")}
        onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onClick={() => setHover(i)} onBlur={() => setHover(undefined)}>
        <span>{n}</span><i style={{ height: Math.max(2, 76 * n / peak) }} />
      </button>)}
    </div>
    <small>{label(index)} · {metric.counts[index]} bài {index === mine && "· Khoảng của bài này"}</small>
  </div>;
}

export default function Performance({ submission: s }: { submission: SubmissionDetail }) {
  const [data, setData] = useState<Awaited<ReturnType<typeof getPerformance>>>();
  const [memoryMode, setMemoryMode] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    if (s.verdict === "AC") getPerformance(s.id).then(r => { if (active) setData(r); }).catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [s.id, s.verdict]);
  const rows = s.results.filter(r => r.time_ms != null);
  if (!rows.length || s.verdict === "CE") return null;
  const slow = rows.reduce((a, b) => (b.time_ms ?? 0) > (a.time_ms ?? 0) ? b : a);
  const heavy = rows.reduce((a, b) => (b.memory_kb ?? 0) > (a.memory_kb ?? 0) ? b : a);
  return <section className="performance">
    <h3>Hiệu năng bài nộp</h3>
    <p>Chậm nhất ở test <b>#{slow.test_idx} · {slow.time_ms} ms</b> {heavy.memory_kb != null && <> · Bộ nhớ cao nhất ở test <b>#{heavy.test_idx} · {heavy.memory_kb} KB</b></>}</p>
    {rows.length > 1 && <>
      <div className="metric-switch">
        <button aria-pressed={!memoryMode} onClick={() => setMemoryMode(false)}>Thời gian</button>
        <button aria-pressed={memoryMode} onClick={() => setMemoryMode(true)}>Bộ nhớ</button>
      </div>
      <div className="test-bars">
        {rows.map(r => {
          const value = memoryMode ? r.memory_kb : r.time_ms;
          const max = (memoryMode ? heavy.memory_kb : slow.time_ms) || 1;
          return <div key={r.test_idx}><span>#{r.test_idx}</span>
            <div><i style={{ width: ((value ?? 0) / max * 100) + "%" }} /></div>
            <span>{value ?? "—"} {memoryMode ? "KB" : "ms"}</span>
          </div>;
        })}
      </div>
    </>}
    {error && <p>Chưa tải được dữ liệu đối chiếu.</p>}
    {data && (data.count ? <>
      <div className="metric-grid">
        {data.time && <Histogram metric={data.time} memory={false} />}
        {data.memory && <Histogram metric={data.memory} memory />}
      </div>
      <small>So với {data.count} bài AC khác gần nhất cùng đề, ngôn ngữ và số test. Cột xanh lá đánh dấu khoảng của bài này. Kết quả có thể thay đổi theo tải máy.</small>
    </> : <p>Chưa có bài AC khác đủ điều kiện để đối chiếu.</p>)}
  </section>;
}
