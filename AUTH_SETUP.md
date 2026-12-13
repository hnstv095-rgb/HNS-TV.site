# HNS TV — Accounts & Password Reset

## What is included

- Public homepage; `Live TV`, `Shorts`, `Videos`, `Series/Playlists`, `Watch` and `Search` require login.
- Full Name, Email Address, Password and Confirm Password registration.
- Email/password login, Remember me, Logout, Forgot Password and one-time reset links.
- SQLite database: `data/auth.db` (created automatically; never placed in `static/`).
- Salted `scrypt` password hashes (Werkzeug), opaque HTTP-only sessions, CSRF protection, rate limits and safe redirects.
- Reset tokens expire after 20 minutes and are single-use. Password reset revokes all sessions for that account.
- Existing YouTube videos, playlists, thumbnails, player, shorts, search and Q&A are unchanged.

## Run the real backend

```bash
cd hnstv-python
pip install -r requirements.txt
python app.py
```

The account API is `/api/auth/signup`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/forgot-password`, `/api/auth/reset-password` and `/api/auth/session`.

## Production environment variables

Set these in your hosting dashboard (do not commit real secrets):

| Variable | Purpose |
|---|---|
| `HNSTV_PUBLIC_URL` | Your HTTPS site URL, e.g. `https://your-domain.com`; used for reset links and secure cookies |
| `HNSTV_SECRET_KEY` | Random secret (32+ bytes); otherwise generated privately in `data/.secret_key` |
| `HNSTV_COOKIE_SECURE` | `1` for HTTPS (automatically `1` when `HNSTV_PUBLIC_URL` starts with `https://`) |
| `HNSTV_SMTP_HOST` | SMTP server hostname |
| `HNSTV_SMTP_PORT` | Usually `587` (or `465` for SSL) |
| `HNSTV_SMTP_USER` | SMTP username |
| `HNSTV_SMTP_PASSWORD` | SMTP password / app password |
| `HNSTV_MAIL_FROM` | Sender, e.g. `HNS TV <accounts@your-domain.com>` |
| `HNSTV_SMTP_TLS` | `1` for STARTTLS (default), `0` to disable |
| `HNSTV_SMTP_SSL` | `1` for implicit SSL on port 465 |
| `HNSTV_DEV_MAIL` | `1` only for local testing: prints reset links to terminal; never enabled in production |

**Forgot Password needs SMTP configured to send real emails.** Without SMTP, the API still returns a generic non-enumerating response; reset links are not exposed publicly. For local testing set `HNSTV_DEV_MAIL=1` and copy the link printed in the terminal.

## Static preview vs backend

This platform serves a static preview (`dist/index.html`). It cannot run Flask or send email. In that preview, accounts are stored in the browser's IndexedDB with salted PBKDF2 hashes, and a clearly labelled **Preview inbox** provides a reset link for testing. This is not represented as server-side security. The included Flask project is the real, database-backed implementation and should be used for public deployment.

## Tests

```bash
cd hnstv-python
python -m unittest discover -s tests -v
```

Tests cover public homepage, protected routes and APIs, signup validation, duplicate email, password hashing, login/logout, CSRF/origin checks, reset token expiry/single-use, revocation of sessions, and rate limits.

## Privacy

- `data/auth.db` and the secret key are excluded from Git and from the Source Code page.
- Password hashes, reset tokens and session tokens are never returned by APIs.
- Only the current user's id/name/email are sent to their own browser.
- Auth pages and personalised HTML use `Cache-Control: private, no-store`; the service worker does not cache them.
