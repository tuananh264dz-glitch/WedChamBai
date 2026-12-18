import { useEffect, useState } from "react";
import { judgeStatus } from "../lib/api";

export default function JudgeMonitor() {
  const [stats, setStats] = useState<Awaited<ReturnType<typeof judgeStatus>>>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    let timer = 0;
    async function refresh() {
      try {
        const data = await judgeStatus();
        if (active) { setStats(data); setFailed(false); }
      } catch { if (active) setFailed(true); }
      if (active) timer = window.setTimeout(refresh, 5000);
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, []);
  return <section className="panel judge-monitor">
    <h2>Máy chấm</h2>
    {failed ? <p role="alert">Chưa đọc được trạng thái. Đang thử lại…</p> : !stats ? <p>Đang tải…</p> :
      <dl>
        <div><dt>Đang chờ</dt><dd>{stats.queued}</dd></div>
        <div><dt>Đang chạy / Số máy cấu hình</dt><dd>{stats.running} / {stats.capacity}</dd></div>
        <div><dt>Trung bình 30 bài gần nhất</dt><dd>{stats.seconds == null ? "Chưa có dữ liệu" : stats.seconds + " giây"}</dd></div>
        <div><dt>CPU máy Docker</dt><dd>{stats.cpu == null ? "—" : stats.cpu + "%"}</dd></div>
        <div><dt>RAM máy Docker</dt><dd>{stats.ram == null ? "—" : stats.ram + "%"}</dd></div>
      </dl>}
  </section>;
}
