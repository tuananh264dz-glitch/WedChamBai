import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Building2, GraduationCap, UserCheck, UserPlus, X } from "lucide-react";
import { getConnections, setFollowing } from "../../lib/api";
import { ratingColor } from "../../lib/rating";
import type { ProfilePerson, ProfileSummary } from "../../lib/types";
import { countryName } from "./ProfileFieldsForm";

type Kind = "followers" | "following";
const flag = (code: string) => Array.from(code, letter => String.fromCodePoint(127397 + letter.charCodeAt(0))).join("");
const color = (rating: number | null) => rating == null ? "inherit" : ratingColor(rating);

function Connections({ name, kind, close }: { name: string; kind: Kind; close: () => void }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ items: ProfilePerson[]; more: boolean }>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setData(undefined); setError("");
    getConnections(name, kind, page).then(result => { if (active) setData(result); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [name, kind, page]);
  return <section className="pf-connections">
    <div className="pf-row"><b>{kind === "followers" ? "Người theo dõi" : "Đang theo dõi"}</b>
      <button aria-label="Đóng danh sách" onClick={close}><X size={16} /></button></div>
    {!data ? <p>{error || "Đang tải…"}</p> : <>
      {!data.items.length && <p>Danh sách trống.</p>}
      {data.items.map(u => <Link key={u.username} className="pf-person" to={`/user/${encodeURIComponent(u.username)}`}>
        {u.avatar_url ? <img alt="" src={u.avatar_url} /> : <span>{u.username[0].toUpperCase()}</span>}
        <b style={{ color: color(u.rating) }}>{u.username}</b>{u.display_name !== u.username && u.display_name}
        <small>{u.rating ?? "—"}</small>
      </Link>)}
      {(page > 1 || data.more) && <div className="pf-row">
        <button disabled={page === 1} onClick={() => setPage(page - 1)}>Trước</button> Trang {page}
        <button disabled={!data.more} onClick={() => setPage(page + 1)}>Sau</button>
      </div>}
    </>}
  </section>;
}

export default function ProfileHeader({ profile: p, own }: { profile: ProfileSummary; own: boolean }) {
  const [following, setState] = useState(p.is_following);
  const [count, setCount] = useState(p.followers_count);
  const [kind, setKind] = useState<Kind>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function toggle() {
    if (busy) return;
    setBusy(true); setError(""); setState(!following); setCount(count + (following ? -1 : 1));
    try {
      const saved = await setFollowing(p.username, !following);
      setState(saved.is_following); setCount(saved.followers_count);
    } catch (e) {
      setState(following); setCount(count);
      setError(e instanceof Error ? e.message : "Không thể thay đổi theo dõi.");
    } finally { setBusy(false); }
  }
  return <div className="pf-header">
    <div className="pf-row">
      {!own && <button disabled={busy} onClick={toggle} aria-pressed={following}>
        {following ? <UserCheck size={16} /> : <UserPlus size={16} />}{following ? "Bỏ theo dõi" : "Theo dõi"}
      </button>}
    </div>
    <div className="pf-row pf-details">
      {p.country && <span>{flag(p.country)} {countryName(p.country)}</span>}
      {p.school && <span><GraduationCap size={16} /> {p.school}</span>}
      {p.organization && <span><Building2 size={15} /> {p.organization}</span>}
    </div>
    <div className="pf-row">
      <button onClick={() => setKind(kind === "followers" ? undefined : "followers")}><b>{count}</b> người theo dõi</button>
      <button onClick={() => setKind(kind === "following" ? undefined : "following")}>Đang theo dõi <b>{p.following_count}</b></button>
    </div>
    {error && <p role="alert" className="form-error">{error}</p>}
    {kind && <Connections key={kind + count} kind={kind} name={p.username} close={() => setKind(undefined)} />}
  </div>;
}
