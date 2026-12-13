"""HNS TV account authentication.

SQLite-backed, opaque sessions. Passwords use Werkzeug's salted scrypt hashes;
reset tokens and session tokens are stored only as SHA-256 digests. No account
information is returned to other visitors. The public preview adapter is separate.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import smtplib
import sqlite3
import time
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit

from flask import Blueprint, current_app, g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")
PASSWORD_METHOD = "scrypt:32768:8:1"
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32), method=PASSWORD_METHOD)
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SESSION_SECONDS = 7 * 24 * 60 * 60
RESET_SECONDS = 20 * 60
PROTECTED = {"live", "shorts", "videos", "series", "playlists", "watch", "search"}
AUTH_PAGES = {"login", "signup", "register", "forgot-password", "reset-password", "logout"}


def db() -> sqlite3.Connection:
    if "auth_db" not in g:
        path = Path(current_app.config["AUTH_DB"])
        path.parent.mkdir(parents=True, exist_ok=True)
        g.auth_db = sqlite3.connect(path, timeout=15)
        g.auth_db.row_factory = sqlite3.Row
        g.auth_db.execute("PRAGMA foreign_keys = ON")
        g.auth_db.execute("PRAGMA journal_mode = WAL")
    return g.auth_db


def init_db(path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                password_changed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
            );
            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_auth_session_user ON auth_sessions(user_id);
            CREATE TABLE IF NOT EXISTS password_resets (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL,
                used_at INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_auth_reset_user ON password_resets(user_id);
            CREATE TABLE IF NOT EXISTS auth_limits (
                key TEXT PRIMARY KEY,
                window_start INTEGER NOT NULL,
                attempts INTEGER NOT NULL
            );
        """)
        conn.execute("DELETE FROM auth_sessions WHERE expires_at < ?", (int(time.time()),))
        conn.execute("DELETE FROM password_resets WHERE expires_at < ?", (int(time.time()) - 86400,))
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # Windows manages file permissions itself


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def public_user(row) -> dict | None:
    if not row:
        return None
    return {"id": row["id"], "name": row["name"], "email": row["email"]}


def current_user() -> dict | None:
    if hasattr(g, "hnstv_user"):
        return g.hnstv_user
    token = request.cookies.get(current_app.config["AUTH_COOKIE"])
    if not token or len(token) > 256:
        g.hnstv_user = None
        return None
    row = db().execute("""
        SELECT u.id, u.name, u.email FROM auth_sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.expires_at > ?
    """, (digest(token), int(time.time()))).fetchone()
    g.hnstv_user = public_user(row)
    return g.hnstv_user


def csrf_token() -> str:
    if not session.get("hnstv_csrf"):
        session["hnstv_csrf"] = secrets.token_urlsafe(32)
    return session["hnstv_csrf"]


def safe_next(value: str | None) -> str:
    """Allow only local, relative paths. Never redirect to another origin."""
    if not isinstance(value, str) or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    if len(value) > 500 or any(ord(c) < 32 for c in value):
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        return "/"
    section = parsed.path.strip("/").split("/")[0]
    if section in AUTH_PAGES or section in {"admin", "api", "static", "download"}:
        return "/"
    return value


def _limit(key: str, maximum: int, seconds: int) -> int:
    """Database-backed rate limiting. Returns seconds remaining, or 0."""
    now = int(time.time())
    conn = db()
    row = conn.execute("SELECT * FROM auth_limits WHERE key = ?", (key,)).fetchone()
    if not row or now - row["window_start"] >= seconds:
        conn.execute("INSERT INTO auth_limits (key, window_start, attempts) VALUES (?, ?, 1) "
                     "ON CONFLICT(key) DO UPDATE SET window_start=excluded.window_start, attempts=1", (key, now))
        conn.commit()
        return 0
    if row["attempts"] >= maximum:
        return max(1, seconds - (now - row["window_start"]))
    conn.execute("UPDATE auth_limits SET attempts=attempts+1 WHERE key=?", (key,))
    conn.commit()
    return 0


