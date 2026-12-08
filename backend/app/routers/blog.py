import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictInt
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, defer

from app.database import get_db
from app.discussion_models import BlogPost, BlogVote, Comment
from app.models import User, utcnow


class BlogInput(BaseModel):
    title: str | None = None
    body_md: str | None = None
    tags: list[str] | None = None
    published: bool | None = None


class VoteInput(BaseModel):
    value: StrictInt


def begin_write(db):
    # Giữ phép đọc phiếu cũ và cập nhật điểm trong cùng giao dịch SQLite.
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


def visible_post(db, post_id, user, admin):
    post = db.get(BlogPost, post_id)
    if not post or not (post.published or post.author_id == user.id or admin):
        raise HTTPException(404, "Không tìm thấy bài viết.")
    return post


def apply_changes(post, data):
    if data.title is not None:
        post.title = data.title.strip()
    if data.body_md is not None:
        post.body_md = data.body_md
    if data.published is not None:
        post.published = data.published
    if data.tags is not None:
        post.tags_json = json.dumps(list(dict.fromkeys(t.strip() for t in data.tags if t.strip())), ensure_ascii=False)
    if not post.title or (post.published and not post.body_md.strip()):
        raise HTTPException(422, "Cần có tiêu đề và nội dung khi đăng bài.")
    if len(post.body_md) > 100_000:
        raise HTTPException(422, "Bài viết không được vượt quá 100.000 ký tự.")
    post.updated_at = utcnow()


def summary(post, username, user, admin):
    return {"id": post.id, "author": username, "title": post.title, "tags": json.loads(post.tags_json),
            "published": post.published, "score": post.score, "created_at": post.created_at,
            "updated_at": post.updated_at, "can_edit": admin or post.author_id == user.id}


def build_router(current_user, require_admin, can_view, is_admin):
    router = APIRouter(prefix="/api/blogs")

    def editable(db, post_id, user):
        begin_write(db)
        admin = is_admin(user)
        post = visible_post(db, post_id, user, admin)
        if not admin and post.author_id != user.id:
            raise HTTPException(403, "Bạn không có quyền thay đổi bài viết này.")
        return post

    @router.get("")
    def list_posts(sort: Literal["new", "top"] = "new", cursor: int | None = None,
                   author: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
        admin = is_admin(user)
        query = select(BlogPost, User.username).join(User, User.id == BlogPost.author_id).options(defer(BlogPost.body_md))
        if not admin:
            query = query.where(or_(BlogPost.published.is_(True), BlogPost.author_id == user.id))
        if author:
            query = query.where(User.username == author)
        if sort == "top":
            if cursor is not None:
                last = visible_post(db, cursor, user, admin)
                query = query.where(or_(BlogPost.score < last.score,
                    (BlogPost.score == last.score) & (BlogPost.id < cursor)))
            query = query.order_by(BlogPost.score.desc())
        elif cursor is not None:
            query = query.where(BlogPost.id < cursor)
        rows = db.execute(query.order_by(BlogPost.id.desc()).limit(21)).all()
        return {"items": [summary(p, name, user, admin) for p, name in rows[:20]],
                "next_cursor": rows[19][0].id if len(rows) > 20 else None}

    @router.post("", status_code=201)
    def create(data: BlogInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
        post = BlogPost(author_id=user.id, title="", body_md="", published=False)
        apply_changes(post, data)
        db.add(post)
        db.commit()
        return {"id": post.id}

    @router.get("/{post_id}")
    def read(post_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        admin = is_admin(user)
        post = visible_post(db, post_id, user, admin)
        vote = db.get(BlogVote, (post.id, user.id))
        return {**summary(post, db.get(User, post.author_id).username, user, admin),
                "body_md": post.body_md, "my_vote": vote.value if vote else 0}

    @router.patch("/{post_id}")
    def edit(post_id: int, data: BlogInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
        post = editable(db, post_id, user)
        apply_changes(post, data)
        db.commit()
        return {"id": post.id}

    @router.delete("/{post_id}", status_code=204)
    def remove(post_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        post = editable(db, post_id, user)
        db.execute(delete(Comment).where(Comment.target_type == "blog", Comment.target_id == post.id))
        db.execute(delete(BlogVote).where(BlogVote.post_id == post.id))
        db.delete(post)
        db.commit()

    @router.post("/{post_id}/vote")
    def vote(post_id: int, data: VoteInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
        if data.value not in (-1, 1):
            raise HTTPException(422, "Phiếu bầu phải là +1 hoặc -1.")
        begin_write(db)
        post = visible_post(db, post_id, user, is_admin(user))
        previous = db.get(BlogVote, (post.id, user.id))
        old = previous.value if previous else 0
        value = 0 if data.value == old else data.value
        if not previous:
            db.add(BlogVote(post_id=post.id, user_id=user.id, value=value))
        elif value:
            previous.value = value
        else:
            db.delete(previous)
        post.score += value - old
        db.commit()
        return {"my_vote": value, "score": post.score}

    return router
