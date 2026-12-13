#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HNS TV — Python (Flask) Website
===============================

Chalane ka tareeqa (Windows CMD ya Mac/Linux Terminal):

    pip install -r requirements.txt
    python app.py

Phir browser mein kholein:      http://127.0.0.1:5000
Admin panel (sawalat ke jawab): http://127.0.0.1:5000/admin

Files:
    app.py             ← yeh file: website ke saare pages (views), API aur admin panel
    youtube_data.py    ← YouTube channel se videos / shorts / playlists nikalne wala code
    templates/         ← HTML files (index.html = website, admin.html = admin panel)
    static/css/        ← CSS (poora design)
    static/js/         ← JavaScript (player, search, shorts, filters waghera)
    data/channel.json  ← channel ka saara data (videos, series) — khud update hota hai
    data/hnstv.db      ← sawal/jawab ka database (pehli dafa chalane par khud ban jata hai)
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import (Flask, flash, g, jsonify, redirect, render_template, request, send_file, send_from_directory,
                   session, url_for)

import youtube_data as yt
from auth import csrf_token as account_csrf, current_user, init_auth
from paid import admin_orders, catalog as paid_catalog, init_paid, qr_setting, review, save_qr

# ---------------------------------------------------------------------------
# SETTINGS — zaroorat ho to yahan badlein
# ---------------------------------------------------------------------------
ADMIN_PASSWORD = os.environ.get("HNSTV_ADMIN_PASSWORD", "hnstv123")   # ⚠ apna password rakhein!
RSS_CHECK_MINUTES = 15                                                 # nayi videos har 15 minute mein check
AUTO_REFRESH_HOURS = int(os.environ.get("HNSTV_AUTO_REFRESH_HOURS", "24"))  # poora data refresh (0 = band)
PORT = int(os.environ.get("PORT", "5000"))

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "hnstv.db"
APK_FILE = BASE_DIR / "static" / "app" / "HNS-TV.apk"   # Android app (android-app/build_apk.sh banata hai)

DEFAULT_TITLE = "HNS TV ┃ Islamic Knowledge & Spirituality — Free Bayanat, Series & Shorts"
PAGE_TITLES = {
    "videos": "All Videos ┃ HNS TV",
    "shorts": "Shorts ┃ HNS TV",
    "series": "Explore Series ┃ HNS TV",
    "live": "Live Islamic Q&A ┃ HNS TV",
    "about": "About HNS TV ┃ اسلام اور علم کی روشنی میں آپ کا چینل",
    "search": "Search ┃ HNS TV",
    "my-list": "Meri List ┃ HNS TV",
    "posts": "Community Posts ┃ HNS TV",
    "app": "HNS TV Mobile App ┃ Install karein",
}
VIDEO_ID_RE = re.compile(r"^[\w-]{11}$")

app = Flask(__name__)
app.json.ensure_ascii = False   # Urdu text JSON mein saaf rahe
app.json.sort_keys = False
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True, MAX_CONTENT_LENGTH=3 * 1024 * 1024)


def _secret_key() -> str:
    """Login session ke liye secret key (data/.secret_key mein mehfooz)."""
    if os.environ.get("HNSTV_SECRET_KEY"):
        return os.environ["HNSTV_SECRET_KEY"]
    key_file = DATA_DIR / ".secret_key"
    try:
        return key_file.read_text().strip()
    except FileNotFoundError:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        key_file.write_text(key)
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return key


