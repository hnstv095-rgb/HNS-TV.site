#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
youtube_data.py — HNS TV ke YouTube channel ka saara data nikalne wali file
==========================================================================

Yeh file YouTube channel (@HNStvIslamic) se yeh sab nikalti hai:
  • Videos, Shorts aur Live streams  (title, views, duration, date)
  • Playlists  → website par "Series" ban jati hain
  • Channel info (logo, banner, subscribers, total views)

Istemal (CMD / Terminal mein):

    python youtube_data.py

Yeh  data/channel.json  ko naye data se update kar degi.
Website (app.py) bhi isi file ke functions use karti hai, is liye nayi videos
khud-ba-khud website par aa jati hain. Is file ke liye koi extra library nahi
chahiye — sirf Python 3.8+.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# 1) SETTINGS — kisi aur channel ke liye sirf yeh 3 lines badlein
# ---------------------------------------------------------------------------
SITE_NAME = "HNS TV"
CHANNEL_HANDLE = "@HNStvIslamic"
CHANNEL_ID = "UCzaQc45tPhPzy0Wp61-r5WQ"

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "channel.json"

CHANNEL_URL = f"https://www.youtube.com/{CHANNEL_HANDLE}"
RSS_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
BROWSE_API = "https://www.youtube.com/youtubei/v1/browse?prettyPrint=false"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+cb; SOCS=CAI",
}

# ---------------------------------------------------------------------------
# 2) SERIES (YouTube playlists) — slug, khoobsurat naam, Urdu naam, emoji
#    Nayi playlist khud add ho jati hai; yahan likhne se sirf naam/tarteeb
#    behtar hoti hai. Isi tarteeb se website par series dikhti hain.
# ---------------------------------------------------------------------------
SERIES_META = {
    "PLaxrr4sbQqxl6HXJZJzjE0j8S60_Qjydz": ("hizbul-bahr", "Hizbul Bahr — Mukammal Silsila", "حزب البحر", "🌊"),
    "PLfZoSXHbV54k": ("sultan-ul-azkar", "Sultan ul Azkar", "سلطان الاذکار", "📿"),
    "PLYi3BSNkwL1w": ("salana-ijtima-2026", "Salana Ijtima 2026", "سالانہ اجتماع", "🕌"),
    "PLEsrpjGWt-V0": ("kashf-series", "Kashf Series", "کشف کی حقیقت", "👁️"),
    "PLaxrr4sbQqxnwjWGc_v4ydyCliA9Xo66B": ("ramadan-special-2026", "Ramadan Special Series", "رمضان المبارک", "🌙"),
    "PLaxrr4sbQqxngsUt7QdILrfgEprx59Q7J": ("istikhara-guide", "Istikhara Guide", "استخارہ", "🧭"),
    "PLaxrr4sbQqxmTglWr7vUIp5IajfyVYr6B": ("amal-e-hubb", "Amal-e-Hubb Complete Course", "عملِ حب", "💞"),
    "PLaxrr4sbQqxmjexMpSnxBobuWrJloLDyz": ("mazmoon-naveesi", "Mazmoon Naveesi (Urdu)", "مضمون نویسی", "✍️"),
    "PLaxrr4sbQqxmmHPM1RazsYKIyzOWtmKFW": ("mah-e-shaban", "Mah-e-Shaban", "ماہِ شعبان", "✨"),
    "PLMh3J3QAaLY0": ("amliyat-series", "Amliyat Series — Ilm-e-Amliyat & Abjad", "علمِ عملیات", "🔢"),
    "PLC-e1qNkhwrk": ("alif-harfi-alif-noori", "Alif Harfi, Alif Noori — Tehqeeqi Jaiza", "الف حرفی، الف نوری", "✒️"),
    "PLCrnbPMdNzZ4": ("all-videos", "HNS TV — All Videos", "تمام ویڈیوز", "📺"),
}

