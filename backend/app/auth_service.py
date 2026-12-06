import hmac
import logging
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import bcrypt
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import User
from app.security import create_access_token

logger = logging.getLogger("pandacode.auth")
_lock = threading.Lock()
_pending: dict[str, dict] = {}


def _expire_pending_codes() -> None:
    while True:
        time.sleep(30)
        now = datetime.now(timezone.utc)
        with _lock:
            for email in [email for email, item in _pending.items() if item["expires"] <= now]:
                del _pending[email]


threading.Thread(target=_expire_pending_codes, name="otp-expiry", daemon=True).start()


def password_hash(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise HTTPException(status_code=422, detail="Mật khẩu quá dài (tối đa 72 byte).")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def password_matches(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    if encoded.startswith("$2"):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), encoded.encode("ascii"))
        except (ValueError, TypeError):
            return False
    # Existing installs used PBKDF2; retain existing accounts until password change.
    from app.security import verify_password
    return verify_password(password, encoded)


def _code_digest(email: str, code: str) -> str:
    key = get_settings().auth_secret.encode("utf-8")
    return hmac.digest(key, f"{email}:{code}".encode("utf-8"), "sha256").hex()


def _send_code(email: str, code: str) -> bool:
    cfg = get_settings()
    if not cfg.smtp_host or not cfg.smtp_from or (cfg.smtp_user and not cfg.smtp_password):
        logger.warning("PandaCode development verification code for %s: %s", email, code)
        return False
    message = EmailMessage()
    message["Subject"] = "Mã xác nhận PandaCode"
    message["From"] = cfg.smtp_from
    message["To"] = email
    message.set_content(f"Mã xác nhận PandaCode của bạn là {code}. Mã có hiệu lực trong 5 phút.")
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if cfg.smtp_user:
            smtp.login(cfg.smtp_user, cfg.smtp_password)
        smtp.send_message(message)
    return True


def start_registration(email: str, username: str, password: str, db: Session) -> bool:
    email = email.strip().lower()
    username = username.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=422, detail="Email chưa đúng định dạng.")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
    if db.scalar(select(User.id).where(func.lower(User.username) == username)):
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.")
    now = datetime.now(timezone.utc)
    with _lock:
        for key in [key for key, item in _pending.items() if item["expires"] <= now]:
            del _pending[key]
        pending = _pending.get(email)
        if pending and (now - pending["sent_at"]).total_seconds() < 60:
            raise HTTPException(status_code=429, detail="Hãy đợi 60 giây trước khi gửi mã mới.")
        if pending is None and len(_pending) >= 5000:
            raise HTTPException(status_code=503, detail="Máy chủ đang có quá nhiều mã chờ. Hãy thử lại sau.")
        code = f"{secrets.randbelow(1_000_000):06d}"
        _pending[email] = {"username": username, "password_hash": password_hash(password),
            "code_hash": _code_digest(email, code), "sent_at": now, "expires": now + timedelta(minutes=5), "tries": 0}
    try:
        return _send_code(email, code)
    except Exception as exc:
        with _lock:
            _pending.pop(email, None)
        raise HTTPException(status_code=502, detail=f"Không gửi được email xác nhận: {exc}") from exc


def start_email_verification(email: str, user: User) -> bool:
    email = email.strip().lower()
    if email != user.email.strip().lower():
        raise HTTPException(status_code=422, detail="Email cần xác thực phải trùng với email trên hồ sơ.")
    now = datetime.now(timezone.utc)
    with _lock:
        for key in [key for key, item in _pending.items() if item["expires"] <= now]:
            del _pending[key]
        pending = _pending.get(email)
        if pending and (now - pending["sent_at"]).total_seconds() < 60:
            raise HTTPException(status_code=429, detail="Hãy đợi 60 giây trước khi gửi mã mới.")
        if pending is None and len(_pending) >= 5000:
            raise HTTPException(status_code=503, detail="Máy chủ đang có quá nhiều mã chờ. Hãy thử lại sau.")
        code = f"{secrets.randbelow(1_000_000):06d}"
        _pending[email] = {"intent": "verify", "user_id": user.id, "sent_at": now,
            "expires": now + timedelta(minutes=5), "code_hash": _code_digest(email, code), "tries": 0}
    try:
        return _send_code(email, code)
    except Exception as exc:
        with _lock:
            _pending.pop(email, None)
        raise HTTPException(status_code=502, detail=f"Không gửi được email xác nhận: {exc}") from exc