app.secret_key = _secret_key()


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ===========================================================================
# YouTube DATA — memory mein rehta hai, data/channel.json mein save hota hai
# ===========================================================================
class ChannelStore:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.data: dict = yt.load_data() or {"channel": {}, "topics": [], "series": [], "videos": []}
        self.index: dict = {}
        self.last_rss_check = 0.0
        self.refreshing = False
        self.last_error = ""
        self._reindex()

    def _reindex(self) -> None:
        self.index = {v["id"]: v for v in self.data.get("videos", [])}

    @property
    def videos(self) -> list:
        return self.data.get("videos", [])

    def video(self, vid: str):
        return self.index.get(vid)

    def series(self, slug: str):
        return next((s for s in self.data.get("series", []) if s["slug"] == slug or s["id"] == slug), None)

    def check_latest(self, force: bool = False):
        """YouTube RSS se nayi videos (har 15 minute mein zyada se zyada ek dafa)."""
        if not force and time.time() - self.last_rss_check < RSS_CHECK_MINUTES * 60:
            return [], []
        self.last_rss_check = time.time()
        try:
            items = yt.fetch_rss()
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"RSS: {exc}"
            return [], []
        new_ids = [it["id"] for it in items if it["id"] not in self.index]
        try:  # nayi video website ke andar chal sakti hai ya sirf YouTube par?
            blocked = yt.check_embeddable(new_ids) if new_ids else set()
        except Exception:  # noqa: BLE001
            blocked = set()
        added, updated = [], []
        with self.lock:
            for it in items:
                video = self.index.get(it["id"])
                if video is None:
                    new_video = yt.make_video(it["id"], it["title"], it["kind"], it["views"], it["date"])
                    if it["id"] in blocked:
                        new_video["embed"] = False
                    added.append(new_video)
                    continue
                changed = False
                if it["date"] and video.get("date") != it["date"]:
                    video["date"], changed = it["date"], True
                if it["views"] > (video.get("views") or 0):
                    video["views"], changed = it["views"], True
                if changed:
                    updated.append(video)
            if added:
                self.data["videos"] = added + self.videos
                self._reindex()
            if added or updated:
                yt.save_data(self.data)
        return added, updated

    def full_refresh(self, background: bool = True) -> bool:
        """Poora channel dobara download (videos, shorts, live, playlists)."""
        if self.refreshing:
            return False
        self.refreshing = True

        def job() -> None:
            try:
                new_data = yt.build_dataset(previous=self.data, log=lambda m: app.logger.info(m))
                with self.lock:
                    self.data = new_data
                    self._reindex()
                    yt.save_data(new_data)
                self.last_error = ""
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"Full refresh nakaam: {exc}"
                app.logger.exception("Full refresh failed")
            finally:
                self.refreshing = False

        if background:
            threading.Thread(target=job, daemon=True).start()
        else:
            job()
        return True

    def maybe_auto_refresh(self) -> None:
        if AUTO_REFRESH_HOURS <= 0 or self.refreshing:
            return
        try:
            generated = datetime.fromisoformat(self.data.get("generated_at", "").replace("Z", "+00:00"))
            age_hours = (datetime.now(timezone.utc) - generated).total_seconds() / 3600
        except ValueError:
            age_hours = float("inf")
        if age_hours >= AUTO_REFRESH_HOURS:
            self.full_refresh(background=True)


store = ChannelStore()


# ===========================================================================
# DATABASE — log jo sawal poochte hain (SQLite, khud ban jata hai)
# ===========================================================================
def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id    TEXT NOT NULL,
                name        TEXT NOT NULL DEFAULT '',
                question    TEXT NOT NULL,
                answer      TEXT NOT NULL DEFAULT '',
                created_at  TEXT NOT NULL,
                answered_at TEXT,
                ip          TEXT NOT NULL DEFAULT ''
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_questions_video ON questions(video_id)")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def question_dict(row) -> dict:
    return {"id": row["id"], "video_id": row["video_id"], "name": row["name"] or "Guest", "question": row["question"],
            "answer": row["answer"], "created_at": row["created_at"], "answered_at": row["answered_at"]}


init_db()
init_auth(app, DATA_DIR / "auth.db")
init_paid(app)


