# Crypto Project Filter

A small full-stack app that fetches cryptocurrency project data from the
CoinGecko API, filters it on the backend, and lets the user search / filter /
sort it on the frontend.

## How to run it

### 1. Backend (Python / FastAPI)

```bash
cd backend
python3 -m venv venv && source venv/bin/activate   # optional but recommended
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

The API will be available at `http://localhost:8000`.
Check `http://localhost:8000/api/projects` in your browser to see the raw
filtered JSON, or `http://localhost:8000/health` for a health check.

### 2. Frontend (React / Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Make sure the backend is running first — the
frontend calls `http://localhost:8000/api/projects` and does not talk to
CoinGecko directly.

## What was completed

**Backend**
- `GET /api/projects` — fetches coin data from CoinGecko and returns only
  projects that pass every required filter:
  - Market Cap > 0
  - `preview_listing == true`
  - Max Supply == Total Supply
  - Fully Diluted Valuation (FDV) < $100M
  - 24h Trading Volume > $50k
  - Total Value Locked (TVL) > $50k
- `GET /health` — basic health check.
- In-memory caching (5 min) so repeated frontend loads don't re-hit
  CoinGecko's rate limit; `?refresh=true` forces a fresh fetch.

**Frontend**
- Fetches the already-filtered list from the backend (single call, no direct
  CoinGecko access).
- Search by project name / symbol (partial match, e.g. `eth` → Ethereum).
- Additional user-defined max-FDV filter on top of the backend's $100M cap.
- Sort by Market Cap or 24h Volume, ascending/descending.
- Simple, responsive table UI.

## Assumptions & limitations

- **Two-stage filtering strategy.** `preview_listing` and TVL are only
  available from CoinGecko's per-coin detail endpoint (`/coins/{id}`), which
  is expensive (one HTTP request per coin) and rate-limited on the free tier.
  To keep the app responsive, the backend first applies the cheap filters
  (mcap, FDV, volume, supply) using the bulk `/coins/markets` endpoint, then
  only fetches details for the (much smaller) surviving candidate set — capped
  at `MAX_DETAIL_LOOKUPS = 60` coins per request. If more matches could exist
  beyond that cap, they won't be found in a single request; a production
  version would paginate through more of the market or use a paid CoinGecko
  plan with higher rate limits.
- **Scan window.** Only the top `MARKETS_PAGES * PER_PAGE` coins by market cap
  (currently 2 × 250 = 500) are scanned. Given the filters skew toward
  smaller, newer projects, a production version might scan further down the
  market-cap list or use CoinGecko's "new coins" endpoints directly.
- **TVL availability.** CoinGecko only reports `total_value_locked` for
  projects with DeFi/on-chain data. Most tokens won't have this field at all,
  which — combined with `preview_listing == true` — makes the final filtered
  list naturally small (possibly empty at times). This is expected behavior
  given the filter criteria, not a bug.
- **No API key used.** The app uses CoinGecko's free public endpoint
  (`api.coingecko.com`). If you have a Pro API key, swap the base URL /
  headers in `backend/app.py` for higher rate limits and more reliable
  results.
- **Styling kept minimal** per the task instructions — functionality was
  prioritized over visual polish.

## What I'd do next with more time

- Add pagination / infinite scroll on the frontend instead of one bulk fetch.
- Move server-side filtering (search, FDV, sort) into query params on
  `/api/projects` so large result sets don't need to ship to the client.
- Add automated tests for the filter logic (`passes_market_filters`, TVL/
  preview_listing checks) with mocked CoinGecko responses.
- Add retry/backoff around CoinGecko requests instead of just skipping failed
  detail lookups.

## AI Workflow Notes

*(Fill this in honestly based on what actually happened while building —
see the guidance below.)*

- **Which AI tools you used:**
- **How you used them:**
- **Where they helped most:**
- **What you reviewed or corrected manually:**
