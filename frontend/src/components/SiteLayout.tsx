import { Link, NavLink, Outlet } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { ChevronDown, CircleHelp, Moon, Search, Sun, TriangleAlert } from "lucide-react";
import PandaLogo from './PandaLogo';
import { useAuth } from "../lib/auth";
import { getAppearanceSettings, getProfile, reportActivity } from "../lib/api";
import { applyAppearance } from "../lib/appearance";

const links = [
  ["/problems", "DANH SÁCH BÀI"],
  ["/learn", "HỌC TẬP"],
  ["/submissions", "CÁC BÀI NỘP"],
  ["/users", "THÀNH VIÊN"],
  ["/contests", "CÁC KỲ THI"],
  ["/stats", "THÔNG TIN"],
  ["/about", "VỀ PANDACODE"],
] as const;

const navStyles = `
.site-root .topbar.compact-nav {
  height:40px; min-height:40px; flex:0 0 40px; flex-wrap:nowrap; gap:12px;
  padding:0 14px 0 6px; background:#1c1819; color:#fff;
}
.compact-nav .brand { flex:none; height:30px; gap:6px; padding:0 12px 0 6px; border-right:2px solid #494546; }
.compact-nav .brand b { font-size:18px; }
.compact-nav .nav-strip { display:flex; position:relative; height:100%; min-width:0; }
.compact-nav .main-nav { min-width:0; flex:1 1 auto; order:0; gap:0; height:100%; overflow-x:auto; }
.compact-nav .nav-link { flex:none; height:100%; padding:0 12px; font-size:13px; font-weight:500; text-transform:uppercase; }
.compact-nav .nav-link:hover, .compact-nav .nav-more:hover { background:#3a3536; }
.compact-nav .nav-link.active { background:#555; }
.compact-nav .nav-more { display:grid; place-items:center; padding:0 5px; background:transparent; color:inherit; border:0; }
.compact-nav .user-dropdown { top:100%; right:0; }
.compact-nav .top-actions { height:100%; gap:5px; margin-left:auto; flex:none; }
.compact-nav .user-menu { margin-left:10px; height:100%; gap:6px; font-size:12px; color:inherit; text-decoration:none; }
.compact-nav .avatar { width:22px; height:22px; border-radius:50%; overflow:hidden; }
.compact-nav .user-menu > span:nth-child(2) { display:block; max-width:26vw; overflow:hidden; text-overflow:ellipsis; }
@media(max-width:767px) {
  .site-root .topbar.compact-nav { gap:6px; padding-inline:4px 8px; }
  .compact-nav .top-actions > svg, .compact-nav .user-menu > span:nth-child(2) { display:none; }
  .compact-nav .user-menu { margin:0; }
}
`;