# ===========================================================================
# PAGES (views) — har page ek hi HTML (templates/index.html) bhejta hai.
# JavaScript (static/js/app.js) URL dekh kar sahi page bana deta hai.
# Python har page ka title / description / image (WhatsApp preview) set karta hai.
# ===========================================================================
def render_page(title: str | None = None, description: str | None = None, image: str | None = None, status: int = 200):
    data = store.data
    channel = data.get("channel", {})
    logo_url = channel.get("avatar") or url_for("static", filename="images/logo.svg")
    meta = {
        "title": title or DEFAULT_TITLE,
        "description": (description or (
            f"HNS TV — اسلام اور علم کی روشنی میں آپ کا چینل۔ Hizbul Bahr, Kashf, Sultan ul Azkar, Istikhara, "
            f"Ramadan series aur {len(store.videos)}+ Islamic videos bilkul free dekhein."))[:300],
        "image": image or logo_url,
        "url": request.url,
    }
    boot = {
        "mode": "server",
        "shell": "android" if "HNSTVApp" in request.headers.get("User-Agent", "") else "web",
        "apk": url_for("download_android") if APK_FILE.exists() else "",
        "data": data,
        "user": current_user(),
        "csrf": account_csrf(),
        "mail_configured": bool(app.config.get("SMTP_HOST")),
        "paid_courses": paid_catalog(),
        "merchant_qr": qr_setting(),
        "images": {"logo": logo_url, "banner": channel.get("banner") or url_for("static", filename="images/hero.jpg"),
                   "hero": url_for("static", filename="images/hero.jpg")},
    }
    return render_template("index.html", meta=meta, boot=boot, logo_url=logo_url), status


@app.route("/")
def home():
    return render_page()


@app.route("/login")
def login_page():
    return render_page("Log in ┃ HNS TV")


@app.route("/signup")
@app.route("/register")
def signup_page():
    return render_page("Create Account ┃ HNS TV")


@app.route("/forgot-password")
def forgot_page():
    return render_page("Forgot Password ┃ HNS TV")


@app.route("/reset-password")
def reset_page():
    return render_page("Reset Password ┃ HNS TV")


@app.route("/videos")
def videos_page():
    topic = next((t for t in store.data.get("topics", []) if t["slug"] == request.args.get("topic")), None)
    return render_page(f"{topic['name']} Videos ┃ HNS TV" if topic else PAGE_TITLES["videos"])


@app.route("/shorts")
def shorts_page():
    video = store.video(request.args.get("v", ""))
    if video:
        return render_page(f"{video['clean']} — HNS TV Shorts", image=yt.thumb_url(video["id"]))
    return render_page(PAGE_TITLES["shorts"])


@app.route("/series")
@app.route("/playlists")
def series_list_page():
    return render_page(PAGE_TITLES["series"])


@app.route("/series/<slug>")
@app.route("/playlists/<slug>")
def series_page(slug):
    series = store.series(slug)
    if not series or not series["video_ids"]:
        return render_page("Series nahi mili ┃ HNS TV", status=404)
    vid = request.args.get("v") if request.args.get("v") in series["video_ids"] else series["video_ids"][0]
    description = yt.short_text(series.get("description")) or f"{series['name']} — {len(series['video_ids'])} videos, bilkul free."
    return render_page(f"{series['name']} ┃ HNS TV Series", description, yt.thumb_url(vid))


@app.route("/watch/<video_id>")
def watch_page(video_id):
    if not VIDEO_ID_RE.match(video_id):
        return render_page("Video nahi mili ┃ HNS TV", status=404)
    video = store.video(video_id)
    if not video:
        return render_page("HNS TV Video", image=yt.thumb_url(video_id))
    return render_page(f"{video['clean']} — HNS TV", f"HNS TV par dekhein: {video['clean']}", yt.thumb_url(video_id))


@app.route("/live")
def live_page():
    return render_page(PAGE_TITLES["live"])


@app.route("/about")
def about_page():
    return render_page(PAGE_TITLES["about"])


@app.route("/search")
def search_page():
    q = request.args.get("q", "").strip()
    return render_page(f"“{q}” — Search ┃ HNS TV" if q else PAGE_TITLES["search"])


@app.route("/my-list")
def my_list_page():
    return render_page(PAGE_TITLES["my-list"])


@app.route("/paid")
@app.route("/paid/<slug>")
def paid_page(slug=None):
    return render_page("Paid Videos ┃ HNS TV", "Huroof-e-Sawamit private playlists — Rs. 2,250 per course. Easypaisa payment and verified access.")


@app.route("/posts")
def posts_page():
    return render_page(PAGE_TITLES["posts"], "HNS TV ke YouTube Community Posts — taaza khabrein, bayanat ke nikaat aur tasveerein.")


@app.route("/app")
def app_page():
    return render_page(PAGE_TITLES["app"],
                       "HNS TV ko apne mobile mein app ki tarah install karein — Android, iPhone aur Computer. Bilkul free.",
                       url_for("static", filename="icons/icon-512.png", _external=True))


