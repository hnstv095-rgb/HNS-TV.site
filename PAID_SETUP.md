# HNS TV Paid Videos & Easypaisa

## Courses

- Huroof e Sawamit Advance course — `PLNVPh5w2yRf0` — **Rs. 2,250**
- Huroof-e-Sawamit (Basic Course) — `PLaxrr4sbQqxkt5MwnaXhmC3XtAxwb7KId` — **Rs. 2,250**
- Both courses total **Rs. 4,500**. The latest requested price (Rs. 2,250 each) is used.

YouTube currently reports **2 unavailable videos are hidden** in each playlist. No private video IDs or titles are invented. Private videos require an invitation to the buyer's Google/YouTube email; unlisted videos can be opened with their playlist link.

## Payment flow

1. User opens `/paid` or a course page (public catalog).
2. User logs in to submit a receipt.
3. User sends Rs. 2,250 to Easypaisa **03442572441**.
4. User enters transaction ID and sender mobile number.
5. Admin verifies the transfer in Easypaisa, then approves it at `/admin#payments`.
6. Only then does the backend grant access. A transaction ID alone never unlocks a course.

## QR code

The included QR encodes **03442572441** as plain text (number QR). It is explicitly labelled **not an official scan-to-pay QR**. A mobile number alone cannot generate Easypaisa's official account QR.

To enable scan-and-pay:
1. Open Easypaisa → Scan code → Receive Money.
2. Share/save your official account QR image.
3. Login to `/admin` → Paid Videos → upload the PNG/JPG QR (max 2 MB).
4. The checkout then shows your real QR, with the scan-and-pay instructions.

The Android **Open Easypaisa** button launches `pk.com.telenor.phoenix` through an Android intent, with Play Store fallback. On iPhone it opens the official Easypaisa website. No payment credentials are stored in the site.

## Database & security

- Receipts and entitlements are stored in `data/auth.db` (same secure SQLite database as accounts).
- `paid_orders`: user ID, course, fixed Rs. 2,250 amount, transaction ID, sender number, status, timestamps.
- `paid_entitlements`: granted only by admin approval.
- CSRF protected submission, duplicate transaction check, authenticated status endpoint, user-scoped orders.
- The static preview stores receipts locally only and clearly labels them as preview; it never claims real verification.

## APK

The About page ends with **Install App (APK)**. The signed APK is `static/app/HNS-TV.apk` and is embedded in the single-file preview for download. Android requires the user to open the downloaded file and tap Install; websites cannot silently install APKs. The current app version is 1.1 (versionCode 2), signed with the existing key.

To connect the APK to your live Flask backend, build with `HNSTV_LIVE_URL=https://your-domain.com bash android-app/build_apk.sh`. Without that variable, the APK includes the bundled website and live YouTube RSS updates.

## Tests

```bash
cd hnstv-python
python -m unittest discover -s tests -v
```
