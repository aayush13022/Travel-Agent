# TravelAgent Web UI (Phase 12)

React + Vite + TypeScript + Tailwind, styled after the Stitch **Twilight Ink & Paper** designs in `../stitch_travelagent_ai_planner/`.

## Setup

```bash
cd web
npm install
cp .env.example .env   # optional; leave VITE_API_BASE_URL empty to use Vite proxy
```

## Dev

Start the API (repo root):

```bash
uvicorn src.api.routes:app --reload --port 8000
```

Start the UI:

```bash
npm run dev
```

Open http://localhost:5173 — Vite proxies `/plan` and `/runs` to the API.

## Flow

1. Submit NL request → `POST /plan/async` (returns `run_id`)
2. Poll `GET /runs/{id}/status` through parsing → … → approved
3. Load `GET /runs/{id}` for itinerary, budget, logistics, RAG sources

Set `VITE_API_BASE_URL` to an absolute origin when pointing at a deployed API (Phase 13).