def _client_key() -> str:
    # Do not trust arbitrary X-Forwarded-For headers; configure ProxyFix in your
    # hosting setup if this is behind a trusted reverse proxy.
    return digest(request.remote_addr or "unknown")


def _rate_error(seconds: int):
    return jsonify(error="Too many attempts. Please try again later.", retry_after=seconds), 429, {"Retry-After": str(seconds)}


def _credentials(data: dict):
    email = str(data.get("email", "") or "").strip().casefold()
    password = str(data.get("password", "") or "")
    fields = {}
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        fields["email"] = "Enter a valid email address."
    if not password:
        fields["password"] = "Enter your password."
    elif len(password) > 128:
        fields["password"] = "Password must be at most 128 characters."
    return email, password, fields


def _new_password(data: dict):
    password = str(data.get("password", "") or "")
    confirm = str(data.get("confirm_password", "") or "")
    fields = {}
    if len(password) < 8:
        fields["password"] = "Use at least 8 characters."
    elif len(password) > 128:
        fields["password"] = "Use at most 128 characters."
    if not confirm or confirm != password:
        fields["confirm_password"] = "Passwords do not match."
    return password, fields


def _payload():
    if not request.is_json:
        return None
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _same_origin() -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return True
    try:
        return urlsplit(origin).netloc.lower() == request.host.lower()
    except ValueError:
        return False


def _csrf_ok() -> bool:
    token = request.headers.get("X-CSRF-Token", "")
    expected = session.get("hnstv_csrf", "")
    return bool(token and expected and hmac.compare_digest(token, expected))


