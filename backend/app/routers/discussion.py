from datetime import timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.discussion_models import Comment
from app.models import Problem, User, utcnow
from app.ratelimit import allow
from app.routers.blog import begin_write, visible_post

Target = Literal["problem", "blog"]


class CommentEdit(BaseModel):
    body_md: str | None = None
    is_spoiler: bool | None = None


class CommentInput(CommentEdit):
    target_type: Target
    target_id: int
    parent_id: int | None = None
    body_md: str


def set_body(comment, data):
    body = data.body_md if data.body_md is not None else comment.body_md
    if not body.strip() or len(body) > 10_000:
        raise HTTPException(422, "Bình luận phải có từ 1 đến 10.000 ký tự.")
    comment.body_md = body
    spoiler = data.is_spoiler if data.is_spoiler is not None else comment.is_spoiler
    comment.is_spoiler = bool(spoiler or "```" in body)


def payload(c, username):
    return {"id": c.id, "parent_id": c.parent_id, "username": username,
            "body_md": "[đã xóa]" if c.deleted else c.body_md, "is_spoiler": c.is_spoiler,
            "deleted": c.deleted, "created_at": c.created_at, "edited_at": c.edited_at}


def build_router(current_user, require_admin, can_view, is_admin):
    router = APIRouter(prefix="/api/comments")

    def check_target(db, kind, target_id, user):
        if kind == "blog":
            visible_post(db, target_id, user, is_admin(user))
        else:
            problem = db.get(Problem, target_id)
            if not problem or not can_view(user, problem, db):
                raise HTTPException(404, "Không tìm thấy bài tập.")

    def editable(db, comment_id, user, *, editing):
        begin_write(db)
        c = db.get(Comment, comment_id)
        if not c or c.deleted:
            raise HTTPException(404, "Không tìm thấy bình luận.")
        check_target(db, c.target_type, c.target_id, user)
        if not is_admin(user):
            if c.user_id != user.id:
                raise HTTPException(403, "Bạn không có quyền thay đổi bình luận này.")
            if editing and utcnow().replace(tzinfo=timezone.utc) >= c.created_at.replace(tzinfo=timezone.utc) + timedelta(minutes=15):
                raise HTTPException(403, "Chỉ được sửa bình luận trong 15 phút đầu.")
        return c

    @router.get("")
    def comments(target_type: Target, target_id: int, cursor: int | None = None,
                 db: Session = Depends(get_db), user: User = Depends(current_user)):
        check_target(db, target_type, target_id, user)
        target = (Comment.target_type == target_type, Comment.target_id == target_id)
        query = select(Comment.id).where(*target, Comment.parent_id.is_(None))
        if cursor is not None:
            query = query.where(Comment.id < cursor)
        ids = db.scalars(query.order_by(Comment.id.desc()).limit(21)).all()
        if not ids:
            return {"items": [], "next_cursor": None}
        tree = select(Comment.id).where(Comment.id.in_(ids[:20])).cte("tree", recursive=True)
        tree = tree.union_all(select(Comment.id).join(tree, Comment.parent_id == tree.c.id).where(*target))
        rows = db.execute(select(Comment, User.username).join(tree, tree.c.id == Comment.id)
            .join(User, User.id == Comment.user_id).order_by(Comment.id))
        return {"items": [payload(c, name) for c, name in rows],
                "next_cursor": ids[19] if len(ids) > 20 else None}

    @router.post("", status_code=201)
    def create(data: CommentInput, db: Session = Depends(get_db), user: User = Depends(current_user)):
        begin_write(db)
        check_target(db, data.target_type, data.target_id, user)
        if data.parent_id is not None:
            parent = db.get(Comment, data.parent_id)
            if not parent or parent.target_type != data.target_type or parent.target_id != data.target_id:
                raise HTTPException(404, "Không tìm thấy bình luận gốc trong bài này.")
        c = Comment(user_id=user.id, target_type=data.target_type, target_id=data.target_id, parent_id=data.parent_id)
        set_body(c, data)
        allow(f"comment:{user.id}", 5)
        db.add(c)
        db.commit()
        return payload(c, user.username)

    @router.patch("/{comment_id}")
    def edit(comment_id: int, data: CommentEdit, db: Session = Depends(get_db), user: User = Depends(current_user)):
        c = editable(db, comment_id, user, editing=True)
        set_body(c, data)
        c.edited_at = utcnow()
        db.commit()
        return payload(c, db.get(User, c.user_id).username)

    @router.delete("/{comment_id}", status_code=204)
    def remove(comment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        c = editable(db, comment_id, user, editing=False)
        c.deleted, c.body_md, c.is_spoiler = True, "[đã xóa]", False
        db.commit()

    return router
