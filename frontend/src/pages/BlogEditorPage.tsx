import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import MarkdownEditor from "../components/MarkdownEditor";
import { getBlog, saveBlog } from "../lib/api";

export default function BlogEditorPage() {
  const { id } = useParams();
  return <Editor key={id ?? "new"} id={id === undefined ? undefined : Number(id)} />;
}

function Editor({ id }: { id?: number }) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [tags, setTags] = useState("");
  const [ready, setReady] = useState(id === undefined);
  const [busy, setBusy] = useState(false);
  const [published, setPublished] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  useEffect(() => {
    if (id === undefined) return;
    let active = true;
    getBlog(id).then(post => {
      if (!active) return;
      if (!post.can_edit) { setError("Bạn không có quyền sửa bài viết này."); return; }
      setTitle(post.title); setBody(post.body_md); setTags(post.tags.join(", "));
      setPublished(post.published); setReady(true);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [id]);
  async function save(publish: boolean) {
    if (busy) return;
    setBusy(true); setError("");
    try {
      const post = await saveBlog({ title, body_md: body, tags: tags.split(","), published: publish }, id);
      navigate(`/blogs/${post.id}`, { replace: true });
    } catch (e) { setError(e instanceof Error ? e.message : "Không thể lưu bài viết."); }
    finally { setBusy(false); }
  }
  if (!ready) return <p>{error || "Đang tải bài viết…"}</p>;
  return <section className="blog-shell">
    <Link to={id ? `/blogs/${id}` : "/blogs"}>← Quay lại</Link>
    <h1>{id ? "Chỉnh sửa bài viết" : "Tạo blog mới"}</h1>
    <fieldset disabled={busy} className="talk-composer">
      <label>Tiêu đề<input type="text" value={title} onChange={e => setTitle(e.target.value)} /></label>
      <label>Thẻ (cách nhau bằng dấu phẩy)<input type="text" value={tags} onChange={e => setTags(e.target.value)} /></label>
      <MarkdownEditor blog value={body} onChange={setBody} />
      <div className="talk-actions">
        <button className="secondary-button" disabled={!title.trim()} onClick={() => save(false)}>{published ? "Chuyển về bản nháp" : "Lưu nháp"}</button>
        <button className="primary-button" disabled={!title.trim() || !body.trim()} onClick={() => save(true)}>{published ? "Cập nhật bài" : "Đăng bài"}</button>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
    </fieldset>
  </section>;
}