def _issue_session(user_id: int):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn = db()
    conn.execute("INSERT INTO auth_sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                 (digest(token), user_id, now + SESSION_SECONDS, now))
    conn.commit()
    session["hnstv_csrf"] = secrets.token_urlsafe(32)  # rotate after login
    g.hnstv_user = public_user(conn.execute("SELECT id, name, email FROM users WHERE id=?", (user_id,)).fetchone())
    return token


def _session_response(user: dict, token: str, status: int = 200):
    resp = jsonify(user=user, csrf=csrf_token(), ok=True)
    resp.status_code = status
    resp.set_cookie(current_app.config["AUTH_COOKIE"], token, max_age=SESSION_SECONDS,
                    httponly=True, secure=current_app.config["AUTH_COOKIE_SECURE"], samesite="Lax", path="/")
    return resp


def _revoke_session(token: str | None = None):
    token = token or request.cookies.get(current_app.config["AUTH_COOKIE"])
    if token:
        conn = db()
        conn.execute("DELETE FROM auth_sessions WHERE token_hash=?", (digest(token),))
        conn.commit()
    g.hnstv_user = None


def _send_reset(email: str, token: str) -> None:
    base = current_app.config.get("PUBLIC_URL") or request.url_root.rstrip("/")
    link = f"{base}/reset-password?token={token}"
    host = current_app.config.get("SMTP_HOST")
    if not host:
        # Development-only outbox. It is never served from static/ and never
        # returned by an API. Set SMTP_* for real email delivery in production.
        if current_app.debug or current_app.config.get("AUTH_DEV_MAIL"):
            current_app.logger.warning("HNS TV password reset (dev only): %s", link)
        return
    msg = EmailMessage()
    msg["Subject"] = "Reset your HNS TV password"
    msg["From"] = current_app.config.get("MAIL_FROM") or current_app.config.get("SMTP_USER") or "HNS TV <no-reply@localhost>"
    msg["To"] = email
    msg.set_content(
        f"Assalamualaikum,\n\nReset your HNS TV password using this link (valid for 20 minutes):\n{link}\n\n"
        "If you did not request this, ignore this email. Your password has not changed.\n\nHNS TV"
    )
    port = int(current_app.config.get("SMTP_PORT") or 587)
    if current_app.config.get("SMTP_SSL"):
        smtp = smtplib.SMTP_SSL(host, port, timeout=15)
    else:
        smtp = smtplib.SMTP(host, port, timeout=15)
    with smtp:
        if current_app.config.get("SMTP_TLS", True) and not current_app.config.get("SMTP_SSL"):
            smtp.starttls()
        if current_app.config.get("SMTP_USER"):
            smtp.login(current_app.config["SMTP_USER"], current_app.config.get("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


@auth_bp.before_request
def protect_mutations():
    if request.method == "POST" and (not _same_origin() or not _csrf_ok()):
        return jsonify(error="Security check failed. Refresh the page and try again."), 403


@auth_bp.get("/session")
def auth_session():
    return jsonify(user=current_user(), csrf=csrf_token())


@auth_bp.post("/signup")
def signup():
    data = _payload()
    if data is None:
        return jsonify(error="Invalid request."), 400
    wait = _limit("signup:" + _client_key(), 10, 3600)
    if wait:
        return _rate_error(wait)
    name = " ".join(str(data.get("name", "") or "").split())
    email, password, fields = _credentials(data)
    _, pw_fields = _new_password(data)
    fields.update(pw_fields)
    if len(name) < 2 or len(name) > 80:
        fields["name"] = "Enter your full name (2–80 characters)."
    if fields:
        return jsonify(error="Please check the highlighted fields.", fields=fields), 400
    conn = db()
    if conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        return jsonify(error="Unable to create an account with this email. Please log in or reset your password.",
                       fields={"email": "This email is already registered."}), 409
    try:
        cur = conn.execute("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                           (name, email, generate_password_hash(password, method=PASSWORD_METHOD)))
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify(error="Unable to create an account with this email. Please log in or reset your password."), 409
    token = _issue_session(cur.lastrowid)
    return _session_response(g.hnstv_user, token, 201)


@auth_bp.post("/login")
def login():
    data = _payload()
    if data is None:
        return jsonify(error="Invalid request."), 400
    email, password, fields = _credentials(data)
    if fields:
        return jsonify(error="Please check the highlighted fields.", fields=fields), 400
    for key, limit, seconds in (("login-ip:" + _client_key(), 30, 900), ("login-email:" + digest(email), 8, 900)):
        wait = _limit(key, limit, seconds)
        if wait:
            return _rate_error(wait)
    conn = db()
    row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    valid = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password)
    if not row or not valid:
        return jsonify(error="Email or password is incorrect."), 401
    _revoke_session()  # no stale sessions when switching accounts
    token = _issue_session(row["id"])
    return _session_response(g.hnstv_user, token)


@auth_bp.post("/logout")
def logout():
    _revoke_session()
    session["hnstv_csrf"] = secrets.token_urlsafe(32)
    resp = jsonify(ok=True, user=None, csrf=csrf_token())
    resp.delete_cookie(current_app.config["AUTH_COOKIE"], path="/")
    return resp


@auth_bp.post("/forgot-password")
def forgot_password():
    data = _payload()
    if data is None:
        return jsonify(error="Invalid request."), 400
    email = str(data.get("email", "") or "").strip().casefold()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        return jsonify(error="Enter a valid email address.", fields={"email": "Enter a valid email address."}), 400
    wait = _limit("reset-ip:" + _client_key(), 5, 900)
    if wait:
        return _rate_error(wait)
    conn = db()
    row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    if row:
        token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM password_resets WHERE user_id=?", (row["id"],))
        conn.execute("INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                     (digest(token), row["id"], int(time.time()) + RESET_SECONDS))
        conn.commit()
        try:
            _send_reset(email, token)
        except (OSError, smtplib.SMTPException):
            current_app.logger.error("HNS TV reset email delivery failed (SMTP configuration).")
    # Identical response for known/unknown addresses — no account enumeration.
    return jsonify(ok=True, message="If an account exists for this email, a reset link will be sent. Check your inbox and spam folder.")


@auth_bp.post("/reset-password")
def reset_password():
    data = _payload()
    if data is None:
        return jsonify(error="Invalid request."), 400
    token = str(data.get("token", "") or "")
    password, fields = _new_password(data)
    if fields:
        return jsonify(error="Please check the highlighted fields.", fields=fields), 400
    if len(token) < 32 or len(token) > 256:
        return jsonify(error="This reset link is invalid or expired. Request a new one."), 400
    conn = db()
    row = conn.execute("SELECT user_id FROM password_resets WHERE token_hash=? AND expires_at>? AND used_at IS NULL",
                       (digest(token), int(time.time()))).fetchone()
    if not row:
        return jsonify(error="This reset link is invalid or expired. Request a new one."), 400
    conn.execute("UPDATE users SET password_hash=?, password_changed_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                 (generate_password_hash(password, method=PASSWORD_METHOD), row["user_id"]))
    conn.execute("UPDATE password_resets SET used_at=? WHERE token_hash=?", (int(time.time()), digest(token)))
    conn.execute("DELETE FROM auth_sessions WHERE user_id=?", (row["user_id"],))
    conn.commit()
    g.hnstv_user = None
    resp = jsonify(ok=True, message="Password updated. Log in with your new password.")
    resp.delete_cookie(current_app.config["AUTH_COOKIE"], path="/")
    return resp


def init_auth(app, db_path: str | Path) -> None:
    app.config.update(
        AUTH_DB=str(db_path),
        AUTH_COOKIE="hnstv_session",
        AUTH_COOKIE_SECURE=os.environ.get("HNSTV_COOKIE_SECURE", "1" if os.environ.get("HNSTV_PUBLIC_URL", "").startswith("https://") else "0") == "1",
        SESSION_COOKIE_SECURE=os.environ.get("HNSTV_COOKIE_SECURE", "1" if os.environ.get("HNSTV_PUBLIC_URL", "").startswith("https://") else "0") == "1",
        AUTH_DEV_MAIL=os.environ.get("HNSTV_DEV_MAIL") == "1",
        PUBLIC_URL=os.environ.get("HNSTV_PUBLIC_URL", "").rstrip("/"),
        SMTP_HOST=os.environ.get("HNSTV_SMTP_HOST", ""),
        SMTP_PORT=int(os.environ.get("HNSTV_SMTP_PORT", "587")),
        SMTP_USER=os.environ.get("HNSTV_SMTP_USER", ""),
        SMTP_PASSWORD=os.environ.get("HNSTV_SMTP_PASSWORD", ""),
        SMTP_TLS=os.environ.get("HNSTV_SMTP_TLS", "1") == "1",
        SMTP_SSL=os.environ.get("HNSTV_SMTP_SSL", "0") == "1",
        MAIL_FROM=os.environ.get("HNSTV_MAIL_FROM", ""),
    )
    init_db(db_path)
    app.register_blueprint(auth_bp)

    @app.teardown_appcontext
    def close_auth_db(_exc):
        conn = g.pop("auth_db", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def enforce_protected_routes():
        path = request.path
        section = path.strip("/").split("/")[0]
        protected_page = section in PROTECTED
        protected_api = path.startswith(("/api/videos", "/api/series", "/api/search", "/api/channel"))
        if not (protected_page or protected_api) or current_user():
            return None
        if protected_api:
            return jsonify(error="Please log in to access this section.", code="AUTH_REQUIRED"), 401
        target = path + (("?" + request.query_string.decode("utf-8", "replace")) if request.query_string else "")
        return redirect(url_for("login_page", next=safe_next(target)))

    @app.after_request
    def auth_security_headers(resp):
        if request.path.startswith("/api/auth") or request.path in {"/login", "/signup", "/forgot-password", "/reset-password"}:
            resp.headers["Cache-Control"] = "no-store, private"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/auth"):
            resp.headers["Vary"] = "Cookie"
        section = request.path.strip("/").split("/")[0]
        if section in PROTECTED or ((request.path == "/" or section == "paid") and current_user()):
            resp.headers["Cache-Control"] = "private, no-store"
        return resp