def confirm_registration(email: str, code: str, db: Session) -> User:
    email = email.strip().lower()
    now = datetime.now(timezone.utc)
    with _lock:
        pending = _pending.get(email)
        if not pending:
            raise HTTPException(status_code=400, detail="Mã không tồn tại hoặc đã hết hạn. Hãy gửi mã mới.")
        if pending["expires"] <= now:
            del _pending[email]
            raise HTTPException(status_code=400, detail="Mã xác nhận đã hết hạn. Hãy gửi mã mới.")
        if not hmac.compare_digest(pending["code_hash"], _code_digest(email, code)):
            pending["tries"] += 1
            if pending["tries"] >= 5:
                del _pending[email]
                raise HTTPException(status_code=400, detail="Bạn đã nhập sai 5 lần. Mã đã bị hủy.")
            raise HTTPException(status_code=400, detail=f"Mã không chính xác. Còn {5-pending['tries']} lần thử.")
        if pending.get("intent") == "verify":
            raise HTTPException(status_code=400, detail="Mã này dùng để xác thực email trong phần hồ sơ.")
        saved = dict(pending)
        del _pending[email]
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
    user = User(username=saved["username"], display_name=saved["username"], email=email,
        email_verified_at=now, password_hash=saved["password_hash"], role="member")
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email hoặc tên đăng nhập đã được sử dụng.") from exc
    db.refresh(user)
    return user


def confirm_email_verification(email: str, code: str, user: User, db: Session) -> User:
    email = email.strip().lower()
    now = datetime.now(timezone.utc)
    with _lock:
        pending = _pending.get(email)
        if not pending or pending.get("intent") != "verify" or pending.get("user_id") != user.id:
            raise HTTPException(status_code=400, detail="Không tìm thấy mã xác thực email cho tài khoản này.")
        if pending["expires"] <= now:
            del _pending[email]
            raise HTTPException(status_code=400, detail="Mã xác nhận đã hết hạn. Hãy gửi mã mới.")
        if not hmac.compare_digest(pending["code_hash"], _code_digest(email, code)):
            pending["tries"] += 1
            if pending["tries"] >= 5:
                del _pending[email]
                raise HTTPException(status_code=400, detail="Bạn đã nhập sai 5 lần. Mã đã bị hủy.")
            raise HTTPException(status_code=400, detail=f"Mã không chính xác. Còn {5-pending['tries']} lần thử.")
        del _pending[email]
    if user.email.strip().lower() != email:
        raise HTTPException(status_code=409, detail="Email đã thay đổi. Hãy gửi mã xác nhận mới.")
    user.email_verified_at = now
    db.commit()
    return user


def google_user(credential: str, db: Session) -> User:
    cfg = get_settings()
    if not cfg.google_client_id:
        raise HTTPException(status_code=503, detail="Đăng nhập Google chưa được cấu hình.")
    try:
        from google.auth.transport import requests
        from google.oauth2 import id_token
        claims = id_token.verify_oauth2_token(credential, requests.Request(), cfg.google_client_id)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Không xác minh được tài khoản Google.") from exc
    email = str(claims.get("email", "")).strip().lower()
    if not email or claims.get("email_verified") is not True:
        raise HTTPException(status_code=403, detail="Google cần xác nhận địa chỉ email trước khi đăng nhập.")
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    now = datetime.now(timezone.utc)
    if user:
        user.email_verified_at = user.email_verified_at or now
        db.commit()
        return user
    base = "".join(char for char in email.split("@", 1)[0].lower() if char.isalnum() or char == "_")[:24] or "user"
    username = base
    suffix = 1
    while db.scalar(select(User.id).where(User.username == username)):
        username = f"{base}_{suffix}"
        suffix += 1
    user = User(username=username, display_name=str(claims.get("name") or username)[:80], email=email,
        email_verified_at=now, role="member")
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tài khoản Google vừa được tạo ở phiên khác. Hãy đăng nhập lại.") from exc
    db.refresh(user)
    return user


def set_session(response, user: User) -> None:
    cfg = get_settings()
    response.set_cookie("pandacode_session", create_access_token(user.username), max_age=7*24*3600,
        httponly=True, secure=cfg.cookie_secure, samesite="lax", path="/")


def is_admin(user: User) -> bool:
    email = get_settings().admin_email.strip().lower()
    return bool(email and user.email_verified_at and user.email.strip().lower() == email)
