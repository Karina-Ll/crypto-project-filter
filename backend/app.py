"""
Crypto Project Filter - Backend

Fetches cryptocurrency data from the CoinGecko API and returns only the
projects that pass all of the required filters:

    - Market Capitalization (mcap) > 0
    - preview_listing == True
    - Max Supply == Total Supply
    - Fully Diluted Valuation (FDV) < $100,000,000
    - 24h Trading Volume > $50,000
    - Total Value Locked (TVL) > $50,000

Design notes (see README for the full explanation):

    CoinGecko exposes two relevant endpoints:
      * /coins/markets   -> cheap, paginated, gives mcap / fdv / volume /
                             max_supply / total_supply for many coins at once.
      * /coins/{id}       -> expensive (one request per coin), needed to get
                             `preview_listing` and `total_value_locked` (TVL).

    To stay within the free-tier rate limit and keep response times
    reasonable, we apply the "cheap" filters first using /coins/markets,
    and only call /coins/{id} for the (much smaller) set of candidates that
    already survived those filters.
"""

import asyncio
import time
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Crypto Project Filter API")

# Allow the frontend dev server to call this API directly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

COINGECKO_BASE = "https://api.coingecko.com/api/v3"

# ---- Filter thresholds (from the task spec) --------------------------------
FDV_LIMIT_USD = 100_000_000
VOLUME_LIMIT_USD = 50_000
TVL_LIMIT_USD = 50_000

# ---- Tunables to respect CoinGecko's free-tier rate limits -----------------
MARKETS_PAGES = 2            # pages of /coins/markets to scan (250 coins/page)
PER_PAGE = 250                # CoinGecko's max per_page value
MAX_DETAIL_LOOKUPS = 60       # cap on expensive /coins/{id} calls per request
DETAIL_CONCURRENCY = 5        # parallel /coins/{id} requests at a time
DETAIL_REQUEST_DELAY = 0.25   # seconds, gentle pacing between detail calls

# ---- Tiny in-memory cache so repeated frontend requests don't re-hit
#      CoinGecko (and its rate limit) on every page load / filter change.
_cache: dict[str, Any] = {"data": None, "timestamp": 0.0}
CACHE_TTL_SECONDS = 300  # 5 minutes


async def fetch_markets(client: httpx.AsyncClient) -> list[dict]:
    """Pull coin market data (cheap fields) from /coins/markets."""
    coins: list[dict] = []
    for page in range(1, MARKETS_PAGES + 1):
        resp = await client.get(
            f"{COINGECKO_BASE}/coins/markets",
            params={
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": PER_PAGE,
                "page": page,
                "sparkline": "false",
            },
        )
        resp.raise_for_status()
        page_data = resp.json()
        if not page_data:
            break
        coins.extend(page_data)
    return coins


def passes_market_filters(coin: dict) -> bool:
    """Cheap filters that only need data already present in /coins/markets."""
    market_cap = coin.get("market_cap") or 0
    fdv = coin.get("fully_diluted_valuation")
    volume = coin.get("total_volume") or 0
    max_supply = coin.get("max_supply")
    total_supply = coin.get("total_supply")

    if market_cap <= 0:
        return False
    if fdv is None or fdv >= FDV_LIMIT_USD:
        return False
    if volume <= VOLUME_LIMIT_USD:
        return False
    # Both must be known and equal to satisfy "Max Supply equals Total Supply"
    if max_supply is None or total_supply is None:
        return False
    if max_supply != total_supply:
        return False
    return True


async def fetch_detail(client: httpx.AsyncClient, coin_id: str) -> Optional[dict]:
    """Fetch the expensive per-coin detail needed for preview_listing/TVL."""
    try:
        resp = await client.get(
            f"{COINGECKO_BASE}/coins/{coin_id}",
            params={
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
        )
        if resp.status_code != 200:
            return None
        return resp.json()
    except httpx.HTTPError:
        return None


async def build_filtered_list() -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        markets = await fetch_markets(client)
        candidates = [c for c in markets if passes_market_filters(c)]

        # Only look up details for the top N candidates to respect rate limits.
        candidates = candidates[:MAX_DETAIL_LOOKUPS]

        results: list[dict] = []
        semaphore = asyncio.Semaphore(DETAIL_CONCURRENCY)

        async def process(coin: dict) -> None:
            async with semaphore:
                detail = await fetch_detail(client, coin["id"])
                await asyncio.sleep(DETAIL_REQUEST_DELAY)

            if not detail:
                return
            if not detail.get("preview_listing"):
                return

            market_data = detail.get("market_data") or {}
            tvl_data = market_data.get("total_value_locked") or {}
            tvl_usd = tvl_data.get("usd")

            if not tvl_usd or tvl_usd <= TVL_LIMIT_USD:
                return

            results.append(
                {
                    "id": coin["id"],
                    "symbol": coin.get("symbol"),
                    "name": coin.get("name"),
                    "image": coin.get("image"),
                    "current_price": coin.get("current_price"),
                    "market_cap": coin.get("market_cap"),
                    "fully_diluted_valuation": coin.get("fully_diluted_valuation"),
                    "total_volume": coin.get("total_volume"),
                    "max_supply": coin.get("max_supply"),
                    "total_supply": coin.get("total_supply"),
                    "tvl_usd": tvl_usd,
                    "preview_listing": True,
                }
            )

        await asyncio.gather(*(process(c) for c in candidates))

        # Highest market cap first by default.
        results.sort(key=lambda r: r["market_cap"] or 0, reverse=True)
        return results


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/api/projects")
async def get_projects(refresh: bool = False) -> dict:
    """
    Returns the list of cryptocurrency projects that pass every filter
    described in the task spec. Results are cached for CACHE_TTL_SECONDS to
    avoid hammering CoinGecko's free-tier rate limit; pass ?refresh=true to
    force a fresh fetch.
    """
    now = time.time()
    if not refresh and _cache["data"] is not None and (now - _cache["timestamp"]) < CACHE_TTL_SECONDS:
        return {"count": len(_cache["data"]), "results": _cache["data"], "cached": True}

    try:
        results = await build_filtered_list()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"CoinGecko API error: {exc}") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach CoinGecko: {exc}") from exc

    _cache["data"] = results
    _cache["timestamp"] = now
    return {"count": len(results), "results": results, "cached": False}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
