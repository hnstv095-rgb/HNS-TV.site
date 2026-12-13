"""Paid courses, receipt verification and entitlement tests."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as site
import auth
import paid


class PaidTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "auth.db"
        site.app.config.update(TESTING=True, AUTH_DB=str(self.db), SMTP_HOST="")
        auth.init_db(self.db)
        paid.init_paid(site.app)
        self.client = site.app.test_client()
        self.csrf = self.client.get("/api/auth/session").get_json()["csrf"]

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, path, data):
        r = self.client.post(path, json=data, headers={"X-CSRF-Token": self.csrf})
        j = r.get_json() or {}
        if j.get("csrf"):
            self.csrf = j["csrf"]
        return r

    def signup(self):
        r = self.post("/api/auth/signup", {"name": "Aisha Khan", "email": "aisha@example.com", "password": "Knowledge2026!", "confirm_password": "Knowledge2026!"})
        self.assertEqual(r.status_code, 201)

    def receipt(self, tx="EP12345678"):
        return self.post("/api/paid/submit", {"course": "huroof-e-sawamit-basic", "transaction_id": tx, "sender_number": "03001234567"})

    def test_catalog_public_and_prices(self):
        self.assertEqual(self.client.get("/paid").status_code, 200)
        r = self.client.get("/api/paid/courses")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["number"], "03442572441")
        self.assertEqual(len(r.get_json()["courses"]), 2)
        self.assertTrue(all(c["price"] == 2250 for c in r.get_json()["courses"]))
        self.assertTrue(all(c["video_ids"] == [] for c in r.get_json()["courses"]))

    def test_receipt_requires_login_and_csrf(self):
        self.assertEqual(self.receipt().status_code, 401)
        self.signup()
        r = self.client.post("/api/paid/submit", json={"course": "huroof-e-sawamit-basic", "transaction_id": "EP12345678", "sender_number": "03001234567"})
        self.assertEqual(r.status_code, 403)

    def test_pending_does_not_grant_access(self):
        self.signup()
        r = self.receipt()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["order"]["status"], "pending")
        self.assertEqual(self.client.get("/api/paid/access/huroof-e-sawamit-basic").status_code, 403)
        self.assertEqual(self.receipt().status_code, 409)

    def test_admin_approval_grants_access(self):
        self.signup()
        r = self.receipt()
        oid = r.get_json()["order"]["id"]
        with site.app.test_request_context():
            self.assertTrue(paid.review(oid, "approve"))
        access = self.client.get("/api/paid/access/huroof-e-sawamit-basic")
        self.assertEqual(access.status_code, 200)
        self.assertIn("PLaxrr4sbQqxkt5MwnaXhmC3XtAxwb7KId", access.get_json()["url"])
        self.assertEqual(self.client.get("/api/paid/access/huroof-e-sawamit-advance").status_code, 403)

    def test_admin_review_and_qr_upload(self):
        self.signup()
        oid = self.receipt().get_json()["order"]["id"]
        self.client.post("/admin", data={"password": "hnstv123"})
        with self.client.session_transaction() as s:
            csrf = s["csrf"]
        r = self.client.post(f"/admin/paid/review/{oid}", data={"csrf": csrf, "action": "approve"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get("/api/paid/access/huroof-e-sawamit-basic").status_code, 200)
        import io
        png = Path(__file__).resolve().parents[1].joinpath("static/icons/icon-192.png").read_bytes()
        r = self.client.post("/admin/paid/qr", data={"csrf": csrf, "qr": (io.BytesIO(png), "qr.png")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(self.client.get("/api/paid/courses").get_json()["qr"].startswith("data:image/png;base64,"))

    def test_reject_and_invalid_inputs(self):
        self.signup()
        r = self.post("/api/paid/submit", {"course": "huroof-e-sawamit-basic", "transaction_id": "abc", "sender_number": "bad"})
        self.assertEqual(r.status_code, 400)
        oid = self.receipt().get_json()["order"]["id"]
        with site.app.test_request_context():
            self.assertTrue(paid.review(oid, "reject"))
        self.assertEqual(self.client.get("/api/paid/access/huroof-e-sawamit-basic").status_code, 403)


if __name__ == "__main__":
    unittest.main()