export default function SiteLayout() {
  const { signOut, user } = useAuth();
  useEffect(() => {
    if (!user) return;
    let next = 0;
    let interacted = false;
    function send() {
      if (document.hidden || !interacted || Date.now() < next) return;
      next = Date.now() + 30_000;
      interacted = false;
      void reportActivity().catch(() => { interacted = true; });
    }
    function activity() {
      if (document.hidden) { interacted = false; return; }
      interacted = true;
      send();
    }
    const events = ["pointerdown", "keydown", "scroll", "visibilitychange"];
    for (const event of events) document.addEventListener(event, activity, { capture: true, passive: true });
    const timer = window.setInterval(send, 5000);
    activity();
    return () => {
      window.clearInterval(timer);
      for (const event of events) document.removeEventListener(event, activity, true);
    };
  }, [user?.id]);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  const [profileName, setProfileName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const toggleTheme = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("pandacode-theme", next);
    setDark(next === "dark");
  };
  useEffect(() => {
    let active = true;
    const refreshAppearance = () => {
      void getAppearanceSettings().then(value => { if (active) applyAppearance(value); }).catch(() => {});
      void getProfile().then(value => { if (active) { setProfileName(value.display_name); setAvatarUrl(value.avatar_url); } }).catch(() => {});
    };
    void refreshAppearance();
    window.addEventListener("pandacode-settings-updated", refreshAppearance);
    window.addEventListener("pandacode-profile-updated", refreshAppearance);
    return () => { active = false; window.removeEventListener("pandacode-settings-updated", refreshAppearance); window.removeEventListener("pandacode-profile-updated", refreshAppearance); };
  }, []);
  useEffect(() => {
    const outside = (event: MouseEvent) => { if (!userMenuRef.current?.contains(event.target as Node)) setUserMenuOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setUserMenuOpen(false); };
    document.addEventListener("mousedown", outside); document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", escape); };
  }, []);
  return <div className="site-root">
    <header className="topbar compact-nav">
      <style>{navStyles}</style>
      <Link to="/problems" className="brand" aria-label="PandaCode — danh sách bài">
        <PandaLogo size={30} />
        <b>PandaCode</b>
      </Link>
      <div className="nav-strip" ref={userMenuRef}>
        <nav className="main-nav" aria-label="Điều hướng chính">
          {links.map(([to, label]) => <NavLink key={to} to={to} className="nav-link"
            onClick={() => setUserMenuOpen(false)}>{label}</NavLink>)}
        </nav>
        {user && <button className="nav-more" aria-label="Menu khác" aria-expanded={userMenuOpen}
          onClick={() => setUserMenuOpen(open => !open)}><ChevronDown size={15} /></button>}
        {user && userMenuOpen && <div className="user-dropdown" onClick={() => setUserMenuOpen(false)}>
          <Link to="/groups">Nhóm của tôi</Link>
          <Link to="/ranking">Xếp hạng</Link>
          <Link to="/settings#profile">Chỉnh sửa hồ sơ</Link>
          <Link to="/settings">Cài đặt</Link>
          {user.is_admin && <><Link to="/admin">Quản trị</Link><Link to="/admin/import">Import PDF</Link></>}
          <button onClick={toggleTheme}>{dark ? <Sun size={14} /> : <Moon size={14} />} Giao diện {dark ? "sáng" : "tối"}</button>
          <button onClick={() => void signOut()}>Đăng xuất</button>
        </div>}
      </div>
      <div className="top-actions">
        <TriangleAlert size={16} fill="#ffdf00" stroke="#1c1819" aria-label="Cảnh báo" />
        <svg width="18" height="12" viewBox="0 0 18 12" role="img" aria-label="Tiếng Việt">
          <path fill="#da251d" d="M0 0h18v12H0z" />
          <path fill="#ff0" d="M9 2.4l.81 2.49h2.61l-2.11 1.54.8 2.48L9 7.38 6.89 8.91l.8-2.48-2.11-1.54h2.61z" />
        </svg>
        <svg width="18" height="12" viewBox="0 0 18 12" role="img" aria-label="English">
          <path fill="#012169" d="M0 0h18v12H0z" />
          <path stroke="white" strokeWidth="2.5" d="M0 0l18 12M18 0L0 12" />
          <path stroke="#c8102e" d="M0 0l18 12M18 0L0 12" />
          <path stroke="white" strokeWidth="4" d="M9 0v12M0 6h18" />
          <path stroke="#c8102e" strokeWidth="2" d="M9 0v12M0 6h18" />
        </svg>
        {user ? <Link className="user-menu" to="/profile" aria-label={`Hồ sơ của ${profileName || user.username}`}>
          <span className="avatar">{avatarUrl ? <img src={avatarUrl} alt="" /> : user.username.slice(0, 1)}</span>
          <span>Xin chào, <b>{profileName || user.username}</b>.</span>
        </Link> : <Link className="nav-link" to="/login">Đăng nhập</Link>}
      </div>
    </header>
    <main className="page-shell"><Outlet /></main>
    <footer className="footer"><span>PandaCode</span><span><CircleHelp size={14} /> Hỗ trợ</span><span><Search size={14} /> Tìm kiếm bài tập</span></footer>
  </div>;
}
