import { useState, type FormEvent } from "react";
import { LockKeyhole } from "lucide-react";
import { useNavigate } from "react-router-dom";
import PandaLogo from "../components/PandaLogo";
import { changePassword } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function ForcePasswordChangePage() {
  const { refresh } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault(); setError("");
    if (next !== confirm) { setError("Hai mật khẩu mới không khớp."); return; }
    setBusy(true);
    try { await changePassword(current, next); await refresh(); navigate("/problems", { replace: true }); }
    catch (e) { setError(e instanceof Error ? e.message : "Không đổi được mật khẩu."); }
    finally { setBusy(false); }
  }

  return <div className="login-page">
    <form className="login-card" onSubmit={event => void submit(event)}>
      <div className="login-logo"><PandaLogo size={42} /><b>PandaCode</b></div>
      <h1>Đổi mật khẩu lần đầu</h1>
      <p>Bạn cần thay mật khẩu tạm trước khi sử dụng PandaCode.</p>
      <label htmlFor="temporary-password">Mật khẩu tạm trong email</label>
      <div className="password-field"><LockKeyhole size={17} /><input id="temporary-password" type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} required /></div>
      <label htmlFor="new-password">Mật khẩu mới (ít nhất 8 ký tự)</label>
      <div className="password-field"><LockKeyhole size={17} /><input id="new-password" type="password" autoComplete="new-password" minLength={8} value={next} onChange={e => setNext(e.target.value)} required /></div>
      <label htmlFor="confirm-password">Nhập lại mật khẩu mới</label>
      <div className="password-field"><LockKeyhole size={17} /><input id="confirm-password" type="password" autoComplete="new-password" minLength={8} value={confirm} onChange={e => setConfirm(e.target.value)} required /></div>
      {error && <div className="form-error" role="alert">{error}</div>}
      <button className="primary-button full-button" disabled={busy}>{busy ? "Đang đổi mật khẩu..." : "Lưu mật khẩu mới"}</button>
    </form>
  </div>;
}
