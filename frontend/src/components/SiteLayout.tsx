import { Link, NavLink, Outlet } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { ChevronDown, CircleHelp, Moon, Search, Sun, TriangleAlert } from "lucide-react";
import { useAuth } from "../lib/auth";
import PandaLogo from "./PandaLogo";
import { getAppearanceSettings, getProfile } from "../lib/api";
import { applyAppearance } from "../lib/appearance";

const links = [
  ["/problems", "DANH SÁCH BÀI"],
  ["/submissions", "CÁC BÀI NỘP"],
  ["/users", "THÀNH VIÊN"],
  ["/groups", "NHÓM CỦA TÔI"],
  ["/contests", "CÁC KỲ THI"],
  ["/stats", "THỐNG TIN"],
  ["/settings", "CÀI ĐẶT"],
  ["/about", "VỀ PANDACODE"],
  ["/admin", "QUẢN TRỊ"],
  ["/admin/import", "IMPORT PDF"],
] as const;

export default function SiteLayout() {
  const { signOut, user } = useAuth();
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  const [profileName, setProfileName] = useState("Chủ hệ thống");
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
    <header className="topbar">
      <NavLink to="/problems" className="brand" aria-label="PandaCode — danh sách bài">
        <PandaLogo className="brand-mark" />
        <b>PandaCode</b>
      </NavLink>
      <nav className="main-nav">
        {links.filter(([to]) => !to.startsWith("/admin") || user?.is_admin).map(([to, label]) => <NavLink key={to} to={to} className={({ isActive }) => isActive ? "nav-link active" : "nav-link"}>{label}</NavLink>)}
      </nav>
      <div className="top-actions">
        <button className="icon-button theme-toggle" onClick={toggleTheme} aria-label={dark ? "Bật giao diện sáng" : "Bật giao diện tối"} title={dark ? "Giao diện sáng" : "Giao diện tối"}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
        <button className="icon-button notification" aria-label="Thông báo"><TriangleAlert size={18} fill="#ffdb00" stroke="#ffdb00" /><span>1</span></button>
        <button className="flag" aria-label="Tiếng Việt">🇻🇳</button>
        <button className="flag" aria-label="English">🇬🇧</button>
        {user ? <div className="user-menu-wrap" ref={userMenuRef}>
          <button className="user-menu" aria-expanded={userMenuOpen} onClick={() => setUserMenuOpen(value => !value)}>
            <span className="avatar">{avatarUrl ? <img src={avatarUrl} alt="" /> : (user.username || profileName).slice(0, 1)}</span><span>Xin chào, <b>{user.username}</b></span><ChevronDown size={15} />
          </button>
          {userMenuOpen && <div className="user-dropdown"><Link to={`/user/${encodeURIComponent(user.username)}`} onClick={() => setUserMenuOpen(false)}>Hồ sơ của tôi</Link><Link to="/settings#profile" onClick={() => setUserMenuOpen(false)}>Chỉnh sửa hồ sơ</Link><button onClick={() => void signOut()}>Đăng xuất</button></div>}
        </div> : <Link className="nav-link" to="/login">Đăng nhập</Link>}
      </div>
    </header>
    <main className="page-shell"><Outlet /></main>
    <footer className="footer"><span>PandaCode</span><span><CircleHelp size={14} /> Hỗ trợ</span><span><Search size={14} /> Tìm kiếm bài tập</span></footer>
  </div>;
}
