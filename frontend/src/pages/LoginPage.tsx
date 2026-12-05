import { useState, type FormEvent } from "react";
import { LockKeyhole, Orbit } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useNavigate } from "react-router-dom";

export default function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try { await signIn(password); navigate("/problems"); }
    catch (e) { setError(e instanceof Error ? e.message : "Đăng nhập thất bại"); }
    finally { setBusy(false); }
  }

  return <div className="login-page">
    <form className="login-card" onSubmit={submit}>
      <div className="login-logo"><Orbit size={32} /><b>28TECH</b></div>
      <h1>Đăng nhập Online Judge</h1>
      <p>Đăng nhập bằng mật khẩu chủ hệ thống.</p>
      <label htmlFor="password">Mật khẩu</label>
      <div className="password-field"><LockKeyhole size={17} /><input id="password" type="password" autoFocus value={password} onChange={e => setPassword(e.target.value)} placeholder="Nhập mật khẩu" /></div>
      {error && <div className="form-error">{error}</div>}
      <button className="primary-button full-button" disabled={busy || !password}>{busy ? "Đang đăng nhập..." : "Đăng nhập"}</button>
    </form>
  </div>;
}
