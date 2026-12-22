# Nestmate backend

FastAPI + SQLAlchemy backend for **Nestmate**: swipe-style flatmate matching with an optional, per-person shared tiffin service.

## What it covers (from the project document)
| Layer | Features |
|---|---|
| Identity | Phone/email OTP sign-up and login, JWT access/refresh tokens, college-email and ID-document verification, verified badge, account deletion |
| Discovery | Profiles with lifestyle tags and dealbreakers, rule-based compatibility score (dealbreaker clashes excluded, +5 when both want the same tiffin plan), swipe cards, has-room / needs-room modes, filters, mutual-match unlock, free-swipe quota |
| Connection | REST + WebSocket chat after a match, icebreakers, meet-up scheduling, phone number revealed only when both consent |
| Rooms | Listings with photos, deposit, amenities, "tiffin included", radius search, map markers, shortlist |
| Tiffin | Providers (FSSAI + hygiene badges), plans, weekly menus, per-person subscriptions (diet, spice, allergies), 3-day trial, skip / swap / pause with cutoffs, guest meals, delivery tracking, "didn't arrive" refunds, per-person invoices, flat group discount (3+ subscribers), wallet credit |
| Living together | Flats, rent-split calculator, roommate agreement template + signatures, reviews from past flatmates |
| Trust | Block, report, admin moderation, FSSAI review |
| Premium | Unlimited swipes, who-liked-me, profile boost, high-protein plans, festival/fasting menus |
| Platform | Notifications (in-app + FCM push), Razorpay or manual (cash/UPI) payments, background scheduler |

## Run it (Windows PowerShell)
```bash
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
* API docs: http://localhost:8000/docs  •  health: http://localhost:8000/health
* Tables are created automatically on startup (SQLite by default: `nestmate.db`).
* For local development set `EXPOSE_OTP_IN_RESPONSE=true` so `/auth/request-otp` returns `debug_otp` (OTPs are also logged with `OTP_DELIVERY=console`). Never enable this in production.
* To make yourself admin, put your email in `ADMIN_EMAILS` and log in with that email.

## Hackathon demo seed

From the `backend` directory, run `.\.venv\Scripts\python.exe seed_demo.py` to add or refresh the stable demo fixtures in the configured database. The script reuses deterministic demo email addresses and listing names, leaves unrelated records alone, and reports the resulting counts. It seeds 25 student profiles, 15 message-filled conversations, 20 rooms, 15 tiffin providers with plans/weekly menus/ratings, and 20 flats with memberships and agreements.

To try the seeded account locally, start the API with OTP exposure enabled in the current PowerShell session:

```powershell
$env:EXPOSE_OTP_IN_RESPONSE = "true"
$env:OTP_DELIVERY = "console"
$env:SCHEDULER_ENABLED = "false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Sign in from the frontend with the demo phone `+919900000001` and use the `debug_otp` returned by `/api/v1/auth/request-otp`. Keep OTP exposure disabled and use a real OTP delivery provider only when appropriate for production.

### PostgreSQL / Docker
```bash
cp .env.example .env && docker compose up --build      # API on :8000 with PostgreSQL 16
```
Or set `DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/nestmate`.

### Tests
```bash
python -m pytest tests -q        # 14 end-to-end tests (own temp database, nothing to configure)
```

## Frontend integration
* Base URL `http://localhost:8000/api/v1`; add your frontend origin to `CORS_ORIGINS`.
* Sign-up: `POST /auth/request-otp` → `POST /auth/verify-otp` (`full_name`, `role: user|provider` for new accounts) → send `Authorization: Bearer <access_token>`; renew with `POST /auth/refresh`.
* Uploads are `multipart/form-data`; returned photo URLs are relative (`/media/...`) — prefix with the API host.
* Chat: `ws://localhost:8000/api/v1/ws/chat?token=<access_token>`; send `{"match_id":1,"body":"hi"}`; receive `{"event":"message","data":{...}}`.
* Errors: `{"error":{"code","message","details"}}`. Handy codes: `swipe_limit_reached` and `premium_required` (402), `cutoff_passed` (409).
* Full endpoint list: see `API.md`.

## Structure
```
app/
  main.py            app factory, CORS, middleware, routers, scheduler lifespan
  core/              config, database, security (JWT/HMAC), deps (auth guards), exceptions, logging, time/money helpers
  models/            SQLAlchemy models (33 tables) + enums
  schemas/           Pydantic request/response models
  services/          all business logic (one module per domain)
  routers/           thin HTTP layer
tests/               pytest end-to-end suite
```

## Operational notes
* **Scheduler** (`SCHEDULER_ENABLED`): every `SCHEDULER_INTERVAL_MINUTES` it extends meal orders `ORDER_HORIZON_DAYS` ahead, expires unconverted trials, fills menus onto orders, and creates last month's invoices. Run it manually with `POST /admin/jobs/run-maintenance`. With several API workers, enable it on one instance only.
* **Chat WebSockets** keep connections in process memory, so run one worker per instance or add a pub/sub layer before scaling horizontally.
* **Payments**: `PAYMENT_PROVIDER=manual` lets the provider (or an admin for Premium) confirm cash/UPI; `razorpay` creates Razorpay orders, verifies signatures at `POST /payments/razorpay/verify` and accepts the webhook at `POST /payments/razorpay/webhook`.
* **Push**: set `FCM_PROJECT_ID` and `FCM_SERVICE_ACCOUNT_FILE`; devices register via `POST /users/me/devices`.
* **Media** is stored on local disk (`STORAGE_DIR`). ID documents live in a private folder and are only readable by admins.
* **Schema changes**: the app uses `create_all`; add Alembic before running migrations on production data.
* Sensitive data (ID documents, phone numbers, allergies) is collected only where needed; phone numbers are shared only on mutual consent, ID files can be deleted by the user, and `DELETE /users/me` erases personal data.