# ---------------------------------------------------------------------------
# 3) TOPICS (Mauzuaat) — title mein yeh alfaaz hon to video us topic mein aati hai
# ---------------------------------------------------------------------------
TOPICS = [
    {"slug": "hizbul-bahr", "name": "Hizbul Bahr", "urdu": "حزب البحر", "emoji": "🌊",
     "pattern": r"hizb|حزب"},
    {"slug": "kashf", "name": "Kashf & Muraqba", "urdu": "کشف", "emoji": "👁️",
     "pattern": r"kashf|کشف|mukashfa|muraqba|istidraj|باطنی|levels"},
    {"slug": "zikr", "name": "Zikr & Azkar", "urdu": "ذکر", "emoji": "📿",
     "pattern": r"azkar|zikr|zikar|ذکر|latifa|lataif"},
    {"slug": "tasawwuf", "name": "Tasawwuf", "urdu": "تصوف", "emoji": "🕊️",
     "pattern": r"tasawwuf|sheikh|shaikh|baiyat|nisbat|tajalli|tadalli|wilayat|ijazat|تصور|sufism|mentor|karamat|کرامت|معجزہ"},
    {"slug": "wazaif", "name": "Wazaif & Amliyat", "urdu": "وظائف", "emoji": "🤲",
     "pattern": r"wazifa|wazaif|\bamal|amliyat|\bnaqsh\b|mujarrab|مجربات|وظیفہ|عمل|rizq|رزق|\bdua\b|jado|hubb?\b"},
    {"slug": "istikhara", "name": "Istikhara", "urdu": "استخارہ", "emoji": "🧭",
     "pattern": r"istikhara|استخارہ"},
    {"slug": "ramadan", "name": "Ramadan", "urdu": "رمضان", "emoji": "🌙",
     "pattern": r"ramadan|ramzan|ramdan|roza|sehri|taraweeh|tarawe|i'?tikaf|laylat|\bqadr\b|zakat|fasting|رمضان|شبِ قدر|jumm?ah|tawbah|توبہ"},
    {"slug": "eid", "name": "Eid & Qurbani", "urdu": "عید", "emoji": "🐐",
     "pattern": r"\beid|qurbani|adha|bakra|maweshi|قربانی|ذوالحجہ"},
    {"slug": "naat", "name": "Naat, Makkah & Madina", "urdu": "نعت", "emoji": "🕋",
     "pattern": r"naat|madina|makkah|kaaba|qaba|nabawi|durood|salawat|nabi|aqa\b|ehraam|umrah|کعبہ|حبیب|درود"},
    {"slug": "taleem", "name": "Taleem & Mazmoon", "urdu": "تعلیم", "emoji": "📚",
     "pattern": r"mazmoon|مضمون|insha|essay|writing|لکھائی|الفاظ|huroof|maths|multiplication|skills"},
    {"slug": "ijtima", "name": "Ijtima & Mehfil", "urdu": "اجتماع", "emoji": "🕌",
     "pattern": r"ijtima|mehfil|gathering|اجتماع"},
    {"slug": "islah", "name": "Islahi Bayanat", "urdu": "اصلاحی بیان", "emoji": "💡",
     "pattern": r"duniya|dunya|ana parasti|hudood|fasad|فساد|shak|sunnat|shariat|sahaba|aakhirat|reminder|ita'?at|اطاعت|صحبت|mohabbat|world|depression|ڈپریشن|scholars|kalima|shaban|shab|شعبان"},
]
_TOPIC_RE = [(t["slug"], re.compile(t["pattern"], re.I)) for t in TOPICS]


