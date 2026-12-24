# NaliWatch

**Track every load of septic waste from the household to an authorized treatment plant.**

[Live demo](https://naliwatch-frontend.vercel.app/)

## The problem

Septic tanks are emptied late or never, workers still enter tanks by hand, and some tankers dump sewage into drains, fields or water bodies. Nobody can prove where a load went.

## The solution

Households register their tanks and anyone can report a problem on WhatsApp or Telegram. NaliWatch ranks tanks by urgency, books certified operators, batches nearby tanks into one trip and verifies each load at a treatment plant.

> This README describes the product design. The MVP scope below is the target for the pilot, and not all of it may be built yet.

## How it works

```mermaid
flowchart LR
    A[Report or tank registration] --> B[Prioritise]
    B --> C[Schedule operator]
    C --> D[Batch route]
    D --> E[Pump-out with OTP]
    E --> F[Drive to plant with GPS trail]
    F --> G{Plant reached and volume matches?}
    G -- Yes --> H[Verified]
    G -- No --> I[Flag for ward officer]
```

## MVP features

- **Tank registry:** address, map pin, capacity, type and last emptied date
- **Citizen reporting:** photo, voice and location reports in Hindi and English
- **Health signals:** ASHA workers log sickness counts for an area
- **Prioritisation:** rule-based due dates, urgency ranking and cluster detection
- **Scheduling and routing:** certified operator matching and batched tanker trips
- **Disposal verification:** geofenced plant check with mismatch flags
- **Dashboard:** live map of tanks, reports, trips, plants, clusters and flags

## Users

Households, reporters, ASHA workers, operators, drivers, plant staff, and ward officers or admins. Each role sees only what it needs.

## Architecture

```mermaid
flowchart TD
    subgraph Channels
        A[WhatsApp / Telegram bot]
        B[Web dashboards]
        C[Driver web app]
    end
    A --> API[API and access control]
    B --> API
    C --> API
    API --> S1[Report intake]
    API --> S2[Prediction]
    API --> S3[Scheduling]
    API --> S4[Verification]
    S1 & S2 & S3 & S4 <--> DB[(PostgreSQL + PostGIS)]
    S1 & S2 & S3 & S4 <--> FS[(Object storage)]
    S1 & S2 & S3 & S4 <--> Q[(Redis job workers)]
```

## Tech stack

| Layer | Choice |
|---|---|
| Web app | Next.js, TypeScript, Tailwind CSS |
| Maps | MapLibre GL JS, OpenStreetMap |
| Backend | Python, FastAPI |
| Database | PostgreSQL with PostGIS |
| Background jobs | Redis, Celery |
| Vision and text AI | Claude API |
| Speech to text | Bhashini or Whisper |
| Routing | Google OR-Tools, OSRM or OpenRouteService |
| Clustering | DBSCAN |

For the hackathon demo, the plan uses a shortcut: Next.js, Supabase, a Telegram bot, the Claude API, seeded data and a trip simulator in place of real GPS and plant integration.

## Privacy and safety

- A person reviews every dumping flag. No operator is penalised automatically.
- Public views show only ward-level counts and hotspots.
- The design blurs faces in report photos and deletes raw voice files after transcription.
- Reporter identity is hidden from operators.
- Manual cleaning reports go to a named human responder.

## Roadmap

1. **Hackathon demo:** bot, cluster map, simulated trip, plant check and dumping flag
2. **Pilot build (about 8 weeks):** real login, scheduling, routing, driver app and dashboard
3. **Ward pilot (about 3 months):** one live ward with 2 to 3 operators and one plant
4. **City rollout:** more wards, payments, tanker GPS devices and a public transparency page
