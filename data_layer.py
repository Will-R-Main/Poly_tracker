"""
Data Layer: Fetches market data from Kalshi and Polymarket public APIs.
Returns normalized market objects.
"""

import time
import requests
from typing import Optional
import config


def _get_with_retry(url: str, params: dict = None, max_retries: int = 3, timeout: int = 15) -> Optional[dict]:
    """GET request with exponential backoff."""
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code == 429:
                wait = 2 ** (attempt + 1)
                print(f"  ⏳ Rate limited on {url}, waiting {wait}s...")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            if attempt == max_retries - 1:
                print(f"  ❌ Failed to fetch {url}: {e}")
                return None
            time.sleep(1)
    return None


# ─────────────────────────────────────────────────────────
# KALSHI
# ─────────────────────────────────────────────────────────

def fetch_kalshi_markets() -> list[dict]:
    """
    Fetch all active Kalshi markets (paginated).
    Returns list of raw Kalshi market dicts.
    """
    all_markets = []
    cursor = None

    for page in range(config.MAX_PAGES_PER_PLATFORM):
        params = {
            "status": "open",
            "limit": config.KALSHI_PAGE_LIMIT,
        }
        if cursor:
            params["cursor"] = cursor

        data = _get_with_retry(f"{config.KALSHI_BASE_URL}/markets", params=params)
        if not data or "markets" not in data:
            break

        markets = data["markets"]
        if not markets:
            break

        all_markets.extend(markets)
        cursor = data.get("cursor")
        if not cursor:
            break

    return all_markets


def fetch_kalshi_orderbook(ticker: str) -> Optional[dict]:
    """Fetch order book for a single Kalshi market ticker."""
    data = _get_with_retry(f"{config.KALSHI_BASE_URL}/markets/{ticker}/orderbook")
    if data and "orderbook_fp" in data:
        return data["orderbook_fp"]
    return None


# ─────────────────────────────────────────────────────────
# POLYMARKET
# ─────────────────────────────────────────────────────────

def fetch_polymarket_markets() -> list[dict]:
    """
    Fetch active Polymarket markets via the Gamma API (public, no auth).
    Returns list of raw Polymarket market dicts.
    """
    all_markets = []

    for page in range(config.MAX_PAGES_PER_PLATFORM):
        offset = page * config.POLYMARKET_PAGE_LIMIT
        params = {
            "active": "true",
            "closed": "false",
            "limit": config.POLYMARKET_PAGE_LIMIT,
            "offset": offset,
            "order": "volume24hr",
            "ascending": "false",
        }

        data = _get_with_retry(f"{config.POLYMARKET_GAMMA_URL}/markets", params=params)
        if not data or not isinstance(data, list) or len(data) == 0:
            break

        all_markets.extend(data)

        if len(data) < config.POLYMARKET_PAGE_LIMIT:
            break

    return all_markets


def fetch_polymarket_orderbook(token_id: str) -> Optional[dict]:
    """Fetch order book for a Polymarket token from CLOB API."""
    data = _get_with_retry(f"{config.POLYMARKET_CLOB_URL}/book", params={"token_id": token_id})
    return data


# ─────────────────────────────────────────────────────────
# NORMALIZERS
# ─────────────────────────────────────────────────────────

def normalize_kalshi_market(raw: dict) -> dict:
    """Convert a raw Kalshi market dict into the standard format."""
    yes_bid = raw.get("yes_bid_dollars") or raw.get("yes_bid", 0)
    yes_ask = raw.get("yes_ask_dollars") or raw.get("yes_ask", 0)
    no_bid = raw.get("no_bid_dollars") or raw.get("no_bid", 0)
    no_ask = raw.get("no_ask_dollars") or raw.get("no_ask", 0)

    # Kalshi prices can be in cents (0-99) or dollars (0.00-0.99)
    # Normalize to 0-1 probability scale
    def to_prob(val):
        if val is None:
            return 0.0
        val = float(val)
        if val > 1:
            return val / 100.0
        return val

    return {
        "platform": "kalshi",
        "event_id": raw.get("event_ticker", ""),
        "market_id": raw.get("ticker", ""),
        "title": raw.get("title", ""),
        "subtitle": raw.get("subtitle", ""),
        "category": raw.get("category", ""),
        "yes_bid": to_prob(yes_bid),
        "yes_ask": to_prob(yes_ask),
        "no_bid": to_prob(no_bid),
        "no_ask": to_prob(no_ask),
        "mid_price": (to_prob(yes_bid) + to_prob(yes_ask)) / 2 if yes_bid and yes_ask else to_prob(yes_bid),
        "volume": float(raw.get("volume", 0) or 0),
        "liquidity": float(raw.get("open_interest", 0) or 0),
        "end_date": raw.get("close_time") or raw.get("expiration_time", ""),
        "status": raw.get("status", ""),
        "raw": raw,
    }