# ===========================================================================
# Chhote helper functions
# ===========================================================================
def http_get(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read().decode("utf-8", "replace")


def http_post_json(url: str, payload: dict, timeout: int = 25) -> dict:
    body = json.dumps(payload).encode("utf-8")
    headers = dict(HEADERS, **{"Content-Type": "application/json", "Origin": "https://www.youtube.com"})
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8", "replace"))


def find_all(obj, key: str, out: list | None = None) -> list:
    """JSON ke andar kisi bhi gehrai par `key` dhoondta hai (tarteeb ke saath)."""
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            find_all(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            find_all(v, key, out)
    return out


def text_of(t) -> str:
    if not t:
        return ""
    if isinstance(t, str):
        return t
    if "simpleText" in t:
        return t["simpleText"]
    if "runs" in t:
        return "".join(r.get("text", "") for r in t["runs"])
    return t.get("content", "")


def parse_views(text: str) -> int:
    """'1.2K views' → 1200,  '349' → 349"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*([KMB])?", (text or "").replace(",", ""), re.I)
    if not m:
        return 0
    n = float(m.group(1))
    n *= {"K": 1e3, "M": 1e6, "B": 1e9}.get((m.group(2) or "").upper(), 1)
    return int(round(n))


_REL = re.compile(r"(\d+)\s*(seconds?|secs?|s|minutes?|mins?|m(?!o)|hours?|h|days?|d|weeks?|w|months?|mo|years?|y)\b", re.I)


def estimate_date(text: str, now: datetime) -> str | None:
    """'3 months ago' / '11d ago' / 'Streamed 2mo ago' → andaazan date (YYYY-MM-DD)"""
    m = _REL.search(text or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("y"):
        delta = timedelta(days=365 * n)
    elif unit.startswith("mo"):
        delta = timedelta(days=30 * n)
    elif unit.startswith("w"):
        delta = timedelta(weeks=n)
    elif unit.startswith("d"):
        delta = timedelta(days=n)
    elif unit.startswith("h"):
        delta = timedelta(hours=n)
    elif unit.startswith("m"):
        delta = timedelta(minutes=n)
    else:
        delta = timedelta(seconds=n)
    return (now - delta).strftime("%Y-%m-%d")


_GENERIC_TAGS = re.compile(
    r"^(youtubeshorts|shorts?|ytshorts?|shortfeed|shortvideo|shortyoutubesearch|viral\w*|vairl|vairalvideo|top\w*|"
    r"growmyaccount|trending\w*|ytstudio|ytcontent|youtube\w*|4kwatchtime|discoverpakistan|unescosite|like|love|"
    r"hnstv\w*|education|islamicvideo|islamiccontent|knowledge|motivation)$", re.I)


def clean_title(raw: str) -> str:
    """Title se #hashtags, links aur faltu brackets hata kar saaf title banata hai."""
    t = re.sub(r"https?://\S+", " ", raw or "")
    t = re.sub(r"#[^\s#]*", " ", t)
    t = t.replace("**", "")
    t = re.sub(r"[\[\]]", " | ", t)
    t = re.sub(r"[“”\"]", "", t)
    t = re.sub(r"\(\s*\)", " ", t)
    t = re.sub(r"\s*\|\s*(\|\s*)+", " | ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[|\-–—:.\s]+|[|\-–—:.\s]+$", "", t).strip()
    if len(t) < 3:  # sirf hashtags wala title → hashtags se naam banayein
        tags = [x[1:] for x in re.findall(r"#[^\s#]+", raw or "")]
        tags = [re.sub(r"([a-z])([A-Z])", r"\1 \2", x) for x in tags if not _GENERIC_TAGS.match(x)]
        t = " · ".join(x[:1].upper() + x[1:] for x in tags[:3]) or "HNS TV Islamic Short"
    return t


def topics_of(title: str) -> list[str]:
    return [slug for slug, rx in _TOPIC_RE if rx.search(title or "")]


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60].strip("-")


def short_text(text: str, limit: int = 160) -> str:
    t = re.sub(r"#[^\s#]+", "", text or "")
    t = re.sub(r"[*\s]+", " ", t).strip()
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"


def thumb_url(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def make_video(vid: str, title: str, kind: str, views: int = 0, date: str | None = None, duration: str = "") -> dict:
    return {"id": vid, "title": title, "clean": clean_title(title), "kind": kind, "views": int(views or 0),
            "date": date, "duration": duration or "", "topics": topics_of(title)}


# --- Search (Roman Urdu spelling ka farq bhi chal jata hai: bahr / bahar) ---
def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (s or "").lower())).strip()


def _skeleton(s: str) -> str:
    return re.sub(r"[aeiouy\s_-]", "", _normalize(s))


def matcher(query: str):
    terms = [t for t in _normalize(query).split(" ") if t]

    def match(text: str) -> bool:
        if not terms:
            return False
        norm, sk = _normalize(text), _skeleton(text)
        for term in terms:
            if term in norm:
                continue
            tsk = _skeleton(term)
            if len(term) >= 4 and len(tsk) >= 3 and tsk in sk:
                continue
            return False
        return True

    return match


