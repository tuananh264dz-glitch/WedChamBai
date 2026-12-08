import { useEffect, useState, type FormEvent } from "react";
import { ImagePlus, KeyRound, Palette, Save, UserRound } from "lucide-react";
import Loading from "../components/Loading";
import PageHeading from "../components/PageHeading";
import ProfileFieldsForm from "../components/profile/ProfileFieldsForm";
import { changePassword, confirmEmailVerification, getAppearanceSettings, getProfile, requestEmailVerification, saveBackgroundPreset, saveProfile, uploadBackgroundImage, uploadProfileAvatar } from "../lib/api";
import { useAuth } from "../lib/auth";
import { applyAppearance, notifyAppearanceChanged } from "../lib/appearance";
import type { AppearanceSettings, ProfileSummary } from "../lib/types";
import "./SettingsPage.css";

const presetNames: { id: AppearanceSettings["background_preset"]; title: string; description: string }[] = [
  { id: "bamboo-gradient", title: "Xanh tre", description: "Nền gradient xanh nhẹ, dễ đọc." },
  { id: "bamboo-forest", title: "Rừng tre", description: "Hình rừng tre SVG tạo sẵn." },
  { id: "night", title: "Đêm", description: "Nền tối xanh rêu." },
];

function readableError(value: unknown) {
  if (value instanceof Error) return value.message;
  if (typeof value === "string") return value;
  try { return JSON.stringify(value); } catch { return "Đã xảy ra lỗi không xác định."; }
}

