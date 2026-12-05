import { NavLink, Outlet } from "react-router-dom";
import { ChevronDown, CircleHelp, Search, TriangleAlert } from "lucide-react";
import { useAuth } from "../lib/auth";

const links = [
  ["/problems", "DANH SÁCH BÀI"],
  ["/submissions", "CÁC BÀI NỘP"],
  ["/users", "THÀNH VIÊN"],
  ["/contests", "CÁC KỲ THI"],
  ["/stats", "THỐNG TIN"],
  ["/about", "VỀ 28TECH"],
  ["/admin", "QUẢN TRỊ"],
  ["/admin/import", "IMPORT PDF"],
] as const;

export default function SiteLayout() {
  const { signOut } = useAuth();
  return <div className="site-root">
    <header className="topbar">
      <NavLink to="/problems" className="brand" aria-label="28TECH — danh sách bài">
        <span className="brand-mark"><i /><i /><i /><i /></span>
        <b>28TECH</b>
      </NavLink>
      <nav className="main-nav">
        {links.map(([to, label]) => <NavLink key={to} to={to} className={({ isActive }) => isActive ? "nav-link active" : "nav-link"}>{label}</NavLink>)}
      </nav>
      <div className="top-actions">
        <button className="icon-button notification" aria-label="Thông báo"><TriangleAlert size={18} fill="#ffdb00" stroke="#ffdb00" /><span>1</span></button>
        <button className="flag" aria-label="Tiếng Việt">🇻🇳</button>
        <button className="flag" aria-label="English">🇬🇧</button>
        <button className="user-menu" onClick={signOut} title="Đăng xuất">
          <span className="avatar">A</span><span>Xin chào, <b>chủ hệ thống</b></span><ChevronDown size={15} />
        </button>
      </div>
    </header>
    <main className="page-shell"><Outlet /></main>
    <footer className="footer"><span>Online Judge</span><span><CircleHelp size={14} /> Hỗ trợ</span><span><Search size={14} /> 28TECH</span></footer>
  </div>;
}
