import { useEffect, useState, type FormEvent } from "react";
import { LockKeyhole, Mail, UserRound } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useNavigate } from "react-router-dom";
import PandaLogo from "../components/PandaLogo";

const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
type GoogleWindow = Window & { google?: { accounts: { id: { initialize: (options: { client_id: string; callback: (response: { credential: string }) => void }) => void; renderButton: (element: HTMLElement, options: Record<string, string>) => void } } } };

export default function LoginPage() {
  const { signIn, register, confirm, resend, googleSignIn } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"login" | "register">("login");
  const [identifier, setIdentifier] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [awaitingCode, setAwaitingCode] = useState(false);
  const [seconds, setSeconds] = useState(300);
  const [resendIn, setResendIn] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!googleClientId) return;
    const script = document.createElement("script"); script.src = "https://accounts.google.com/gsi/client"; script.async = true;
    script.onload = () => {
      const google = (window as GoogleWindow).google;
      const button = document.getElementById("google-login-button");
      if (!google || !button) return;
      google.accounts.id.initialize({ client_id: googleClientId, callback: response => { void googleSignIn(response.credential).then(() => navigate("/problems")).catch(showError); } });
      google.accounts.id.renderButton(button, { theme: "outline", size: "large", width: "320", text: "continue_with" });
    };
    document.head.appendChild(script); return () => { script.remove(); };
  }, [googleSignIn, navigate]);
  useEffect(() => {
    if (!awaitingCode) return;
    const timer = window.setInterval(() => { setSeconds(value => Math.max(0, value - 1)); setResendIn(value => Math.max(0, value - 1)); }, 1000);
    return () => window.clearInterval(timer);
  }, [awaitingCode]);
  function showError(e: unknown) { setError(e instanceof Error ? e.message : "Có lỗi xảy ra."); }
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      if (tab === "login") { await signIn(identifier, password); navigate("/problems"); }
      else if (awaitingCode) { await confirm(email, code); navigate("/problems"); }
      else {
        const result = await register(email, username, password);
        setAwaitingCode(true); setSeconds(300); setResendIn(60);
        setNotice(result.delivery === "email"
          ? "Đã gửi mã xác nhận đến email. Kiểm tra cả thư mục Spam."
          : "Chưa cấu hình gửi email. Mã chỉ được ghi trong log backend; chạy: docker compose logs backend");
      }
    } catch (e) { showError(e); }
    finally { setBusy(false); }
  }
  async function sendAgain() {
    setBusy(true); setError("");
    try {
      const result = await resend(email, username, password);
      setSeconds(300); setResendIn(60);
      setNotice(result.delivery === "email" ? "Đã gửi mã xác nhận mới đến email."
        : "Chưa cấu hình gửi email. Mã mới chỉ được ghi trong log backend; chạy: docker compose logs backend");
    }
    catch (e) { showError(e); } finally { setBusy(false); }
  }
  const remaining = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  return <div className="login-page">
    <form className="login-card" onSubmit={submit}>
      <div className="login-logo"><PandaLogo size={42} /><b>PandaCode</b></div>
      <h1>{tab === "login" ? "Đăng nhập PandaCode" : "Tạo tài khoản PandaCode"}</h1>
      <div className="tab-row"><button type="button" className={tab === "login" ? "selected" : ""} onClick={() => { setTab("login"); setError(""); }}>Đăng nhập</button><button type="button" className={tab === "register" ? "selected" : ""} onClick={() => { setTab("register"); setError(""); }}>Đăng ký</button></div>
      {tab === "login" ? <>
        <label htmlFor="identifier">Email hoặc tên đăng nhập</label><div className="password-field"><UserRound size={17} /><input id="identifier" autoComplete="username" value={identifier} onChange={e => setIdentifier(e.target.value)} required /></div>
        <label htmlFor="password">Mật khẩu</label><div className="password-field"><LockKeyhole size={17} /><input id="password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></div>
      </> : <>
        {!awaitingCode ? <>
          <label htmlFor="email">Email</label><div className="password-field"><Mail size={17} /><input id="email" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required /></div>
          <label htmlFor="new-username">Tên đăng nhập</label><div className="password-field"><UserRound size={17} /><input id="new-username" autoComplete="username" pattern="[a-z0-9_]{3,32}" title="3–32 ký tự: a-z, 0-9, dấu gạch dưới" value={username} onChange={e => setUsername(e.target.value.toLowerCase())} required /></div>
          <label htmlFor="new-password">Mật khẩu (ít nhất 8 ký tự)</label><div className="password-field"><LockKeyhole size={17} /><input id="new-password" type="password" autoComplete="new-password" minLength={8} value={password} onChange={e => setPassword(e.target.value)} required /></div>
        </> : <><label htmlFor="code">Mã xác nhận · còn hiệu lực {remaining}</label><input id="code" className="login-code-input" type="text" inputMode="numeric" autoComplete="one-time-code" autoFocus pattern="[0-9]{6}" maxLength={6} placeholder="Nhập 6 chữ số" aria-label="Mã xác nhận gồm 6 chữ số" value={code} onChange={e => setCode(e.target.value.replace(/\D/g, ""))} required />{code.length > 0 && code.length < 6 && <small>Nhập đủ 6 chữ số.</small>}<button type="button" className="secondary-button full-button" disabled={busy || resendIn > 0} onClick={() => void sendAgain()}>{resendIn ? `Gửi lại mã sau ${resendIn}s` : "Gửi lại mã"}</button></>}
      </>}
      {notice && <div className="success-message">{notice}</div>}{error && <div className="form-error">{error}</div>}
      <button className="primary-button full-button" disabled={busy || (tab === "register" && awaitingCode && (seconds === 0 || code.length !== 6))}>{busy ? "Đang xử lý..." : tab === "login" ? "Đăng nhập" : awaitingCode ? "Xác nhận và tạo tài khoản" : "Gửi mã xác nhận"}</button>
      {tab === "login" && googleClientId && <div className="google-login"><div id="google-login-button" /></div>}
    </form>
  </div>;
}