def normalize_polymarket_market(raw: dict) -> dict:
    """Convert a raw Polymarket Gamma market dict into the standard format."""
    # outcomePrices is a JSON string like "[\"0.65\",\"0.35\"]"
    outcome_prices = [0.0, 0.0]
    try:
        import json
        prices_str = raw.get("outcomePrices", "[]")
        if isinstance(prices_str, str):
            parsed = json.loads(prices_str)
            outcome_prices = [float(p) for p in parsed]
        elif isinstance(prices_str, list):
            outcome_prices = [float(p) for p in prices_str]
    except (json.JSONDecodeError, ValueError, TypeError):
        pass

    yes_price = outcome_prices[0] if len(outcome_prices) > 0 else 0.0
    no_price = outcome_prices[1] if len(outcome_prices) > 1 else 0.0

    # Extract CLOB token IDs for order book fetching
    clob_token_ids = []
    try:
        import json
        ids_str = raw.get("clobTokenIds", "[]")
        if isinstance(ids_str, str):
            clob_token_ids = json.loads(ids_str)
        elif isinstance(ids_str, list):
            clob_token_ids = ids_str
    except (json.JSONDecodeError, ValueError, TypeError):
        pass

    return {
        "platform": "polymarket",
        "event_id": raw.get("slug", "") or raw.get("questionID", ""),
        "market_id": raw.get("id", "") or raw.get("conditionId", ""),
        "title": raw.get("question", "") or raw.get("groupItemTitle", ""),
        "subtitle": raw.get("description", "")[:200] if raw.get("description") else "",
        "category": raw.get("category", ""),
        "yes_bid": yes_price,
        "yes_ask": yes_price,  # Gamma only gives mid; order book gives real bid/ask
        "no_bid": no_price,
        "no_ask": no_price,
        "mid_price": yes_price,
        "volume": float(raw.get("volumeNum", 0) or raw.get("volume", 0) or 0),
        "liquidity": float(raw.get("liquidityNum", 0) or raw.get("liquidity", 0) or 0),
        "end_date": raw.get("endDate", "") or raw.get("endDateIso", ""),
        "status": "open" if raw.get("active") and not raw.get("closed") else "closed",
        "clob_token_ids": clob_token_ids,
        "raw": raw,
    }


def enrich_with_orderbook(market: dict) -> dict:
    """
    Fetch real bid/ask from order book and update market dict.
    Only called for markets that are part of a potential match.
    """
    if market["platform"] == "kalshi":
        book = fetch_kalshi_orderbook(market["market_id"])
        if book:
            yes_levels = book.get("yes_dollars", book.get("yes", []))
            no_levels = book.get("no_dollars", book.get("no", []))

            if yes_levels:
                # Kalshi book: list of [price, quantity] — best bid is highest price
                best_yes_bid = max(yes_levels, key=lambda x: float(x[0]))[0] if yes_levels else 0
                market["yes_bid"] = float(best_yes_bid) if float(best_yes_bid) <= 1 else float(best_yes_bid) / 100
                # Ask = 1 - best NO bid
                if no_levels:
                    best_no_bid = max(no_levels, key=lambda x: float(x[0]))[0]
                    best_no_bid_f = float(best_no_bid) if float(best_no_bid) <= 1 else float(best_no_bid) / 100
                    market["yes_ask"] = 1.0 - best_no_bid_f
                    market["no_bid"] = best_no_bid_f
                    market["no_ask"] = 1.0 - market["yes_bid"]
                market["book_depth"] = len(yes_levels) + len(no_levels)
            else:
                market["book_depth"] = 0

    elif market["platform"] == "polymarket":
        token_ids = market.get("clob_token_ids", [])
        if token_ids:
            # First token is typically YES
            book = fetch_polymarket_orderbook(token_ids[0])
            if book:
                bids = book.get("bids", [])
                asks = book.get("asks", [])
                if bids:
                    best_bid = max(bids, key=lambda x: float(x.get("price", 0)))
                    market["yes_bid"] = float(best_bid["price"])
                if asks:
                    best_ask = min(asks, key=lambda x: float(x.get("price", 999)))
                    market["yes_ask"] = float(best_ask["price"])
                market["no_bid"] = 1.0 - market["yes_ask"] if market["yes_ask"] else market["no_bid"]
                market["no_ask"] = 1.0 - market["yes_bid"] if market["yes_bid"] else market["no_ask"]
                market["book_depth"] = len(bids) + len(asks)
            else:
                market["book_depth"] = 0
        else:
            market["book_depth"] = 0

    return market