# ===========================================================================
# YouTube se data nikalna
# ===========================================================================
def _page(url: str, attempts: int = 3):
    """YouTube page kholkar uske andar ka JSON (ytInitialData) nikalta hai.
    YouTube kabhi kabhi alag qism ka page bhej deta hai, is liye 3 dafa koshish."""
    html, m = "", None
    for attempt in range(attempts):
        try:
            html = http_get(url)
        except Exception:  # noqa: BLE001
            if attempt == attempts - 1:
                raise
            html = ""
        m = (re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", html, re.S)
             or re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});', html, re.S))
        if m:
            break
        time.sleep(1.5 * (attempt + 1))
    if not m:
        raise RuntimeError(f"YouTube page se data nahi mila: {url}")
    ver = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
    vis = re.search(r'"VISITOR_DATA":"([^"]+)"', html)
    return json.loads(m.group(1)), (ver.group(1) if ver else "2.20250101.00.00"), (vis.group(1) if vis else "")


def _browse(token: str, ver: str, visitor: str) -> dict:
    """Agle page ki videos (continuation) mangwata hai."""
    payload = {"context": {"client": {"clientName": "WEB", "clientVersion": ver, "hl": "en", "gl": "US",
                                      "visitorData": visitor}}, "continuation": token}
    return http_post_json(BROWSE_API, payload)


def _first_token(obj) -> str | None:
    for c in find_all(obj, "continuationItemRenderer"):
        token = (((c or {}).get("continuationEndpoint") or {}).get("continuationCommand") or {}).get("token")
        if token:
            return token
    return None


def _duration(node) -> str:
    for badge in find_all(node, "thumbnailBadgeViewModel"):
        text = (badge or {}).get("text", "") if isinstance(badge, dict) else ""
        if re.search(r"\d+:\d+", text):
            return text
    for item in find_all(node, "lengthText"):
        if text_of(item):
            return text_of(item)
    for overlay in find_all(node, "thumbnailOverlayTimeStatusRenderer"):
        text = text_of((overlay or {}).get("text"))
        if re.search(r"\d+:\d+", text):
            return text
    return ""


