import { MessagesSquare } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { deleteComment, editComment, getComments, postComment } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { CommentItem, CommentTarget } from "../lib/types";
import Markdown from "./Markdown";
import MarkdownEditor from "./MarkdownEditor";

type Target = { targetType: CommentTarget; targetId: number };
type Action = { id: number; edit: boolean };
const message = (reason: unknown) => reason instanceof Error ? reason.message : "Không thể cập nhật bình luận.";
const dateOf = (date: string) => new Date(/[Z+]|-\d\d:\d\d$/.test(date) ? date : date + "Z");

function Composer({ original, onSave, cancel }: {
  original?: CommentItem; onSave: (body: string, spoiler: boolean) => Promise<void>; cancel?: () => void;
}) {
  const [body, setBody] = useState(original?.body_md ?? "");
  const [spoiler, setSpoiler] = useState(original?.is_spoiler ?? false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const forced = body.includes("```");
  async function submit() {
    if (busy || !body.trim()) return;
    setBusy(true); setError("");
    try {
      await onSave(body, forced || spoiler);
      setBody(""); setSpoiler(false);
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }
  return <fieldset className="talk-composer" disabled={busy}>
    <MarkdownEditor value={body} onChange={setBody} />
    <div className="talk-actions">
      <label><input type="checkbox" checked={forced || spoiler} disabled={forced} onChange={e => setSpoiler(e.target.checked)} /> Chứa spoiler</label>
      {cancel && <button type="button" onClick={cancel}>Hủy</button>}
      <button type="button" className="primary-button" disabled={!body.trim()} onClick={submit}>
        {busy ? "Đang lưu…" : original ? "Lưu thay đổi" : cancel ? "Gửi trả lời" : "Gửi bình luận"}
      </button>
    </div>
    {error && <p role="alert" className="form-error">{error}</p>}
  </fieldset>;
}

function Body({ item }: { item: CommentItem }) {
  const [shown, setShown] = useState(false);
  if (item.deleted) return <p className="muted">[đã xóa]</p>;
  const hidden = item.is_spoiler && !shown;
  return <div className="talk-content">
    {hidden && <button type="button" className="secondary-button" onClick={() => setShown(true)}>Hiện spoiler</button>}
    <div className={hidden ? "talk-hidden" : ""} inert={hidden}><Markdown>{item.body_md}</Markdown></div>
  </div>;
}

export default function Comments(props: Target) {
  return <Thread key={props.targetType + props.targetId} {...props} />;
}

function Thread({ targetType, targetId }: Target) {
  const { user } = useAuth();
  const [reporting, setReporting] = useState(false);
  const [items, setItems] = useState<CommentItem[]>([]);
  const [cursor, setCursor] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState<Action>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    getComments(targetType, targetId).then(page => {
      if (active) { setItems(page.items); setCursor(page.next_cursor); }
    }).catch(e => { if (active) setError(message(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [targetType, targetId]);

  const rows = useMemo(() => {
    const children = new Map<number | null, CommentItem[]>();
    for (const item of items) {
      if (!children.has(item.parent_id)) children.set(item.parent_id, []);
      children.get(item.parent_id)!.push(item);
    }
    const stack = (children.get(null) ?? []).sort((a, b) => a.id - b.id).map(item => ({ item, depth: 0 }));
    const result: typeof stack = [];
    while (stack.length) {
      const row = stack.pop()!;
      result.push(row);
      const replies = children.get(row.item.id) ?? [];
      for (let i = replies.length - 1; i >= 0; i--) stack.push({ item: replies[i], depth: Math.min(3, row.depth + 1) });
    }
    return result;
  }, [items]);

  async function more() {
    if (!cursor || loading) return;
    setLoading(true); setError("");
    try {
      const page = await getComments(targetType, targetId, cursor);
      setItems(old => [...old, ...page.items]); setCursor(page.next_cursor);
    } catch (e) { setError(message(e)); } finally { setLoading(false); }
  }
  function replace(item: CommentItem) {
    setItems(old => old.map(c => c.id === item.id ? item : c));
  }
  async function remove(item: CommentItem) {
    if (!window.confirm("Xóa bình luận này? Các trả lời sẽ được giữ lại.")) return;
    setError("");
    try {
      await deleteComment(item.id);
      replace({ ...item, deleted: true, body_md: "[đã xóa]", is_spoiler: false });
      setAction(undefined);
    } catch (e) { setError(message(e)); }
  }
  async function add(parent: number | null, body: string, spoiler: boolean) {
    const item = await postComment(targetType, targetId, parent, body, spoiler);
    setItems(old => [...old, item]);
    if (parent != null) setAction(undefined);
  }
  return <section className="talk-thread">
    {targetType === "problem" ? <>
      <div className="comment-head"><h2><MessagesSquare size={28} /> Bình luận</h2>
        <a className="primary-button" href="#new-comment" title="Báo cáo bằng bình luận công khai" onClick={() => setReporting(true)}>Báo cáo vấn đề</a>
      </div>
      <details className="comment-guide"><summary>Hãy đọc <u>nội quy</u> trước khi bình luận.</summary>
        Trao đổi lịch sự, không đăng thông tin cá nhân. Đánh dấu spoiler khi chia sẻ lời giải.
      </details>
      {!loading && !error && !items.length && <p className="no-comments">Không có bình luận tại thời điểm này.</p>}
    </> : <><h2>Bình luận</h2>{(!loading || items.length > 0) && <Composer onSave={(body, spoiler) => add(null, body, spoiler)} />}</>}
    {error && <p role="alert" className="form-error">{error}</p>}
    {rows.map(({ item, depth }) => {
      const own = user?.username === item.username;
      const created = dateOf(item.created_at);
      const editable = user?.is_admin || (own && Date.now() - created.getTime() < 900000);
      return <article className="talk-row" id={`comment-${item.id}`} key={item.id} style={{ marginInlineStart: `min(${depth * 24}px, ${depth * 4}vw)` }}>
        <div className="talk-actions">
          <Link to={`/user/${encodeURIComponent(item.username)}`}><b>{item.username}</b></Link>
          <small>{created.toLocaleString("vi-VN")}{item.edited_at && !item.deleted && " · đã sửa"}</small>
          {item.parent_id && <a href={`#comment-${item.parent_id}`}>↩ #{item.parent_id}</a>}
        </div>
        <Body key={item.edited_at ?? "original"} item={item} />
        <div className="talk-actions">
          <button type="button" onClick={() => setAction({ id: item.id, edit: false })}>Trả lời</button>
          {!item.deleted && editable && <button type="button" onClick={() => setAction({ id: item.id, edit: true })}>Sửa</button>}
          {!item.deleted && (own || user?.is_admin) && <button type="button" onClick={() => remove(item)}>Xóa</button>}
        </div>
        {action?.id === item.id && <Composer key={String(action.edit)} original={action.edit ? item : undefined}
          cancel={() => setAction(undefined)} onSave={async (body, spoiler) => {
            if (action.edit) { replace(await editComment(item.id, body, spoiler)); setAction(undefined); }
            else await add(item.id, body, spoiler);
          }} />}
      </article>;
    })}
    {loading ? <p>Đang tải bình luận…</p> : cursor && <button className="secondary-button" onClick={more}>Xem thêm bình luận</button>}
    {targetType === "problem" && <div id="new-comment">
      <h3>Bình luận mới</h3>
      {reporting && <p role="status">Hãy mô tả lỗi đề bài và ví dụ gặp lỗi. Báo cáo sẽ được đăng công khai dưới dạng bình luận. <button type="button" onClick={() => setReporting(false)}>Hủy báo cáo</button></p>}
      <Composer onSave={async (body, spoiler) => {
        await add(null, reporting ? "**Báo cáo vấn đề:** " + body : body, spoiler);
        setReporting(false);
      }} />
    </div>}
  </section>;
}
