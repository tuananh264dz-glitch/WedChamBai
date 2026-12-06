import { useState, type FormEvent } from "react";
import { LockKeyhole } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useNavigate } from "react-router-dom";
import PandaLogo from "../components/PandaLogo";

export default function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("owner");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try { await signIn(username, password); navigate("/problems"); }
    catch (e) { setError(e instanceof Error ? e.message : "Đăng nhập thất bại"); }
    finally { setBusy(false); }
  }

  return <div className="login-page">
    <form className="login-card" onSubmit={submit}>
      <div className="login-logo"><PandaLogo size={42} /><b>PandaCode</b></div>
      <h1>Đăng nhập PandaCode</h1>
      <p>Đăng nhập vào tài khoản PandaCode.</p>
      <label htmlFor="username">Tên đăng nhập</label>
      <div className="password-field"><input id="username" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} /></div>
      <label htmlFor="password">Mật khẩu</label>
      <div className="password-field"><LockKeyhole size={17} /><input id="password" type="password" autoComplete="current-password" autoFocus value={password} onChange={e => setPassword(e.target.value)} placeholder="Nhập mật khẩu" /></div>
      {error && <div className="form-error">{error}</div>}
      <button className="primary-button full-button" disabled={busy || !username || !password}>{busy ? "Đang đăng nhập..." : "Đăng nhập"}</button>
    </form>
  </div>;
}