# ===========================================================================
# 📱 MOBILE APP — manifest, service worker, Android APK
# ===========================================================================
@app.get("/manifest.webmanifest")
def web_manifest():
    """Is file ki wajah se browser website ko "Install app / Add to Home screen" ki ijazat deta hai."""
    def icon(name: str) -> str:
        return url_for("static", filename=f"icons/{name}")

    manifest = {
        "id": "/",
        "name": "HNS TV — Islamic Knowledge & Spirituality",
        "short_name": "HNS TV",
        "description": "HNS TV — اسلام اور علم کی روشنی میں آپ کا چینل۔ Islamic videos, bayanat, series aur shorts.",
        "lang": "ur",
        "dir": "auto",
        "start_url": "/?source=app",
        "scope": "/",
        "display": "standalone",
        "background_color": "#040a1c",
        "theme_color": "#0a1633",
        "categories": ["education", "entertainment", "lifestyle"],
        "icons": [
            {"src": icon("icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": icon("icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": icon("maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": name, "url": url, "icons": [{"src": icon("icon-192.png"), "sizes": "192x192"}]}
            for name, url in (("Videos", "/videos"), ("Shorts", "/shorts"), ("Series", "/series"), ("Live", "/live"))
        ],
    }
    return app.response_class(json.dumps(manifest, ensure_ascii=False), mimetype="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    """Service worker poori website (/) ke liye — install aur internet kam ho tab bhi app khule."""
    resp = send_from_directory(BASE_DIR / "static" / "js", "sw.js", mimetype="application/javascript", max_age=0)
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/download/android")
def download_android():
    """Android app (APK) download — static/app/HNS-TV.apk"""
    if not APK_FILE.exists():
        return render_page("Android app abhi mojood nahi ┃ HNS TV", status=404)
    return send_file(APK_FILE, mimetype="application/vnd.android.package-archive", as_attachment=True,
                     download_name="HNS-TV.apk", max_age=3600)


@app.errorhandler(404)
def not_found(_err):
    if request.path.startswith("/api/"):
        return jsonify(error="Not found"), 404
    if request.path.startswith("/static/"):
        return "Not found", 404
    return render_page("Page nahi mila ┃ HNS TV", status=404)


# ===========================================================================
# API — JSON (JavaScript aur doosri apps ke liye)
# ===========================================================================
def _int_arg(name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(request.args.get(name, default))))
    except (TypeError, ValueError):
        return default


@app.get("/api/channel")
def api_channel():
    return jsonify(store.data)


@app.get("/api/videos")
def api_videos():
    """/api/videos?type=video|short|live&topic=kashf&q=hizb&sort=recent|popular|oldest&page=1&per_page=24"""
    items = list(store.videos)
    kind, topic = request.args.get("type", ""), request.args.get("topic", "")
    q, sort = request.args.get("q", "").strip(), request.args.get("sort", "recent")
    if kind:
        items = [v for v in items if v.get("kind") == kind]
    if topic:
        items = [v for v in items if topic in v.get("topics", [])]
    if q:
        match = yt.matcher(q)
        items = [v for v in items if match(f"{v['title']} {v['clean']}")]
    if sort == "popular":
        items.sort(key=lambda v: v.get("views") or 0, reverse=True)
    elif sort == "oldest":
        items.sort(key=lambda v: v.get("date") or "")
    else:
        items.sort(key=lambda v: v.get("date") or "", reverse=True)
    page, per_page = _int_arg("page", 1, 1, 10_000), _int_arg("per_page", 24, 1, 200)
    return jsonify(total=len(items), page=page, per_page=per_page, items=items[(page - 1) * per_page: page * per_page])


@app.get("/api/videos/<video_id>")
def api_video(video_id):
    video = store.video(video_id)
    if not video:
        return jsonify(error="Video nahi mili"), 404
    in_series = [s["slug"] for s in store.data.get("series", []) if video_id in s["video_ids"]]
    return jsonify(dict(video, series=in_series))


@app.get("/api/series")
def api_series():
    return jsonify(store.data.get("series", []))


@app.get("/api/series/<slug>")
def api_series_one(slug):
    series = store.series(slug)
    if not series:
        return jsonify(error="Series nahi mili"), 404
    return jsonify(dict(series, videos=[store.video(i) for i in series["video_ids"] if store.video(i)]))


@app.get("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify(query=q, series=[], videos=[])
    match = yt.matcher(q)
    series = [s for s in store.data.get("series", []) if match(f"{s['name']} {s['title']} {s.get('urdu', '')} {s['slug']}")]
    videos = [v for v in store.videos if match(f"{v['title']} {v['clean']}")]
    return jsonify(query=q, series=series, videos=videos[:100])


@app.get("/api/posts")
def api_posts():
    return jsonify(store.data.get("posts", []))


@app.get("/api/latest")
def api_latest():
    """Website khulte hi JavaScript yahan se nayi videos poochti hai."""
    added, updated = store.check_latest()
    store.maybe_auto_refresh()
    return jsonify(added=added, updated=updated, total=len(store.videos), generated_at=store.data.get("generated_at"))


@app.get("/api/questions")
def api_questions():
    video_id = request.args.get("video", "")
    rows = get_db().execute("SELECT * FROM questions WHERE video_id = ? ORDER BY id DESC LIMIT 100", (video_id,)).fetchall()
    return jsonify([question_dict(r) for r in rows])


_recent_posts: dict = {}


@app.post("/api/questions")
def api_ask():
    payload = request.get_json(silent=True) or request.form
    if payload.get("website"):            # "honeypot" — bots yeh chhupa hua field bhar dete hain
        return jsonify(ok=True), 201
    video_id = str(payload.get("video", "")).strip()
    name = str(payload.get("name", "") or "").strip()[:60]
    question = str(payload.get("question", "") or "").strip()
    if not VIDEO_ID_RE.match(video_id):
        return jsonify(error="Video ka pata ghalat hai"), 400
    if len(question) < 5:
        return jsonify(error="Sawal thoda tafseel se likhein (kam az kam 5 huroof)"), 400
    if len(question) > 1000:
        return jsonify(error="Sawal 1000 huroof se chhota rakhein"), 400
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
    now = time.time()
    hits = [t for t in _recent_posts.get(ip, []) if now - t < 600]
    if len(hits) >= 5:
        return jsonify(error="Aap ne bohat sawal bhej diye — 10 minute baad koshish karein"), 429
    _recent_posts[ip] = hits + [now]
    db = get_db()
    cur = db.execute("INSERT INTO questions (video_id, name, question, created_at, ip) VALUES (?, ?, ?, ?, ?)",
                     (video_id, name, question, now_iso(), ip))
    db.commit()
    row = db.execute("SELECT * FROM questions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(question_dict(row)), 201


# ===========================================================================
# ADMIN PANEL — /admin  (sawalat ke jawab, YouTube data refresh)
# ===========================================================================
def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin"))
        if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
            flash("Security token purana ho gaya — dobara koshish karein.", "error")
            return redirect(url_for("admin"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if secrets.compare_digest(request.form.get("password", "").encode(), ADMIN_PASSWORD.encode()):
            session.clear()
            session["admin"] = True
            csrf_token()
            flash("Khush aamdeed! Aap admin panel mein login ho gaye.", "ok")
        else:
            time.sleep(1)
            flash("Password ghalat hai.", "error")
        return redirect(url_for("admin"))

    if not session.get("admin"):
        return render_template("admin.html", logged_in=False, logo_url=store.data.get("channel", {}).get("avatar"))

    show = "all" if request.args.get("show") == "all" else "pending"
    where = "" if show == "all" else "WHERE answer = ''"
    db = get_db()
    rows = db.execute(f"SELECT * FROM questions {where} ORDER BY id DESC LIMIT 300").fetchall()
    stats = db.execute("SELECT COUNT(*) AS total, COALESCE(SUM(answer = ''), 0) AS pending FROM questions").fetchone()
    questions = []
    for row in rows:
        q = question_dict(row)
        video = store.video(row["video_id"])
        q["video_title"] = video["clean"] if video else row["video_id"]
        q["video_kind"] = video["kind"] if video else "video"
        questions.append(q)
    data = store.data
    return render_template(
        "admin.html", logged_in=True, questions=questions, show=show, stats=stats,
        videos_count=len(data.get("videos", [])), series_count=len(data.get("series", [])),
        generated_at=data.get("generated_at", "—"), refreshing=store.refreshing, last_error=store.last_error,
        rss_minutes=RSS_CHECK_MINUTES, default_password=(ADMIN_PASSWORD == "hnstv123"),
        logo_url=data.get("channel", {}).get("avatar"), paid_orders=admin_orders(), merchant_qr=qr_setting())


@app.post("/admin/answer/<int:qid>")
@admin_required
def admin_answer(qid):
    answer = request.form.get("answer", "").strip()[:3000]
    db = get_db()
    db.execute("UPDATE questions SET answer = ?, answered_at = ? WHERE id = ?", (answer, now_iso() if answer else None, qid))
    db.commit()
    flash("Jawab save ho gaya ✅ — ab website par nazar aa raha hai." if answer else "Jawab hata diya gaya.", "ok")
    return redirect(url_for("admin", show=request.form.get("show", "pending")))


@app.post("/admin/delete/<int:qid>")
@admin_required
def admin_delete(qid):
    db = get_db()
    db.execute("DELETE FROM questions WHERE id = ?", (qid,))
    db.commit()
    flash("Sawal delete ho gaya.", "ok")
    return redirect(url_for("admin", show=request.form.get("show", "pending")))


@app.post("/admin/paid/review/<order_id>")
@admin_required
def review_paid_order(order_id):
    action = request.form.get("action", "")
    if review(order_id, action):
        flash("Payment approved — course access granted." if action == "approve" else "Receipt rejected.", "ok")
    else:
        flash("Order not found or already reviewed.", "error")
    return redirect(url_for("admin") + "#payments")


@app.post("/admin/paid/qr")
@admin_required
def upload_merchant_qr():
    file = request.files.get("qr")
    if not file or not file.filename:
        flash("Choose your official Easypaisa QR image.", "error")
    else:
        try:
            save_qr(file)
            flash("Official Easypaisa QR saved. It is now shown at checkout.", "ok")
        except ValueError as exc:
            flash(str(exc), "error")
    return redirect(url_for("admin") + "#payments")


@app.post("/admin/refresh")
@admin_required
def admin_refresh():
    if store.full_refresh(background=True):
        flash("YouTube se poora data refresh shuru ho gaya — 1 minute baad page reload karein.", "ok")
    else:
        flash("Refresh pehle se chal raha hai…", "warn")
    return redirect(url_for("admin"))


@app.get("/admin/logout")
def admin_logout():
    session.clear()
    flash("Aap logout ho gaye.", "ok")
    return redirect(url_for("admin"))


# ===========================================================================
# START
# ===========================================================================
def _lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")  # Windows CMD mein Urdu/emoji ka masla na ho
    except Exception:  # noqa: BLE001
        pass
    if not store.videos:
        print("data/channel.json khaali hai — YouTube se data download ho raha hai (1-2 minute)…")
        store.full_refresh(background=False)
    lan = _lan_ip()
    print("\n" + "=" * 60)
    print("  HNS TV website chal rahi hai!   (band karne ke liye: CTRL + C)")
    print(f"  Computer par:            http://127.0.0.1:{PORT}")
    if lan:
        print(f"  Mobile par (same WiFi):  http://{lan}:{PORT}")
    print(f"  Admin panel:             http://127.0.0.1:{PORT}/admin")
    if ADMIN_PASSWORD == "hnstv123":
        print("  ⚠ Admin password abhi 'hnstv123' hai — app.py mein ADMIN_PASSWORD badal lein.")
    print("=" * 60 + "\n")
    if os.environ.get("HNSTV_OPEN_BROWSER") == "1":  # run.bat / run.sh se chalane par browser khud khul jata hai
        import webbrowser
        threading.Timer(1.5, webbrowser.open, [f"http://127.0.0.1:{PORT}"]).start()
    app.run(host="0.0.0.0", port=PORT, debug=os.environ.get("HNSTV_DEBUG") == "1", threaded=True)
