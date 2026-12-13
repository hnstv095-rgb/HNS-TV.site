# 📺 HNS TV — Website + 📱 Mobile App
### (Python Flask + HTML + CSS + JavaScript + Android App)

**HNS TV** YouTube channel ([@HNStvIslamic](https://www.youtube.com/@HNStvIslamic)) ki mukammal website aur mobile app —
muft.pk jaisa design, channel ki **saari videos, shorts, live streams, playlists (series) aur community posts** ke saath.

---

## 🔒 Paid Videos & Easypaisa

See **[PAID_SETUP.md](PAID_SETUP.md)** for the two paid playlists, Rs. 2,250 pricing, Easypaisa QR upload, receipt verification and APK setup.

---

## 🔐 Accounts / Login / Password Reset

See **[AUTH_SETUP.md](AUTH_SETUP.md)** for secure SQLite authentication, protected sections, SMTP email setup and tests.

---

## 📱 Mobile mein kaise daalein — موبائل میں ایپ

Teen tareeqe hain — jo aasaan lage:

### 1) Android App (APK) — seedha install
- Website ke **📱 App** page par **"HNS-TV.apk Download"** dabayein
  (ya file: `static/app/HNS-TV.apk` — WhatsApp par bhi bhej sakte hain).
- File kholein → mobile poochay to **"Is source se allow karein / Install unknown apps"** ON karein → **Install** → **Open** ✅
- App mein: saari videos, shorts, series, posts — YouTube / WhatsApp ke links unki apni apps mein khulte hain,
  video full screen hoti hai, back button kaam karta hai.

### 2) Android (Chrome) — "Install app"
- Website Chrome mein kholein → neeche **"HNS TV App — Install"** banner ya **📱 App** page ka button dabayein.
- Ya Chrome menu **⋮ → "Install app" / "Add to Home screen"**.

### 3) iPhone / iPad (Safari)
- Website **Safari** mein kholein → neeche **Share ⬆️** → **"Add to Home Screen" ➕** → **Add** ✅

> Install hone ke baad HNS TV ka icon home screen par aa jata hai aur app full screen khulti hai.
> "Install app" wala tareeqa (2 aur 3) tab poori tarah chalta hai jab website **https://** par host ho (neeche dekhein).

---

## 🚀 Website chalane ka tareeqa (Computer)

### Windows
1. **Python install karein:** <https://www.python.org/downloads/> — install karte waqt **"Add Python to PATH"** ✅ tick karein.
2. Is folder mein **`run.bat`** par **double-click** karein.
3. Browser khud khul jayega: **<http://127.0.0.1:5000>** 🎉

### CMD / Terminal se (Windows, Mac, Linux)
```bash
cd hnstv-python
pip install -r requirements.txt
python app.py
```
(Mac/Linux par `python3 app.py` ya `bash run.sh`)

### Mobile par (same WiFi)
`python app.py` chalane par jo `Mobile par (same WiFi): http://192.168.x.x:5000` likha aata hai, woh mobile ke browser mein kholein.

---

## 📁 Kaunsi file kya karti hai — فائلوں کی تفصیل

```
hnstv-python/
├── app.py               ← 🐍 PYTHON: saare pages, API, sawal/jawab, admin panel, manifest, APK download
├── youtube_data.py      ← 🐍 PYTHON: YouTube se videos / shorts / live / playlists / posts nikalta hai
├── requirements.txt     ← zaroori library (Flask)
├── run.bat / run.sh     ← website chalu karne ke liye (Windows / Mac-Linux)
├── Procfile             ← internet par host karne ke liye (Render / Railway)
│
├── templates/           ← 📄 HTML
│   ├── index.html       ← website ka dhancha: header, menu, footer, mobile tabs, install banner
│   └── admin.html       ← admin panel (sawalat ke jawab)
│
├── static/
│   ├── css/style.css    ← 🎨 CSS: poora design (rang, layout, mobile, app page)
│   ├── js/              ← ⚡ JAVASCRIPT
│   │   ├── app.js       ← shuruaat: router, search, buttons, install banner, APK download
│   │   ├── pages.js     ← saare pages: Home, Videos, Shorts, Series, Watch, Live, Posts, App, About…
│   │   ├── components.js← cards, YouTube player, shorts player, channel header, posts, sawal box
│   │   ├── core.js      ← data, search, Meri List, history, mobile app (install) ka code
│   │   ├── code.js      ← 💻 "Source Code" page: har file Copy / Download / poora ZIP
│   │   ├── zip.js       ← ZIP file banane ka code (koi library nahi)
│   │   ├── icons.js     ← icons (SVG)
│   │   └── sw.js        ← Service Worker: install + internet kam ho tab bhi app khule
│   ├── icons/           ← 📱 app icons (Android, iPhone, install)
│   ├── app/HNS-TV.apk   ← 📱 Android app (download button yahi file deta hai)
│   └── images/          ← hero.jpg, logo.svg
│
├── android-app/         ← 🤖 ANDROID APP ka source code
│   ├── AndroidManifest.xml
│   ├── src/com/hnstv/app/MainActivity.java   ← app ka code (WebView, full screen video, back button)
│   ├── res/             ← app icon + rang
│   ├── assets/web/index.html                ← app ke andar website ki copy
│   └── build_apk.sh     ← nayi APK banane ka script
│
└── data/
    ├── channel.json     ← channel ka saara data (193 videos, 10 series, 9 posts) — khud update hota hai
    └── hnstv.db         ← sawal/jawab ka database (pehli dafa chalane par khud banta hai)
```

---

## ✨ Website / App mein kya kya hai

| Page | Kya hai |
|---|---|
| **Home** | hero slides, **YouTube app jaisa channel header** (Home · Videos · Shorts · Live · Playlists · Posts), series, latest videos, shorts, topics, popular, live, posts, app install |
| **Videos** | 110 videos — search, filter (Videos / Live / Shorts), sort, topics, Load More |
| **Shorts** | 83 shorts — popup player, swipe se agla-pichla |
| **Series** | 10 playlists — player + episodes list + progress + agla episode khud chalta hai |
| **Watch** | har video: Save, Share (WhatsApp/Facebook), Up Next, **Apna Sawal Poochein** |
| **Live** | live stream player + pichli live recordings |
| **Posts** | channel ke **Community Posts** — text, tasveerein, likes, video links |
| **📱 App** | 1-tap install, Android APK download, Android/iPhone steps, QR code (computer se mobile par) |
| **About · Meri List** | channel ka taaruf, ulama · saved videos aur history |

**Python ki wajah se:** nayi videos har 15 minute mein khud aati hain · har 24 ghante poora data refresh ·
sawal/jawab database · WhatsApp par share karne se video ki tasveer/title ka preview.

Agar kisi video ki embedding channel ne band ki ho to website/app mein **"YouTube par dekhein"** button aa jata hai
(mobile par YouTube app khulti hai). Abhi saari 193 videos website ke andar chal sakti hain ✅

---

## 💻 Source Code page — copy-paste

Preview website par **💻 Source Code** page hai (home page ki upar wali patti, menu ☰ ya footer se — ya link ke aakhir mein `#/code`):
- Har file ke saath **Copy**, **Code dekhein** aur **Download** button — file ka naam aur folder bhi likha hai
- **📁 Folder ka naqsha** — naam par tap karein, us file par pahunch jayenge
- **Poora Project ZIP** — saari files + tasveerein + icons + APK ek saath (extract karke `run.bat` chalayein)
- **Sab code ek saath Copy** / **ALL-CODE.txt** — saari files ek hi text mein
- Page hamesha **asli, taaza code** dikhata hai (build ke waqt files khud saath aati hain)

> 🔒 Python server (`python app.py`) par yeh page code **nahi** dikhata — wahan `app.py` mein aap ka admin password ho sakta hai.
> Notepad mein file save karte waqt **"Save as type: All Files"** aur **Encoding: UTF-8** chunein.

---

## 🔐 Admin Panel — `/admin`

- **http://127.0.0.1:5000/admin** · Default password: **`hnstv123`**
- ⚠️ **Zaroor badlein:** `app.py` mein `ADMIN_PASSWORD = os.environ.get("HNSTV_ADMIN_PASSWORD", "hnstv123")`
- Sawalat ke jawab, faltu sawal delete, aur **"Abhi Poora Refresh Karein"** (YouTube ka naya data).

---

## 🔄 YouTube se naya data

- **Khud-ba-khud:** website chalti rahe to nayi videos 15 minute mein aa jati hain.
- **Haath se:** `python youtube_data.py` → `data/channel.json` update (videos, views, playlists, posts).
- **Kisi aur channel ke liye:** `youtube_data.py` mein `CHANNEL_HANDLE` aur `CHANNEL_ID` badlein.
- Android app (APK) mein data ki copy hoti hai + nayi videos internet se khud aati hain. Playlists/posts
  update karne hon to nayi APK banayein (neeche).

---

## 🤖 Nayi Android APK banana (developer ke liye)

Zaroorat: **JDK 17** aur **Android SDK** (`platforms;android-34`, `build-tools;34.0.0`), Node.js.
```bash
# project ki root (jahan package.json hai) se:
VITE_SHELL=android npx vite build --outDir hnstv-python/android-app/assets/web
# (assets/web mein sirf index.html rakhein)
export ANDROID_HOME=~/Android/Sdk
bash hnstv-python/android-app/build_apk.sh      # → static/app/HNS-TV.apk
```
- App ka naam / version: `android-app/AndroidManifest.xml` (`android:label`, `versionCode` — har update par +1).
- ⚠️ `android-app/hnstv.keystore` aur uski text copy `android-app/hnstv.keystore.b64` **sambhaal kar rakhein** — isi key se
  banai gayi nayi APK purani app ko update karti hai. Binary key gum ho jaye to `build_apk.sh` `.b64` copy se use wapas bana leta hai.
  Dono files GitHub par upload na karein (`.gitignore` mein hain).
- **Play Store** par daalna ho to website host karne ke baad <https://www.pwabuilder.com> par website ka link daal kar
  Play Store wala package banayein (wahan Google ki shartein aur developer account zaroori hai).

---

## 🎨 Design / likhai badalna

| Kya badalna hai | Kahan |
|---|---|
| Rang (colors) | `static/css/style.css` → sab se upar `:root { --red: …; --navy-900: … }` |
| Header, menu, footer | `templates/index.html` |
| Urdu taaruf, ulama, "Kyun HNS TV" points | `static/js/core.js` → `SITE = { … }` |
| App icons | `static/icons/` (same naam aur size) · Android: `android-app/res/mipmap-*/ic_launcher.png` |
| Home page ki tasveer | `static/images/hero.jpg` |
| Topics (mauzuaat) | `youtube_data.py` → `TOPICS` |

---

## 🌐 Internet par daalna (Hosting) — tab mobile "Install app" poori tarah chalta hai

**Render.com / Railway:** folder GitHub par upload → New Web Service → Build: `pip install -r requirements.txt` →
Start: `gunicorn app:app` (Procfile mein hai) → Environment: `HNSTV_ADMIN_PASSWORD` = apna password.
Inka link `https://` hota hai — wahi link logon ko dein, woh mobile par **Install** kar sakte hain.

**PythonAnywhere:** Files → upload → Web → Flask app → WSGI mein `from app import app as application`.

> Kuch free hosting par restart se `data/hnstv.db` (sawalat) mit sakta hai — backup rakhein.

---

## 🔌 API (JSON)

`/api/channel` · `/api/videos?type=video|short|live&topic=…&q=…&sort=recent|popular|oldest&page=1` ·
`/api/videos/<id>` · `/api/series` · `/api/series/<slug>` · `/api/posts` · `/api/search?q=…` · `/api/latest` ·
`/api/questions?video=<id>` (GET) · `/api/questions` (POST) · `/manifest.webmanifest` · `/download/android`

---

## 🛠 Masail aur hal

| Masla | Hal |
|---|---|
| `'python' is not recognized` | Python dobara install karein, **"Add Python to PATH"** tick karein. Ya `py app.py` |
| Port busy | Windows: `set PORT=8000` phir `python app.py` · Mac/Linux: `PORT=8000 python3 app.py` |
| APK install nahi ho rahi | Settings → Apps → (Chrome / Files) → **Install unknown apps → Allow**. Purani HNS TV app ho to pehle hata dein |
| "Install app" option nahi aa raha | Website `https://` link par kholein (Chrome / Safari). iPhone par sirf **Safari** se hota hai |
| Nayi videos nahi aa rahi | `python youtube_data.py` chalayein (internet on ho) |
| Page purana dikh raha hai | Browser mein `CTRL + F5` |

---

**Ilm Roshni Hai ✨ — HNS TV**
