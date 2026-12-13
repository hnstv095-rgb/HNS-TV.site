"""Paid playlists + Easypaisa receipt verification. Never unlocks from a client flag."""
from __future__ import annotations

import base64
import hmac
import json
import re
import secrets
import sqlite3
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, session

from auth import current_user, db, digest

paid_bp = Blueprint("paid", __name__, url_prefix="/api/paid")
CATALOG_PATH = Path(__file__).resolve().parent / "data" / "paid-courses.json"
EASYPAISA_NUMBER = "03442572441"
PRICE = 2250


def catalog():
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def course(slug):
    return next((c for c in catalog() if c["slug"] == slug or c["id"] == slug), None)


def init_paid(app):
    with sqlite3.connect(app.config["AUTH_DB"]) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS paid_orders (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                course_slug TEXT NOT NULL,
                amount INTEGER NOT NULL,
                transaction_id TEXT NOT NULL UNIQUE COLLATE NOCASE,
                sender_number TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                reviewed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_paid_orders_user ON paid_orders(user_id);
            CREATE TABLE IF NOT EXISTS paid_entitlements (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                course_slug TEXT NOT NULL,
                order_id TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                PRIMARY KEY(user_id, course_slug)
            );
            CREATE TABLE IF NOT EXISTS paid_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
    if "paid" not in app.blueprints:
        app.register_blueprint(paid_bp)


def public_order(row):
    return {k: row[k] for k in ("id", "course_slug", "amount", "transaction_id", "sender_number", "status", "note", "created_at", "reviewed_at")}


def user_orders(user_id):
    return [public_order(r) for r in db().execute("SELECT * FROM paid_orders WHERE user_id=? ORDER BY created_at DESC", (user_id,))]


def entitlements(user_id):
    return [r[0] for r in db().execute("SELECT course_slug FROM paid_entitlements WHERE user_id=?", (user_id,))]


def qr_setting():
    try:
        row = db().execute("SELECT value FROM paid_settings WHERE key='merchant_qr'").fetchone()
        return row[0] if row else ""
    except sqlite3.OperationalError:
        return ""


def csrf_ok():
    token = request.headers.get("X-CSRF-Token", "")
    expected = session.get("hnstv_csrf", "")
    return bool(token and expected and hmac.compare_digest(token, expected))


@paid_bp.after_request
def private_payment_headers(resp):
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@paid_bp.get("/courses")
def paid_courses():
    return jsonify(courses=catalog(), number=EASYPAISA_NUMBER, qr=qr_setting())


@paid_bp.get("/status")
def paid_status():
    user = current_user()
    if not user:
        return jsonify(error="Please log in to view your orders.", code="AUTH_REQUIRED"), 401
    return jsonify(orders=user_orders(user["id"]), entitlements=entitlements(user["id"]), qr=qr_setting())


@paid_bp.post("/submit")
def submit_payment():
    user = current_user()
    if not user:
        return jsonify(error="Please log in before submitting a payment."), 401
    if not csrf_ok():
        return jsonify(error="Security check failed. Refresh and try again."), 403
    data = request.get_json(silent=True) or {}
    c = course(str(data.get("course", "")))
    tx = re.sub(r"\s+", "", str(data.get("transaction_id", ""))).upper()
    phone = re.sub(r"[\s()-]", "", str(data.get("sender_number", "")))
    if not c:
        return jsonify(error="Course not found."), 404
    if not re.fullmatch(r"[A-Z0-9-]{6,64}", tx):
        return jsonify(error="Enter a valid Easypaisa transaction ID (6–64 letters/numbers)."), 400
    if not re.fullmatch(r"(?:03\d{9}|\+923\d{9})", phone):
        return jsonify(error="Enter a valid Pakistani mobile number (03XXXXXXXXX)."), 400
    conn = db()
    if conn.execute("SELECT 1 FROM paid_orders WHERE transaction_id=?", (tx,)).fetchone():
        return jsonify(error="This transaction ID has already been submitted."), 409
    existing = conn.execute("SELECT * FROM paid_orders WHERE user_id=? AND course_slug=? AND status IN ('pending','approved')", (user["id"], c["slug"])).fetchone()
    if existing:
        return jsonify(order=public_order(existing), message="You already have a request for this course."), 200
    oid = "HNS-" + secrets.token_hex(4).upper()
    conn.execute("INSERT INTO paid_orders (id,user_id,course_slug,amount,transaction_id,sender_number) VALUES (?,?,?,?,?,?)",
                 (oid, user["id"], c["slug"], PRICE, tx, phone))
    conn.commit()
    row = conn.execute("SELECT * FROM paid_orders WHERE id=?", (oid,)).fetchone()
    return jsonify(order=public_order(row), message="Receipt submitted. Access opens only after admin verification."), 201


@paid_bp.get("/access/<slug>")
def access(slug):
    user = current_user()
    if not user:
        return jsonify(error="Please log in."), 401
    c = course(slug)
    if not c:
        return jsonify(error="Course not found."), 404
    if c["slug"] not in entitlements(user["id"]):
        return jsonify(error="Payment verification is required.", code="PAYMENT_REQUIRED"), 403
    return jsonify(course=c, url=f"https://www.youtube.com/playlist?list={c['id']}",
                   notice="Private YouTube videos require an invitation to your YouTube/Google email. Unlisted videos can be opened with the playlist link.")


def admin_orders():
    try:
        return [dict(r) for r in db().execute("""
        SELECT o.*, u.name, u.email FROM paid_orders o JOIN users u ON u.id=o.user_id
        ORDER BY CASE o.status WHEN 'pending' THEN 0 ELSE 1 END, o.created_at DESC LIMIT 200
    """)]
    except sqlite3.OperationalError:
        return []


def review(order_id, action):
    if action not in ("approve", "reject"):
        return False
    conn = db()
    row = conn.execute("SELECT * FROM paid_orders WHERE id=?", (order_id,)).fetchone()
    if not row or row["status"] != "pending":
        return False
    status = "approved" if action == "approve" else "rejected"
    conn.execute("UPDATE paid_orders SET status=?, reviewed_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?", (status, order_id))
    if action == "approve":
        conn.execute("INSERT OR IGNORE INTO paid_entitlements (user_id,course_slug,order_id) VALUES (?,?,?)", (row["user_id"], row["course_slug"], order_id))
    conn.commit()
    return True


def save_qr(file):
    raw = file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("QR image must be smaller than 2 MB.")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        raise ValueError("Upload a PNG or JPG QR image from Easypaisa.")
    value = f"data:{mime};base64,{base64.b64encode(raw).decode()}"
    conn = db()
    conn.execute("INSERT INTO paid_settings (key,value) VALUES ('merchant_qr',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))
    conn.commit()
