"""
Polymarket Data Fetcher.
Pulls leaderboard, positions, trades, and activity for any wallet.
All endpoints are public (no auth needed for reads).
"""

import time
import requests
from typing import Optional
import tracker_config as cfg


def _get(url: str, params: dict = None, max_retries: int = 3, timeout: int = 20) -> Optional[any]:
    """GET with retry and rate-limit handling."""
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code == 429:
                wait = 2 ** (attempt + 1)
                print(f"  ⏳ Rate limited, waiting {wait}s...")
                time.sleep(wait)
                continue
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            if attempt == max_retries - 1:
                print(f"  ❌ Failed: {url} — {e}")
                return None
            time.sleep(1)
    return None


# ─────────────────────────────────────────────
# LEADERBOARD
# ─────────────────────────────────────────────

def fetch_leaderboard(period: str = "all", limit: int = None) -> list[dict]:
    """
    Fetch the Polymarket trader leaderboard.
    period: 'all', 'month', 'week', 'day'
    Returns list of: {rank, proxyWallet, userName, vol, pnl, profileImage, ...}
    """
    limit = limit or cfg.LEADERBOARD_LIMIT
    params = {"limit": limit}
    if period and period != "all":
        params["period"] = period

    data = _get(f"{cfg.DATA_API_URL}/v1/leaderboard", params=params)
    if data and isinstance(data, list):
        return data
    return []


# ─────────────────────────────────────────────
# POSITIONS (open + closed)
# ─────────────────────────────────────────────

def fetch_positions(wallet: str, closed: bool = False) -> list[dict]:
    """
    Fetch positions for a wallet.
    closed=False: current open positions
    closed=True: resolved/closed positions (critical for win rate calc)

    Note: closed-positions accepts sortBy: REALIZEDPNL, TITLE, PRICE, AVGPRICE
          positions accepts sortBy: CURRENT, INITIAL, TOKENS, CASHPNL, PERCENTPNL, TITLE, RESOLVING, PRICE, AVGPRICE
    """
    endpoint = "closed-positions" if closed else "positions"
    all_positions = []
    offset = 0

    # Different endpoints accept different sortBy values
    sort_by = "REALIZEDPNL" if closed else "CASHPNL"

    for _ in range(cfg.MAX_TRADE_PAGES):
        params = {
            "user": wallet,
            "limit": cfg.POSITIONS_LIMIT,
            "offset": offset,
            "sortBy": sort_by,
            "sortDirection": "DESC",
        }
        data = _get(f"{cfg.DATA_API_URL}/{endpoint}", params=params)
        if not data or not isinstance(data, list) or len(data) == 0:
            break
        all_positions.extend(data)
        if len(data) < cfg.POSITIONS_LIMIT:
            break
        offset += cfg.POSITIONS_LIMIT

    return all_positions


# ─────────────────────────────────────────────
# TRADES
# ─────────────────────────────────────────────

def fetch_trades(wallet: str, limit: int = None) -> list[dict]:
    """
    Fetch trade history for a wallet.
    Returns: [{side, asset, conditionId, size, price, timestamp, title, slug, outcome, ...}]
    """
    limit = limit or cfg.TRADES_PER_PAGE
    all_trades = []
    offset = 0

    for _ in range(cfg.MAX_TRADE_PAGES):
        params = {
            "user": wallet,
            "limit": limit,
            "offset": offset,
            "sortBy": "TIMESTAMP",
            "sortDirection": "DESC",
        }
        data = _get(f"{cfg.DATA_API_URL}/trades", params=params)
        if not data or not isinstance(data, list) or len(data) == 0:
            break
        all_trades.extend(data)
        if len(data) < limit:
            break
        offset += limit

    return all_trades


# ─────────────────────────────────────────────
# ACTIVITY (includes redemptions = realized wins)
# ─────────────────────────────────────────────

def fetch_activity(wallet: str, activity_type: str = None) -> list[dict]:
    """
    Fetch on-chain activity for a wallet.
    activity_type: 'TRADE', 'SPLIT', 'MERGE', 'REDEEM', 'REWARD', 'CONVERSION' or None for all.
    """
    all_activity = []
    offset = 0

    for _ in range(cfg.MAX_TRADE_PAGES):
        params = {
            "user": wallet,
            "limit": cfg.TRADES_PER_PAGE,
            "offset": offset,
        }
        if activity_type:
            params["type"] = activity_type

        data = _get(f"{cfg.DATA_API_URL}/activity", params=params)
        if not data or not isinstance(data, list) or len(data) == 0:
            break
        all_activity.extend(data)
        if len(data) < cfg.TRADES_PER_PAGE:
            break
        offset += cfg.TRADES_PER_PAGE

    return all_activity


# ─────────────────────────────────────────────
# MARKET DATA
# ─────────────────────────────────────────────

def fetch_market_by_condition(condition_id: str) -> Optional[dict]:
    """Fetch market metadata by condition ID."""
    params = {"condition_id": condition_id}
    data = _get(f"{cfg.GAMMA_API_URL}/markets", params=params)
    if data and isinstance(data, list) and len(data) > 0:
        return data[0]
    return None


def fetch_market_by_slug(slug: str) -> Optional[dict]:
    """Fetch market metadata by slug."""
    data = _get(f"{cfg.GAMMA_API_URL}/markets/{slug}")
    return data


def fetch_market_price_history(token_id: str, interval: str = "1d") -> Optional[list]:
    """Fetch price history for a token."""
    params = {"market": token_id, "interval": interval}
    data = _get(f"{cfg.CLOB_API_URL}/prices-history", params=params)
    if data and isinstance(data, list):
        return data
    return None


# ─────────────────────────────────────────────
# LATEST TRADES (for real-time monitoring)
# ─────────────────────────────────────────────

def fetch_latest_trades(wallet: str, since_timestamp: int = 0) -> list[dict]:
    """
    Fetch trades for a wallet newer than since_timestamp.
    Used for real-time alert polling.
    """
    params = {
        "user": wallet,
        "limit": 20,
        "sortBy": "TIMESTAMP",
        "sortDirection": "DESC",
    }
    if since_timestamp:
        params["start"] = since_timestamp

    data = _get(f"{cfg.DATA_API_URL}/activity", params=params)
    if data and isinstance(data, list):
        # Filter to only TRADE type and after our timestamp
        trades = [
            t for t in data
            if t.get("type") == "TRADE"
            and (int(t.get("timestamp", 0)) > since_timestamp if since_timestamp else True)
        ]
        return trades
    return []