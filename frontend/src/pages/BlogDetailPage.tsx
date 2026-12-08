import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowDown, ArrowUp } from "lucide-react";
import Comments from "../components/Comments";
import Markdown from "../components/Markdown";
import { deleteBlog, getBlog, voteBlog } from "../lib/api";
import type { BlogPost } from "../lib/types";

export default function BlogDetailPage() {
  const { id } = useParams();
  return <Post key={id} id={Number(id)} />;
}

function Post({ id }: { id: number }) {
  const [post, setPost] = useState<BlogPost>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  useEffect(() => {
    let active = true;
    getBlog(id).then(data => { if (active) setPost(data); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [id]);
  async function act(value: 1 | -1 | "delete") {
    if (busy || !post) return;
    if (value === "delete" && !window.confirm("Xóa bài viết và toàn bộ bình luận?")) return;
    setBusy(true); setError("");
    try {
      if (value === "delete") { await deleteBlog(id); navigate("/blogs", { replace: true }); }
      else setPost({ ...post, ...await voteBlog(id, value) });
    } catch (e) { setError(e instanceof Error ? e.message : "Không thể cập nhật bài viết."); }
    finally { setBusy(false); }
  }
  if (!post) return <p>{error || "Đang tải bài viết…"}</p>;
  return <div className="blog-shell">
    <Link to="/blogs">← Blog</Link>
    <article>
      <h1>{post.title}</h1>
      <div className="talk-actions">
        {!post.published && <strong>Bản nháp</strong>}
        <Link to={`/blogs?author=${encodeURIComponent(post.author)}`}>{post.author}</Link>
        {post.tags.map(tag => <span className="blog-tag" key={tag}>{tag}</span>)}
        {post.can_edit && <><Link to={`/blogs/${id}/edit`}>Chỉnh sửa</Link>
          <button disabled={busy} onClick={() => act("delete")}>Xóa bài</button></>}
      </div>
      <Markdown>{post.body_md}</Markdown>
      <div className="talk-actions">
        <button disabled={busy} aria-label="Tán thành" aria-pressed={post.my_vote === 1} onClick={() => act(1)}><ArrowUp size={17} /></button>
        <b aria-live="polite">{post.score} điểm</b>
        <button disabled={busy} aria-label="Phản đối" aria-pressed={post.my_vote === -1} onClick={() => act(-1)}><ArrowDown size={17} /></button>
      </div>
      {error && <p role="alert" className="form-error">{error}</p>}
    </article>
    <Comments targetType="blog" targetId={id} />
  </div>;
}
