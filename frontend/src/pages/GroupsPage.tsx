import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus, UsersRound } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { addGroupMember, createGroup, deleteGroup, getGroup, getGroups, leaveGroup, removeGroupMember, renameGroup } from "../lib/api";
import type { GroupDetails, GroupSummary } from "../lib/types";
import "./GroupsPage.css";

export default function GroupsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [group, setGroup] = useState<GroupDetails | null>(null);
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const canManage = group?.role === "owner" || group?.role === "admin";

  async function refresh() {
    setError("");
    if (id) {
      const details = await getGroup(Number(id));
      setGroup(details); setName(details.name);
    } else {
      setGroups(await getGroups()); setGroup(null);
    }
  }

  useEffect(() => { let active = true; setLoading(true); refresh().catch(e => active && setError(e instanceof Error ? e.message : "Không tải được nhóm.")).finally(() => active && setLoading(false)); return () => { active = false; }; }, [id]);

  async function run(action: () => Promise<unknown>, success?: string) {
    setBusy(true); setError(""); setMessage("");
    try { await action(); await refresh(); if (success) setMessage(success); }
    catch (e) { setError(e instanceof Error ? e.message : "Không thực hiện được thao tác nhóm."); }
    finally { setBusy(false); }
  }

  async function submitCreate(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { const created = await createGroup(name); navigate(`/groups/${created.id}`); }
    catch (e) { setError(e instanceof Error ? e.message : "Không tạo được nhóm."); }
    finally { setBusy(false); }
  }

  async function submitMember(event: FormEvent) {
    event.preventDefault();
    if (!group) return;
    await run(() => addGroupMember(group.id, username), `Đã thêm ${username} vào nhóm.`);
    setUsername("");
  }

  if (loading) return <Loading />;
  if (error && id && !group) return <><PageHeading title="Nhóm" /><div className="error-card">{error}</div></>;
  if (id && group) return <>
    <PageHeading title={group.name} subtitle={`${group.member_count} thành viên · chủ nhóm ${group.owner_username}`} actions={<Link className="secondary-button" to="/groups"><ArrowLeft size={16} /> Tất cả nhóm</Link>} />
    <div className="groups-layout">
      <section className="panel group-members"><h2><UsersRound size={19} /> Thành viên</h2>
        {canManage && <>
          <form className="group-rename" onSubmit={event => { event.preventDefault(); void run(() => renameGroup(group.id, name), "Đã đổi tên nhóm."); }}><input value={name} onChange={e => setName(e.target.value)} aria-label="Tên nhóm" /><button className="secondary-button" disabled={busy}>Đổi tên</button><button type="button" className="danger-button" disabled={busy} onClick={() => window.confirm("Xóa nhóm? Bài trong nhóm sẽ chuyển sang Riêng tư.") && void run(() => deleteGroup(group.id), undefined).then(() => navigate("/groups"))}>Xóa nhóm</button></form>
          <form className="group-add-member" onSubmit={submitMember}><input placeholder="Tên đăng nhập" value={username} onChange={e => setUsername(e.target.value)} required /><button className="primary-button" disabled={busy}><Plus size={16} /> Thêm thành viên</button></form>
        </>}
        <ul className="group-member-list">{group.members.map(member => <li key={member.username}><span><b>{member.display_name || member.username}</b><small>@{member.username} · {member.role === "owner" ? "Chủ nhóm" : "Thành viên"}</small></span>{canManage && member.role !== "owner" && <button className="danger-button" disabled={busy} onClick={() => void run(() => removeGroupMember(group.id, member.username), `Đã xóa ${member.username} khỏi nhóm.`)}>Xóa</button>}</li>)}</ul>
        {!canManage && <button className="secondary-button" disabled={busy} onClick={() => void run(() => leaveGroup(group.id), "Đã rời nhóm.").then(() => navigate("/groups"))}>Rời nhóm</button>}
      </section>
      <section className="panel group-problems"><h2>Bài trong nhóm</h2>{group.problems.length ? <ul>{group.problems.map(problem => <li key={problem.slug}><Link to={`/problem/${problem.slug}`}>{problem.title}</Link><small>{problem.slug}</small></li>)}</ul> : <p className="muted">Chưa có bài nào được giới hạn cho nhóm này.</p>}</section>
    </div>
    {error && <div className="form-error group-notice">{error}</div>}{message && <div className="form-success group-notice">{message}</div>}
  </>;

  return <>
    <PageHeading title="Nhóm của tôi" subtitle="Tạo nhóm, quản lý thành viên và xem bài được chia sẻ trong nhóm." />
    <div className="groups-layout">
      <section className="panel"><h2><UsersRound size={19} /> Tạo nhóm</h2><form className="group-create" onSubmit={submitCreate}><input value={name} onChange={e => setName(e.target.value)} placeholder="Tên nhóm" required maxLength={100} /><button className="primary-button" disabled={busy}><Plus size={16} /> Tạo nhóm</button></form>{error && <div className="form-error group-notice">{error}</div>}</section>
      <section className="panel"><h2>Danh sách nhóm</h2>{groups.length ? <ul className="group-card-list">{groups.map(item => <li key={item.id}><Link to={`/groups/${item.id}`}><b>{item.name}</b><small>{item.member_count} thành viên · {item.role === "owner" || item.role === "admin" ? "Bạn quản lý" : `chủ nhóm ${item.owner_username}`}</small></Link></li>)}</ul> : <p className="muted">Bạn chưa tham gia nhóm nào.</p>}</section>
    </div>
  </>;
}
