"""Run: cd hnstv-python && python -m unittest discover -s tests -v"""
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as site
import auth


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "auth.db"
        site.app.config.update(TESTING=True, AUTH_DB=str(self.db), SMTP_HOST="", AUTH_COOKIE_SECURE=False)
        auth.init_db(self.db)
        self.client = site.app.test_client()
        self.csrf = self.client.get("/api/auth/session").get_json()["csrf"]

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, path, data=None, csrf=None, headers=None):
        h = {"X-CSRF-Token": csrf or self.csrf}
        if headers:
            h.update(headers)
        res = self.client.post("/api/auth/" + path, json=data or {}, headers=h)
        j = res.get_json() or {}
        if j.get("csrf"):
            self.csrf = j["csrf"]
        return res

    def register(self, email="aisha@example.com", password="Knowledge2026!"):
        return self.post("signup", {"name": "Aisha Khan", "email": email, "password": password, "confirm_password": password})

    def test_home_public_protected_pages_and_api(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        for path in ("/live", "/shorts", "/videos", "/series", "/playlists", "/series/hizbul-bahr", "/watch/codkJuO1ue8", "/search?q=kashf"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/login?next=", r.location)
        for path in ("/api/channel", "/api/videos", "/api/videos/codkJuO1ue8", "/api/series", "/api/search?q=kashf"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])

    def test_signup_validation_hash_and_duplicate(self):
        invalid = self.post("signup", {"name": "A", "email": "bad", "password": "short", "confirm_password": "x"})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("name", invalid.get_json()["fields"])
        r = self.register()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["user"]["name"], "Aisha Khan")
        self.assertNotIn("password_hash", r.get_json()["user"])
        self.assertIn("HttpOnly", r.headers["Set-Cookie"])
        self.assertIn("SameSite=Lax", r.headers["Set-Cookie"])
        with sqlite3.connect(self.db) as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE email=?", ("aisha@example.com",)).fetchone()
        self.assertTrue(row[0].startswith("scrypt:"))
        self.assertNotIn("Knowledge2026!", row[0])
        self.assertEqual(self.register().status_code, 409)

    def test_login_logout_and_protected_access(self):
        self.register()
        self.post("logout")
        self.assertEqual(self.post("login", {"email": "aisha@example.com", "password": "wrong"}).status_code, 401)
        r = self.post("login", {"email": "AISHA@EXAMPLE.COM", "password": "Knowledge2026!"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/videos").status_code, 200)
        self.assertEqual(self.client.get("/live").status_code, 200)
        self.assertEqual(self.client.get("/api/videos").status_code, 200)
        self.assertEqual(self.post("logout").status_code, 200)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])
        self.assertEqual(self.client.get("/videos").status_code, 302)

    def test_csrf_and_origin(self):
        self.assertEqual(self.post("signup", {"name": "Aisha", "email": "aisha@example.com", "password": "Knowledge2026!", "confirm_password": "Knowledge2026!"}, csrf="wrong").status_code, 403)
        self.assertEqual(self.post("signup", {}, headers={"Origin": "https://evil.example"}).status_code, 403)

    def test_reset_single_use_and_revoke_sessions(self):
        self.register()
        with patch("auth._send_reset") as send:
            known = self.post("forgot-password", {"email": "aisha@example.com"})
            unknown = self.post("forgot-password", {"email": "unknown@example.com"})
        self.assertEqual(known.status_code, 200)
        self.assertEqual(known.get_json(), unknown.get_json())
        send.assert_called_once()
        email, token = send.call_args.args
        self.assertEqual(email, "aisha@example.com")
        self.assertNotIn(token, known.get_data(as_text=True))
        with sqlite3.connect(self.db) as conn:
            self.assertNotEqual(conn.execute("SELECT token_hash FROM password_resets").fetchone()[0], token)
        bad = self.post("reset-password", {"token": "invalid", "password": "NewPass2026!", "confirm_password": "NewPass2026!"})
        self.assertEqual(bad.status_code, 400)
        r = self.post("reset-password", {"token": token, "password": "NewPass2026!", "confirm_password": "NewPass2026!"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])
        self.assertEqual(self.post("reset-password", {"token": token, "password": "Again2026!", "confirm_password": "Again2026!"}).status_code, 400)
        self.assertEqual(self.post("login", {"email": email, "password": "Knowledge2026!"}).status_code, 401)
        self.assertEqual(self.post("login", {"email": email, "password": "NewPass2026!"}).status_code, 200)

    def test_expired_reset(self):
        self.register()
        with patch("auth._send_reset") as send:
            self.post("forgot-password", {"email": "aisha@example.com"})
        token = send.call_args.args[1]
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE password_resets SET expires_at=?", (int(time.time()) - 1,))
        self.assertEqual(self.post("reset-password", {"token": token, "password": "NewPass2026!", "confirm_password": "NewPass2026!"}).status_code, 400)

    def test_rate_limit(self):
        for _ in range(8):
            self.post("login", {"email": "aisha@example.com", "password": "wrong"})
        r = self.post("login", {"email": "aisha@example.com", "password": "wrong"})
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r.headers)

    def test_safe_next(self):
        for bad in ("https://evil.example", "//evil.example", "/\\evil.example", "/admin", "/login", "/api/auth/session"):
            self.assertEqual(auth.safe_next(bad), "/")
        self.assertEqual(auth.safe_next("/series/hizbul-bahr?v=abc"), "/series/hizbul-bahr?v=abc")

    def test_preserved_catalog(self):
        self.assertGreater(len(site.store.videos), 100)
        self.assertGreater(len(site.store.data.get("series", [])), 0)
        self.assertEqual(site.store.data["channel"]["id"], "UCzaQc45tPhPzy0Wp61-r5WQ")


if __name__ == "__main__":
    unittest.main()
