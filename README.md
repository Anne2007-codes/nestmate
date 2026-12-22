# Nestmate

Nestmate is a student flatmate-matching demo with swipe profiles, chats, rooms, tiffin providers and flat/rent tools. The frontend is a static HTML/CSS/JavaScript app; the FastAPI backend persists accounts and demo content in the configured database.

## Run the hackathon demo (Windows PowerShell)

Open one terminal in `backend` and seed the configured database. The seed can be run repeatedly; it updates the same demo accounts and listings rather than duplicating them.

```powershell
cd backend
.\.venv\Scripts\python.exe seed_demo.py
```

Start the API in that terminal:

```powershell
$env:EXPOSE_OTP_IN_RESPONSE = "true"
$env:OTP_DELIVERY = "console"
$env:SCHEDULER_ENABLED = "false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In a second terminal, serve the frontend from the project root:

```powershell
python -m http.server 5173
```

Open <http://localhost:5173>. Choose **Get started**, sign in with the demo phone `+919900000001`, request an OTP and enter the `debug_otp` returned by the local API. The OTP exposure and console-delivery settings are for local demo use only; do not enable them in production. The API client defaults to `http://127.0.0.1:8000`; a different API can be selected with a URL query parameter, for example `http://localhost:5173/?api=https://your-api.example`.

The seed creates 25 student profiles, 15 conversations with sample messages, 20 room listings, 15 rated tiffin providers with plans and weekly menus, and 20 flats with rent details and roommate agreements. Demo portraits and room illustrations are served locally from the backend media directory.

## Verify

- Check `http://127.0.0.1:8000/health` for `"status":"ok"`.
- Check `http://127.0.0.1:8000/docs` for the API.
- Sign in with the demo account and visit Home, Swipe, Chats, Rooms, Tiffin and Flat. Home includes recommendations across these features; Rooms and Swipe have API-backed filters.
- Run `.\.venv\Scripts\python.exe seed_demo.py` again from `backend`; the reported entity counts should remain unchanged.

See [backend/README.md](backend/README.md) for backend configuration and [backend/API.md](backend/API.md) for endpoint details.