export default function SettingsPage() {
  const { user, refresh } = useAuth();
  const [profile, setProfile] = useState<ProfileSummary | null>(null);
  const [appearance, setAppearance] = useState<AppearanceSettings | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [bio, setBio] = useState("");
  const [extra, setExtra] = useState({ country: "", school: "", organization: "" });
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [verificationSent, setVerificationSent] = useState(false);

  useEffect(() => {
    Promise.all([getProfile(), getAppearanceSettings()]).then(([summary, settings]) => {
      setProfile(summary); setDisplayName(summary.display_name); setEmail(summary.email ?? ""); setBio(summary.bio);
      setExtra({ country: summary.country ?? "", school: summary.school ?? "", organization: summary.organization ?? "" });
      setAppearance(settings); applyAppearance(settings);
    }).catch(reason => setError(readableError(reason))).finally(() => setLoading(false));
  }, []);

  async function saveProfileForm(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setSuccess("");
    try {
      const saved = await saveProfile({ display_name: displayName, email, bio, ...extra });
      setExtra({ country: saved.country ?? "", school: saved.school ?? "", organization: saved.organization ?? "" });
      setProfile(current => current ? { ...current, ...saved } : current);
      if (saved.email !== user?.email) setVerificationSent(false);
      window.dispatchEvent(new Event("pandacode-profile-updated"));
      setSuccess("Đã lưu thông tin hồ sơ.");
    } catch (reason) { setError(readableError(reason)); }
    finally { setBusy(false); }
  }

  async function sendVerification() {
    setBusy(true); setError(""); setSuccess("");
    try { const result = await requestEmailVerification(); setVerificationSent(true); setSuccess(result.message); }
    catch (reason) { setError(readableError(reason)); } finally { setBusy(false); }
  }

  async function confirmVerification(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setSuccess("");
    try { await confirmEmailVerification(email, verificationCode); await refresh(); setVerificationSent(false); setVerificationCode(""); setSuccess("Email đã được xác thực."); }
    catch (reason) { setError(readableError(reason)); } finally { setBusy(false); }
  }

  async function savePasswordForm(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setSuccess("");
    try {
      const result = await changePassword(currentPassword, newPassword);
      setCurrentPassword(""); setNewPassword(""); setSuccess(result.message);
    } catch (reason) { setError(readableError(reason)); }
    finally { setBusy(false); }
  }

  async function chooseAvatar(file?: File) {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) { setError("Ảnh đại diện tối đa 2 MB."); return; }
    setBusy(true); setError(""); setSuccess("");
    try {
      const result = await uploadProfileAvatar(file);
      setProfile(current => current ? { ...current, avatar_url: result.avatar_url } : current);
      window.dispatchEvent(new Event("pandacode-profile-updated"));
      setSuccess("Đã cập nhật ảnh đại diện WebP (tối đa 256 px).");
    } catch (reason) { setError(readableError(reason)); }
    finally { setBusy(false); }
  }

  async function choosePreset(preset: AppearanceSettings["background_preset"]) {
    if (!appearance || busy) return;
    setBusy(true); setError(""); setSuccess("");
    try {
      const result = await saveBackgroundPreset(preset);
      setAppearance(result); applyAppearance(result); notifyAppearanceChanged(); setSuccess("Đã lưu nền giao diện.");
    } catch (reason) { setError(readableError(reason)); }
    finally { setBusy(false); }
  }

  async function chooseBackground(file?: File) {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) { setError("Ảnh nền tối đa 2 MB."); return; }
    setBusy(true); setError(""); setSuccess("");
    try {
      const result = await uploadBackgroundImage(file);
      setAppearance(result); applyAppearance(result); notifyAppearanceChanged(); setSuccess("Đã nén và lưu ảnh nền WebP (rộng tối đa 1920 px).");
    } catch (reason) { setError(readableError(reason)); }
    finally { setBusy(false); }
  }

  if (loading) return <Loading />;
  if (!profile || !appearance) return <div className="error-card">Không tải được cài đặt: {error || "Thiếu dữ liệu hồ sơ."}</div>;

  return <>
    <PageHeading title="Cài đặt" subtitle="Chỉnh sửa hồ sơ và giao diện PandaCode." />
    {error && <div className="form-error settings-message">{error}</div>}
    {success && <div className="form-success settings-message">{success}</div>}

    <section className="panel settings-section" id="profile">
      <h2><UserRound size={19} /> Hồ sơ</h2>
      <div className="settings-avatar-row">
        <div className="profile-avatar">{profile.avatar_url ? <img src={profile.avatar_url} alt="Ảnh đại diện hiện tại" /> : displayName.slice(0, 1) || "A"}</div>
        <label className="secondary-button settings-file-button"><ImagePlus size={16} /> Tải ảnh đại diện
          <input type="file" accept="image/*" disabled={busy} onChange={event => { void chooseAvatar(event.target.files?.[0]); event.currentTarget.value = ""; }} />
        </label>
        <small>PNG, JPEG hoặc WebP · tối đa 2 MB · tự nén WebP, cạnh tối đa 256 px.</small>
      </div>
      <form className="settings-profile-form" onSubmit={event => void saveProfileForm(event)}>
        <label>Tên hiển thị<input required maxLength={80} value={displayName} onChange={event => setDisplayName(event.target.value)} /></label>
        <label>Email<input type="email" maxLength={254} value={email} onChange={event => setEmail(event.target.value)} placeholder="ten@example.com" /></label>
        {email && user?.email !== email.toLowerCase() && <div className="email-verification"><p>Email chưa được xác thực. Chỉ email đã xác thực mới có thể nhận quyền admin.</p>{!verificationSent ? <button type="button" className="secondary-button" disabled={busy} onClick={() => void sendVerification()}>Gửi mã xác nhận</button> : <form onSubmit={event => void confirmVerification(event)}><input aria-label="Mã xác nhận email" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={verificationCode} onChange={event => setVerificationCode(event.target.value.replace(/\D/g, ""))} required /><button className="secondary-button" disabled={busy}>Xác nhận email</button></form>}</div>}
        <ProfileFieldsForm value={extra} change={setExtra} />
        <label>Giới thiệu<textarea rows={4} maxLength={1000} value={bio} onChange={event => setBio(event.target.value)} placeholder="Viết vài dòng về bạn..." /></label>
        <button className="primary-button" disabled={busy}><Save size={15} /> Lưu hồ sơ</button>
      </form>
    </section>

    <section className="panel settings-section">
      <h2><KeyRound size={19} /> Mật khẩu</h2>
      <form className="settings-profile-form" onSubmit={event => void savePasswordForm(event)}>
        <label>Mật khẩu hiện tại<input required type="password" autoComplete="current-password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)} /></label>
        <label>Mật khẩu mới<input required minLength={8} type="password" autoComplete="new-password" value={newPassword} onChange={event => setNewPassword(event.target.value)} /></label>
        <button className="primary-button" disabled={busy}><KeyRound size={15} /> Đổi mật khẩu</button>
      </form>
    </section>

    <section className="panel settings-section">
      <h2><Palette size={19} /> Hình nền</h2>
      <div className="background-presets">
        {user?.is_admin && presetNames.map(preset => <button type="button" key={preset.id} disabled={busy}
          className={`background-choice background-${preset.id} ${appearance.background_preset === preset.id ? "selected" : ""}`}
          onClick={() => void choosePreset(preset.id)}><span>{preset.title}</span><small>{preset.description}</small></button>)}
        {appearance.background_url && <div className={`background-choice background-custom ${appearance.background_preset === "custom" ? "selected" : ""}`} style={{ backgroundImage: `linear-gradient(0deg, rgb(10 20 13 / 74%), transparent), url("${appearance.background_url}")` }}><span>Ảnh của tôi</span><small>Ảnh đã tải lên</small></div>}
      </div>
      {user?.is_admin && <label className="secondary-button settings-file-button background-upload"><ImagePlus size={16} /> Tải ảnh nền của tôi
        <input type="file" accept="image/*" disabled={busy} onChange={event => { void chooseBackground(event.target.files?.[0]); event.currentTarget.value = ""; }} />
      </label>}
      <small className="settings-hint">PNG, JPEG hoặc WebP · tối đa 2 MB · tự nén WebP, rộng tối đa 1920 px. Nền được lưu trong cài đặt tài khoản.</small>
    </section>
  </>;
}