def _parse_items(items: list):
    """Channel tab ke items (videos / shorts / live) ko simple dict mein badalta hai."""
    out, token = [], None
    for it in items or []:
        if not isinstance(it, dict):
            continue
        if "continuationItemRenderer" in it:
            token = (((it["continuationItemRenderer"].get("continuationEndpoint") or {})
                      .get("continuationCommand") or {}).get("token"))
            continue
        c = (it.get("richItemRenderer") or {}).get("content") or it
        if "videoRenderer" in c:
            v = c["videoRenderer"]
            out.append({"id": v.get("videoId"), "title": text_of(v.get("title")), "views": text_of(v.get("viewCountText")),
                        "published": text_of(v.get("publishedTimeText")), "duration": _duration(v)})
        elif "shortsLockupViewModel" in c:
            s = c["shortsLockupViewModel"]
            vid = (((s.get("onTap") or {}).get("innertubeCommand") or {}).get("reelWatchEndpoint") or {}).get("videoId") \
                or (s.get("entityId") or "").replace("shorts-shelf-item-", "")
            om = s.get("overlayMetadata") or {}
            out.append({"id": vid, "title": (om.get("primaryText") or {}).get("content", ""),
                        "views": (om.get("secondaryText") or {}).get("content", ""), "published": "", "duration": ""})
        elif "reelItemRenderer" in c:
            s = c["reelItemRenderer"]
            out.append({"id": s.get("videoId"), "title": text_of(s.get("headline")),
                        "views": text_of(s.get("viewCountText")), "published": "", "duration": ""})
        elif "lockupViewModel" in c:
            lv = c["lockupViewModel"]
            md = (lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}
            rows = []
            for row in ((md.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []:
                for part in row.get("metadataParts") or []:
                    rows.append(((part or {}).get("text") or {}).get("content", ""))
            out.append({"id": lv.get("contentId"), "title": (md.get("title") or {}).get("content", ""),
                        "views": rows[0] if rows else "", "published": rows[1] if len(rows) > 1 else "",
                        "duration": _duration(lv)})
    return [v for v in out if v.get("id")], token


def fetch_tab(tab: str, log=print):
    """Channel ka ek tab ('videos', 'shorts', 'streams') — saare pages ke saath."""
    page = _page(f"{CHANNEL_URL}/{tab}")
    data, ver, visitor = page
    tabs = ((data.get("contents") or {}).get("twoColumnBrowseResultsRenderer") or {}).get("tabs") or []
    selected = next((t["tabRenderer"] for t in tabs if (t.get("tabRenderer") or {}).get("selected")), None)
    grid = ((selected or {}).get("content") or {}).get("richGridRenderer")
    if not grid:
        log(f"  – {tab}: koi item nahi mila")
        return [], page
    items, token = _parse_items(grid.get("contents") or [])
    pages = 0
    while token and pages < 50:
        res = _browse(token, ver, visitor)
        batch = [x for group in find_all(res, "continuationItems") for x in (group or [])]
        more, token = _parse_items(batch)
        if not more:
            break
        items += more
        pages += 1
        time.sleep(0.25)
    log(f"  ✓ {tab}: {len(items)}")
    return items, page


def fetch_playlists(log=print) -> list[dict]:
    data, ver, visitor = _page(f"{CHANNEL_URL}/playlists")
    found, seen = [], set()

    def collect(obj):
        for lv in find_all(obj, "lockupViewModel"):
            pid = (lv or {}).get("contentId")
            if lv.get("contentType") != "LOCKUP_CONTENT_TYPE_PLAYLIST" or not pid or pid in seen:
                continue
            seen.add(pid)
            md = (lv.get("metadata") or {}).get("lockupMetadataViewModel") or {}
            urls = [s.get("url") for group in find_all(lv.get("contentImage") or {}, "sources")
                    for s in (group or []) if isinstance(s, dict) and s.get("url")]
            found.append({"id": pid, "title": (md.get("title") or {}).get("content", ""), "thumb": urls[0] if urls else ""})
        for gp in find_all(obj, "gridPlaylistRenderer"):  # purana YouTube layout
            pid = (gp or {}).get("playlistId")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            thumbs = (find_all(gp.get("thumbnail") or {}, "thumbnails") or [[]])[0]
            found.append({"id": pid, "title": text_of(gp.get("title")), "thumb": thumbs[-1].get("url", "") if thumbs else ""})

    collect(data.get("contents") or {})
    token, pages = _first_token(data.get("contents") or {}), 0
    while token and pages < 5:
        res = _browse(token, ver, visitor)
        before = len(found)
        collect(res)
        if len(found) == before:
            break
        token, pages = _first_token(res), pages + 1
    log(f"  ✓ playlists: {len(found)}")
    return found


def _playlist_ids(obj) -> list[str]:
    ids = [v.get("videoId") for v in find_all(obj, "playlistVideoRenderer") if isinstance(v, dict)]
    if not ids:
        ids = [lv.get("contentId") for lv in find_all(obj, "lockupViewModel")
               if isinstance(lv, dict) and lv.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO"]
    return [i for i in ids if i]


def fetch_playlist(pid: str):
    """Ek playlist ki saari video IDs aur description."""
    data, ver, visitor = _page(f"https://www.youtube.com/playlist?list={pid}")
    contents = data.get("contents") or {}
    ids = _playlist_ids(contents)
    token, pages = _first_token(contents), 0
    while token and pages < 20:
        res = _browse(token, ver, visitor)
        more = _playlist_ids(res)
        if not more:
            break
        ids += more
        token, pages = _first_token(res), pages + 1
    desc = ""
    for h in find_all(data, "playlistHeaderRenderer"):
        desc = text_of((h or {}).get("descriptionText"))
        if desc:
            break
    if not desc:
        for d in find_all(data, "descriptionPreviewViewModel"):
            desc = (((d or {}).get("description")) or {}).get("content", "")
            if desc:
                break
    seen: set = set()
    return [i for i in ids if not (i in seen or seen.add(i))], desc


def parse_channel_info(page, log=print) -> dict:
    """Logo, banner, subscribers, total views, joining date."""
    data, ver, visitor = page
    info: dict = {}
    meta = (data.get("metadata") or {}).get("channelMetadataRenderer") or {}
    info["title"] = meta.get("title", "")
    info["description"] = meta.get("description", "")
    thumbs = (meta.get("avatar") or {}).get("thumbnails") or []
    if thumbs and thumbs[0].get("url"):
        info["avatar"] = re.sub(r"=s\d+", "=s240", thumbs[0]["url"], count=1)
    header = data.get("header") or {}
    for banner in find_all(header, "imageBannerViewModel"):
        sources = ((banner or {}).get("image") or {}).get("sources") or []
        if sources:
            info["banner"] = min(sources, key=lambda s: abs((s.get("width") or 0) - 1707)).get("url", "")
            break
    for parts in find_all(header, "metadataParts"):
        for part in parts or []:
            text = ((part or {}).get("text") or {}).get("content", "")
            if "subscriber" in text:
                info["subscribers"] = text.split(" ")[0]
            elif re.search(r"\bvideos?\b", text):
                info["videos_count"] = parse_views(text)
    try:  # "About" wala hissa: total views, joined date, country
        tokens = [c.get("token") for c in find_all(header, "continuationCommand") if isinstance(c, dict) and c.get("token")]
        if tokens:
            about = next(iter(find_all(_browse(tokens[0], ver, visitor), "aboutChannelViewModel")), None) or {}
            if about.get("subscriberCountText"):
                info["subscribers"] = about["subscriberCountText"].split(" ")[0]
            if about.get("viewCountText"):
                info["views"] = about["viewCountText"].split(" ")[0]
            joined = text_of(about.get("joinedDateText"))
            if joined:
                info["joined"] = joined.replace("Joined", "").strip()
            if about.get("country"):
                info["country"] = about["country"]
            if about.get("videoCountText"):
                info["videos_count"] = parse_views(about["videoCountText"])
    except Exception as exc:  # noqa: BLE001
        log(f"  ⚠ about info nahi mili: {exc}")
    return info


NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}


def _iso_utc(value: str) -> str | None:
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return (value or "")[:10] or None


def fetch_rss() -> list[dict]:
    """Channel ki RSS feed — sab se nayi 15 videos (bilkul sahi date aur views ke saath)."""
    root = ET.fromstring(http_get(RSS_URL))
    out = []
    for entry in root.findall("atom:entry", NS):
        vid = entry.findtext("yt:videoId", "", NS)
        if not vid:
            continue
        link = entry.find("atom:link", NS)
        href = link.get("href", "") if link is not None else ""
        stats = entry.find("media:group/media:community/media:statistics", NS)
        out.append({
            "id": vid,
            "title": entry.findtext("atom:title", "", NS),
            "date": _iso_utc(entry.findtext("atom:published", "", NS)),
            "views": int(stats.get("views", "0") or 0) if stats is not None else 0,
            "kind": "short" if "/shorts/" in href else "video",
        })
    return out


def _run_text(run: dict) -> str:
    """Post ke text ka ek hissa — YouTube chhote kiye gaye links (…) ko poora link banata hai."""
    nav = run.get("navigationEndpoint") or {}
    vid = (nav.get("watchEndpoint") or {}).get("videoId")
    if vid:
        return f"https://youtu.be/{vid}"
    url = (nav.get("urlEndpoint") or {}).get("url") or ""
    if url:
        if "youtube.com/redirect" in url:
            target = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("q")
            if target:
                return target[0]
        if url.startswith("http"):
            return url
    return run.get("text", "")


def _best_image(image: dict, target: int = 720) -> str:
    thumbs = (image or {}).get("thumbnails") or []
    if not thumbs:
        return ""
    url = min(thumbs, key=lambda t: abs((t.get("width") or 0) - target)).get("url", "")
    return f"https:{url}" if url.startswith("//") else url


def fetch_posts(log=print) -> list[dict]:
    """Channel ke Community Posts (text, tasveerein, likes) — YouTube app ke "Posts" tab jaise."""
    data, ver, visitor = _page(f"{CHANNEL_URL}/posts")
    contents = data.get("contents") or {}
    threads = find_all(contents, "backstagePostThreadRenderer")
    token, pages = _first_token(contents), 0
    while token and pages < 5:
        res = _browse(token, ver, visitor)
        more = find_all(res, "backstagePostThreadRenderer")
        if not more:
            break
        threads += more
        token, pages = _first_token(res), pages + 1
    now = datetime.now(timezone.utc)
    posts, seen = [], set()
    for thread in threads:
        p = ((thread or {}).get("post") or {}).get("backstagePostRenderer") or {}
        pid = p.get("postId")
        if not pid or pid in seen:
            continue
        seen.add(pid)
        text = "".join(_run_text(r) for r in (p.get("contentText") or {}).get("runs") or []).strip()
        att = p.get("backstageAttachment") or {}
        images = [u for u in (_best_image((im or {}).get("image")) for im in find_all(att, "backstageImageRenderer")) if u]
        video_ids = [v.get("videoId") for v in find_all(att, "videoRenderer") if isinstance(v, dict) and v.get("videoId")]
        video_ids += re.findall(r"(?:youtu\.be/|[?&]v=|/shorts/)([\w-]{11})", text)
        published = text_of(p.get("publishedTimeText"))
        posts.append({"id": pid, "text": text, "images": images, "video_ids": list(dict.fromkeys(video_ids)),
                      "votes": parse_views(text_of(p.get("voteCount"))), "published": published,
                      "date": estimate_date(published, now)})
    log(f"  ✓ posts: {len(posts)}")
    return posts


def check_embeddable(video_ids, workers: int = 12) -> set:
    """Kaunsi videos website ke andar NAHI chal saktin (channel ne YouTube par embedding band ki ho)."""
    def blocked(vid):
        url = f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={vid}"
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=15)
            return None
        except urllib.error.HTTPError as exc:
            return vid if exc.code in (401, 403) else None
        except Exception:  # noqa: BLE001  (internet ka masla → video ko blocked na samjhein)
            return None

    with ThreadPoolExecutor(workers) as pool:
        return {v for v in pool.map(blocked, list(video_ids)) if v}


def _safe(fn, log, label):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        log(f"  ⚠ {label}: {exc}")
        return None


# ===========================================================================
# Poora data set banana (purane data ke saath milakar — kuch fail ho to purana rehta hai)
# ===========================================================================
def build_dataset(previous: dict | None = None, log=print) -> dict:
    now = datetime.now(timezone.utc)
    prev = previous if previous is not None else (load_data() or {})
    prev_videos = {v["id"]: v for v in prev.get("videos", [])}
    prev_series = {s["id"]: s for s in prev.get("series", [])}

    log("▶ YouTube se videos aa rahi hain…")
    raw_videos, first_page = fetch_tab("videos", log)
    info = parse_channel_info(first_page, log)
    raw_shorts = _safe(lambda: fetch_tab("shorts", log)[0], log, "shorts")
    raw_live = _safe(lambda: fetch_tab("streams", log)[0], log, "live")
    rss = _safe(fetch_rss, log, "rss") or []
    rss_map = {r["id"]: r for r in rss}

    def convert(items, kind):
        out = []
        for r in items or []:
            old, fresh = prev_videos.get(r["id"], {}), rss_map.get(r["id"], {})
            date = fresh.get("date") or old.get("date") or estimate_date(r.get("published", ""), now)
            views = max(parse_views(r.get("views", "")), fresh.get("views", 0))
            out.append(make_video(r["id"], r.get("title") or old.get("title", ""), kind, views, date,
                                  r.get("duration") or old.get("duration", "")))
        return out

    groups = {"video": convert(raw_videos, "video"), "live": convert(raw_live, "live"), "short": convert(raw_shorts, "short")}
    for kind, items in groups.items():
        if not items:  # yeh hissa na mil saka → purana data rakhein
            groups[kind] = [v for v in prev_videos.values() if v.get("kind") == kind]

    videos, seen = [], set()
    for v in groups["video"] + groups["live"] + groups["short"]:
        if v["id"] not in seen:
            seen.add(v["id"])
            videos.append(v)
    for r in reversed(rss):  # bilkul nayi video jo abhi tabs mein nahi aayi
        if r["id"] not in seen:
            seen.add(r["id"])
            videos.insert(0, make_video(r["id"], r["title"], r["kind"], r["views"], r["date"]))

    log("▶ Check: kaunsi videos website ke andar chal sakti hain…")
    blocked = _safe(lambda: check_embeddable([v["id"] for v in videos]), log, "embed check")
    if blocked is None:  # check na ho saka → purani maloomat rakhein
        blocked = {vid for vid, v in prev_videos.items() if v.get("embed") is False}
    for v in videos:
        if v["id"] in blocked:
            v["embed"] = False
        else:
            v.pop("embed", None)
    log(f"  ✓ {len(videos) - len(blocked)} website par chalengi, {len(blocked)} sirf YouTube par")

    log("▶ Community posts aa rahe hain…")
    posts = _safe(lambda: fetch_posts(log), log, "posts")
    if posts is None:
        posts = list(prev.get("posts", []))

    log("▶ Playlists (series) aa rahi hain…")
    playlists = _safe(lambda: fetch_playlists(log), log, "playlists")
    if playlists is None:
        series = list(prev.get("series", []))
    else:
        order = {pid: i for i, pid in enumerate(SERIES_META)}
        playlists.sort(key=lambda p: order.get(p["id"], len(order)))
        series, used = [], set()
        for p in playlists:
            old = prev_series.get(p["id"], {})
            res = _safe(lambda: fetch_playlist(p["id"]), log, f"playlist {p['title']}")
            ids, desc = res if res else (old.get("video_ids", []), old.get("description", ""))
            ids = [i for i in ids if i in seen]
            if not ids:
                continue
            slug, name, urdu, emoji = SERIES_META.get(p["id"]) or (slugify(p["title"]) or p["id"].lower(), p["title"], "", "📺")
            base, n = slug, 2
            while slug in used:
                slug, n = f"{base}-{n}", n + 1
            used.add(slug)
            series.append({"id": p["id"], "slug": slug, "name": name, "urdu": urdu, "emoji": emoji, "title": p["title"],
                           "description": (desc or old.get("description", "")).replace("\r", "").strip(),
                           "thumb": p.get("thumb") or old.get("thumb", ""), "video_ids": ids})
            time.sleep(0.2)
        log(f"  ✓ series: {len(series)}")

    old_ch = prev.get("channel", {})
    channel = {
        "id": CHANNEL_ID, "handle": CHANNEL_HANDLE, "name": SITE_NAME, "url": CHANNEL_URL,
        "title": info.get("title") or old_ch.get("title", ""),
        "description": info.get("description") or old_ch.get("description", ""),
        "avatar": info.get("avatar") or old_ch.get("avatar", ""),
        "banner": info.get("banner") or old_ch.get("banner", ""),
        "subscribers": info.get("subscribers") or old_ch.get("subscribers", ""),
        "views": info.get("views") or old_ch.get("views", ""),
        "joined": info.get("joined") or old_ch.get("joined", ""),
        "country": info.get("country") or old_ch.get("country", ""),
        "videos_count": info.get("videos_count") or len(videos),
    }
    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": channel,
        "topics": [{k: t[k] for k in ("slug", "name", "urdu", "emoji")} for t in TOPICS],
        "series": series,
        "videos": videos,
        "posts": posts,
    }


def load_data(path: Path = DATA_FILE) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_data(data: dict, path: Path = DATA_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    try:
        sys.stdout.reconfigure(errors="replace")  # Windows CMD mein Urdu/emoji ka masla na ho
    except Exception:  # noqa: BLE001
        pass
    print("=" * 58)
    print(f"  {SITE_NAME} — YouTube data update ({CHANNEL_HANDLE})")
    print("=" * 58)
    start = time.time()
    data = build_dataset()
    save_data(data)
    kinds = {k: sum(1 for v in data["videos"] if v["kind"] == k) for k in ("video", "short", "live")}
    print(f"\n✅ Mukammal! {len(data['videos'])} items ({kinds['video']} videos, {kinds['short']} shorts, "
          f"{kinds['live']} live), {len(data['series'])} series aur {len(data.get('posts', []))} posts "
          f"→ {DATA_FILE.name}  ({time.time() - start:.1f}s)")


if __name__ == "__main__":
    main()
