import { useEffect, useState, type FormEvent } from "react";
import { LockKeyhole, Mail, UserRound } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useNavigate } from "react-router-dom";
import PandaLogo from "../components/PandaLogo";

const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
type GoogleWindow = Window & {
  google?: { accounts: { id: {
    initialize: (options: { client_id: string; callback: (response: { credential: string }) => void }) => void;
    renderButton: (element: HTMLElement, options: Record<string, string>) => void;
  } } };
};

export default function LoginPage() {
  const { signIn, register, googleSignIn } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"login" | "register">("login");
  const [identifier, setIdentifier] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [registered, setRegistered] = useState(false);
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

  function showError(e: unknown) { setError(e instanceof Error ? e.message : "Có lỗi xảy ra."); }
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      if (tab === "login") {
        const result = await signIn(identifier, password);
        navigate(result.must_change_password ? "/change-password" : "/problems");
      } else {
        if (newPassword !== confirmPassword) {
          setError("Mật khẩu xác nhận không khớp.");
          return;
        }
        const result = await register(fullName, email, username, newPassword);
        setRegistered(true); setNotice(result.message);
      }
    } catch (e) { showError(e); }
    finally { setBusy(false); }
  }

  return <div className="login-page">
    <form className="login-card" onSubmit={submit}>
      <div className="login-logo"><PandaLogo size={42} /><b>PandaCode</b></div>
      <h1>{tab === "login" ? "Đăng nhập PandaCode" : "Tạo tài khoản PandaCode"}</h1>
      <div className="tab-row">
        <button type="button" className={tab === "login" ? "selected" : ""} onClick={() => { setTab("login"); setError(""); setNotice(""); }}>Đăng nhập</button>
        <button type="button" className={tab === "register" ? "selected" : ""} onClick={() => { setTab("register"); setError(""); setNotice(""); }}>Tạo tài khoản</button>
      </div>
      {googleClientId ? <>
        <div className="google-login"><div id="google-login-button" /></div>
        <div className="login-divider"><span>hoặc dùng tài khoản PandaCode</span></div>
      </> : null}
      {tab === "login" ? <>
        <label htmlFor="identifier">Email hoặc tên đăng nhập</label>
        <div className="password-field"><UserRound size={17} /><input id="identifier" autoComplete="username" value={identifier} onChange={e => setIdentifier(e.target.value)} required /></div>
        <label htmlFor="password">Mật khẩu</label>
        <div className="password-field"><LockKeyhole size={17} /><input id="password" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></div>
      </> : registered ? <p className="success-message" role="status">{notice}</p> : <>
        <label htmlFor="full-name">Họ và tên</label>
        <div className="password-field"><UserRound size={17} /><input id="full-name" autoComplete="name" maxLength={80} value={fullName} onChange={e => setFullName(e.target.value)} required /></div>
        <label htmlFor="email">Email</label>
        <div className="password-field"><Mail size={17} /><input id="email" type="email" autoComplete="email" maxLength={254} value={email} onChange={e => setEmail(e.target.value.trim())} required /></div>
        <label htmlFor="new-username">Tên đăng nhập</label>
        <div className="password-field"><UserRound size={17} /><input id="new-username" autoComplete="username" pattern="[a-z0-9_]{3,32}" title="3–32 ký tự: a-z, 0-9, dấu gạch dưới" maxLength={32} value={username} onChange={e => setUsername(e.target.value.toLowerCase())} required /></div>
        <label htmlFor="new-password">Mật khẩu (ít nhất 8 ký tự)</label>
        <div className="password-field"><LockKeyhole size={17} /><input id="new-password" type="password" autoComplete="new-password" minLength={8} maxLength={72} value={newPassword} onChange={e => setNewPassword(e.target.value)} required /></div>
        <label htmlFor="confirm-password">Nhập lại mật khẩu</label>
        <div className="password-field"><LockKeyhole size={17} /><input id="confirm-password" type="password" autoComplete="new-password" minLength={8} maxLength={72} value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} required /></div>
      </>}
      {notice && tab === "login" && <div className="success-message" role="status">{notice}</div>}
      {error && <div className="form-error" role="alert">{error}</div>}
      {!registered || tab === "login" ? <button className="primary-button full-button" disabled={busy}>{busy ? (tab === "login" ? "Đang đăng nhập..." : "Đang tạo tài khoản...") : tab === "login" ? "Đăng nhập" : "Tạo tài khoản"}</button> : <button type="button" className="secondary-button full-button" onClick={() => { setTab("login"); setRegistered(false); setNotice(""); }}>Về đăng nhập</button>}
    </form>
  </div>;
}
