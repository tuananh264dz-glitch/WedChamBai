import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { getBlogs } from "../lib/api";
import type { BlogSummary } from "../lib/types";
import "../components/Discussion.css";

export default function BlogsPage() {
  const [params] = useSearchParams();
  const author = params.get("author") ?? "";
  const sort = params.get("sort") === "top" ? "top" : "new";
  const query = author ? "&author=" + encodeURIComponent(author) : "";
  return <section className="blog-shell">
    <div className="blog-heading">
      <h1>{author ? "Blog của " + author : "Blog"}</h1>
      <Link className="primary-button" to="/blogs/new"><Plus size={16} /> Tạo blog mới</Link>
    </div>
    <nav className="talk-actions">
      <Link aria-current={sort === "new" ? "page" : undefined} to={`?sort=new${query}`}>Mới</Link>
      <Link aria-current={sort === "top" ? "page" : undefined} to={`?sort=top${query}`}>Hay nhất</Link>
      {author && <Link to="/blogs">Tất cả tác giả</Link>}
    </nav>
    <Posts key={sort + ":" + author} author={author} sort={sort} />
  </section>;
}

function Posts({ author, sort }: { author: string; sort: "new" | "top" }) {
  const [items, setItems] = useState<BlogSummary[]>([]);
  const [cursor, setCursor] = useState<number>();
  const [next, setNext] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    getBlogs(sort, author, cursor).then(page => {
      if (!active) return;
      setItems(old => cursor ? [...old, ...page.items] : page.items);
      setNext(page.next_cursor);
    }).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [author, sort, cursor]);
  return <>
    {items.map(post => <article key={post.id} className="blog-entry">
      <div className="blog-score"><b>{post.score}</b> điểm</div>
      <div><h2><Link to={`/blogs/${post.id}`}>{post.title}</Link></h2>
        <div className="talk-actions">
          {!post.published && <strong>Bản nháp</strong>}
          <Link to={`/blogs?author=${encodeURIComponent(post.author)}`}>{post.author}</Link>
          <small>{post.created_at.slice(0, 10).split("-").reverse().join("/")}</small>
          {post.tags.map(t => <span key={t} className="blog-tag">{t}</span>)}
        </div>
      </div>
    </article>)}
    {error && <p role="alert" className="form-error">{error}</p>}
    {loading ? <p>Đang tải bài viết…</p> : !items.length && !error ? <p>Chưa có bài viết.</p> :
      next && <button className="secondary-button" onClick={() => setCursor(next)}>Xem thêm bài viết</button>}
  </>;
}
