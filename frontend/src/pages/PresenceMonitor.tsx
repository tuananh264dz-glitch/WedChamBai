import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { UsersRound } from "lucide-react";
import { getPresence, type MemberPresence } from "../lib/api";
import "./PresenceMonitor.css";

const format = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit",
  day: "2-digit", month: "2-digit", year: "numeric",
});

export default function PresenceMonitor() {
  const [members, setMembers] = useState<MemberPresence[]>();
  const [failed, setFailed] = useState(false);
  const [onlineOnly, setOnlineOnly] = useState(false);
  const [search, setSearch] = useState("");
  useEffect(() => {
    let timer = 0;
    let current: AbortController | undefined;
    async function refresh() {
      window.clearTimeout(timer);
      current?.abort();
      if (document.hidden) return;
      const controller = new AbortController();
      current = controller;
      try {
        const rows = await getPresence(controller.signal);
        if (controller.signal.aborted) return;
        rows.sort((a, b) => Number(b.online) - Number(a.online) ||
          (b.last_active_at ?? "").localeCompare(a.last_active_at ?? "") ||
          a.username.localeCompare(b.username));
        setMembers(rows);
        setFailed(false);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(refresh, 15_000);
    }
    document.addEventListener("visibilitychange", refresh);
    timer = window.setTimeout(refresh, 500);
    return () => {
      document.removeEventListener("visibilitychange", refresh);
      current?.abort();
      window.clearTimeout(timer);
    };
  }, []);

  const query = search.trim().toLowerCase();
  const shown = members?.filter(m => (!onlineOnly || m.online) &&
    [m.username, m.display_name].some(name => name.toLowerCase().includes(query)));
  return <section className="panel presence-monitor">
    <div className="presence-head">
      <h2><UsersRound size={19} /> Người dùng</h2>
      {members && !failed && <b className="presence-count">{members.filter(m => m.online).length} / {members.length} đang hoạt động</b>}
      <label><input type="checkbox" checked={onlineOnly} onChange={e => setOnlineOnly(e.target.checked)} /> Chỉ đang hoạt động</label>
      <input type="search" aria-label="Tìm người dùng" placeholder="Tìm tên hoặc tài khoản" value={search} onChange={e => setSearch(e.target.value)} />
    </div>
    <p>Trạng thái dựa trên tín hiệu hoạt động trong 90 giây gần nhất. Cập nhật mỗi 15 giây theo giờ Việt Nam.</p>
    {failed ? <p role="alert">Không tải được trạng thái. Đang thử lại…</p> :
      !shown ? <p>Đang tải…</p> : !shown.length ? <p>Không có người dùng phù hợp.</p> :
      <div className="presence-list">
        {shown.map(m => <div className="presence-row" key={m.username}>
          <Link to={"/user/" + encodeURIComponent(m.username)}>{m.username}
            {m.display_name !== m.username && <small>{m.display_name}</small>}
          </Link>
          <span className={m.online ? "presence-on" : ""}>{m.online ? "Đang hoạt động" : "Ngoại tuyến"}</span>
          <small>{m.last_active_at ? <>Gần nhất <time dateTime={m.last_active_at}>{format.format(new Date(m.last_active_at))}</time></> : "Chưa có dữ liệu"}</small>
        </div>)}
      </div>}
  </section>;
}
