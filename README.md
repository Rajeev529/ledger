# Universal Ledger Platform — Django Skeleton

A working Django project scaffolded exactly per your notes:
- `project/` = Django project (settings, root urls)
- `app/` = single app containing **one** `views.py`, **one** `urls.py`, `templates/`, `static/`
- Session-based login, 30-minute idle auto-logout (`SESSION_COOKIE_AGE=1800`, `SESSION_SAVE_EVERY_REQUEST=True`)
- Fully responsive CSS (`app/static/app/css/style.css`) — mobile breakpoints included
- Email OTP signup verification + Gmail SMTP wired in (fill in your Gmail app password)

**Deploying to production?** See [`DEPLOYMENT.md`](./DEPLOYMENT.md) for the full Vercel + Aiven Postgres + Cloudinary setup.

## Setup

```bash
python -m venv venv
source venv/bin/activate        # venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env            # then fill in real values, see below
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`.

### `.env` setup (required for OTP emails to work)

All secrets (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, platform email credentials) are read from a
local `.env` file — never hardcoded in `settings.py`, and `.env` is gitignored so it's never committed.

**Signup/forgot-password OTP emails will NOT send until you fill in `EMAIL_HOST_USER` and
`EMAIL_HOST_PASSWORD` in `.env`.** This is the platform's own Gmail (separate from any owner's Gmail,
which owners connect themselves from inside the app under Settings → Email Sending).

```bash
cp .env.example .env
```
Then edit `.env`:
```
EMAIL_HOST_USER=your_platform_gmail@gmail.com
EMAIL_HOST_PASSWORD=your 16 char app password
```
Requires 2-Step Verification ON for that Gmail account, and an
[App Password](https://myaccount.google.com/apppasswords) — a regular Gmail password will NOT work
(Gmail blocks it for SMTP). If OTP still doesn't send, check your console/server logs — missing or
failed SMTP now logs a clear error there instead of failing silently.

## Before going live

1. **Email**: fill in real `EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD` in `.env` as above (platform OTP emails). Owner-to-customer emails are configured separately per-owner from inside the app.
2. **UPI/QR**: QR codes are now generated for real server-side (`/bill/<id>/qr/`, using the `qrcode` package) from `upi://pay?pa=<owner_upi>&pn=<business_name>&am=<due>&cu=INR`. For production, swap this for a real payment gateway (Razorpay/Cashfree/Paytm) so payments confirm automatically instead of via screenshot review.
3. **Recurring bill generation**: real months don't auto-advance yet — use the **Test Control Panel** (`/test/control-panel/`) during development, then replace it with a scheduled job (cron / Celery beat) that calls `generate_bill_for_membership()` for every active membership on the 1st of each real month. Remove the test panel URLs before going live.

## What's implemented

| Page (from your notes) | Status |
|---|---|
| Homepage | ✅ |
| Sign up (with user type, OTP email verify) | ✅ |
| Sign in (auto-detects owner/customer) | ✅ |
| Owner dashboard (revenue/expected/due stats + folder list) | ✅ |
| Create folder (fixed / fixed+variable / variable) | ✅ |
| Folder detail (invite, dues table, mark paid, remind unpaid, revenue stats, delete folder, remove user) | ✅ |
| Monthly variable-charge fill form (fixed pay locked, mess/bottle/etc editable per customer) | ✅ |
| Real UPI QR codes (server-generated PNG, not a placeholder) | ✅ |
| Payment queue (accept/reject screenshot-verified payments) | ✅ |
| All users search + cust_details report | ✅ |
| Collaborators (add/remove per folder) + in-app Notifications when added | ✅ |
| Archive (deleted folders + individually removed users, read-only, no payment actions) | ✅ |
| Theme picker — actually persists and re-skins the whole app (Default/Classic Light/Midnight Dark/Ocean Blue/Forest Green/Sunset Orange/Slate Gray) | ✅ |
| Settings (name, phone, profile pic, password reset stub) | ⚠️ (OTP reset flow stubbed) |
| Customer dashboard | ✅ |
| All invitations (accept/reject, shows "fixed pay compulsory + usage-based extra" for fixed+variable folders) | ✅ |
| Folder bills (real QR pay + screenshot upload, fixed/variable breakdown shown per month) | ✅ |
| Payment requests (pending verification list) | ✅ |
| **Test Control Panel** — `/test/control-panel/` lists all owners; "Advance Month" button fast-forwards the simulated billing month and auto-generates bills for every active customer, across every owner, in one click | ✅ |

### How the Fixed+Variable monthly flow works now
1. Owner invites a customer into a Fixed+Variable folder with just a base fixed fee (e.g. rent ₹6000). The variable field names (Electricity Bill, Mess Charges, etc.) are shown as informational ₹0 placeholders — not filled at invite time.
2. When a new billing month starts (or you click "Advance Month" in the Test Control Panel), a bill is auto-created per customer with fixed_amount = their agreed fee and all variable fields defaulted to ₹0.
3. Owner opens the folder, clicks **"Fill This Month's Bill"** next to a customer, and enters that customer's actual mess/electricity/etc. charges for the month. Fixed pay is locked/non-editable in this form.
4. Customer immediately sees the exact breakdown (Fixed: ₹X, Electricity: ₹Y, Mess: ₹Z = Total: ₹total) on their Folder Bills page, along with the real UPI QR code to pay it.

### Archive behavior
- **Delete Folder**: soft-deletes the folder and freezes ALL its members into Archive at once (static snapshot, no more payment actions).
- **Remove User**: soft-removes just that one customer from an otherwise-active folder; they show up under "Individually Removed Users" in Archive.
- Nothing in Archive can be edited, paid, or reactivated from the UI — it's a historical record only.

