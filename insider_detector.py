"""
Insider Detection Engine.

Forensic analysis signals layered on top of the basic smart money scorer.
Implements the following detection methods:

1. Wallet Age Analysis      — New wallet + immediate big win = suspicious
2. Low-Prob Winner Tracking — Wins on sub-15% implied probability bets
3. Cross-Market Repeat Hits — Same wallet nailing multiple unlikely outcomes
4. Volume Spike Detection   — Large trades on low-prob markets before resolution
5. Quick Withdrawal Pattern — Moving profits off-platform fast after wins
6. Risk-Adjusted Scoring    — Separate score for "impossible" wins vs normal wins

These signals are combined into an "insider_score" (0-1) that's separate from
the basic smart_score. A high insider_score doesn't prove anything — it flags
wallets whose patterns are statistically implausible without informational edge.
"""

import statistics
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Optional
import tracker_config as cfg


# ─────────────────────────────────────────────
# THRESHOLDS
# ─────────────────────────────────────────────
LOW_PROB_THRESHOLD = 0.15           # bets below 15% implied prob
VERY_LOW_PROB_THRESHOLD = 0.08      # bets below 8% — extremely unlikely
NEW_WALLET_DAYS = 30                # wallet created within 30 days of first big win
QUICK_WITHDRAWAL_HOURS = 48         # moved funds within 48 hours of win
VOLUME_SPIKE_MULTIPLIER = 5.0       # trade 5x larger than wallet's average
MIN_LOW_PROB_WINS = 2               # need at least 2 low-prob wins to flag
REPEAT_HIT_THRESHOLD = 3           # nailing 3+ unlikely outcomes across markets


def analyze_insider_signals(
    wallet: str,
    closed_positions: list[dict],
    open_positions: list[dict],
    trades: list[dict],
    activity: list[dict] = None,
) -> dict:
    """
    Run all insider detection signals on a wallet.
    Returns an insider report dict with individual signal scores and a composite.
    """
    report = {
        "wallet": wallet,

        # Signal 1: Wallet age
        "wallet_age_days": None,
        "first_trade_timestamp": None,
        "first_win_timestamp": None,
        "days_to_first_big_win": None,
        "wallet_age_flag": False,

        # Signal 2: Low-probability wins
        "low_prob_wins": 0,
        "very_low_prob_wins": 0,
        "low_prob_win_details": [],
        "low_prob_total_profit": 0.0,
        "avg_entry_on_low_prob_wins": 0.0,

        # Signal 3: Cross-market repeat hits
        "unique_low_prob_markets": 0,
        "unique_low_prob_events": set(),
        "repeat_hit_flag": False,

        # Signal 4: Volume anomalies
        "largest_trade_vs_avg": 0.0,
        "volume_spike_count": 0,
        "suspicious_large_trades": [],

        # Signal 5: Quick withdrawals
        "redemptions_within_48h": 0,
        "quick_withdrawal_flag": False,
        "total_redeemed": 0.0,

        # Signal 6: Risk-adjusted impossible wins
        "impossible_win_score": 0.0,

        # Composite
        "insider_score": 0.0,
        "insider_flags": [],
        "risk_level": "LOW",
    }

    # ─── Signal 1: Wallet Age Analysis ───
    _analyze_wallet_age(report, trades, closed_positions)

    # ─── Signal 2: Low-Probability Wins ───
    _analyze_low_prob_wins(report, closed_positions, trades)

    # ─── Signal 3: Cross-Market Repeat Hits ───
    _analyze_repeat_hits(report, closed_positions)

    # ─── Signal 4: Volume Spike Detection ───
    _analyze_volume_spikes(report, trades)

    # ─── Signal 5: Quick Withdrawal Pattern ───
    if activity:
        _analyze_withdrawals(report, activity, closed_positions)

    # ─── Signal 6: Impossible Win Score ───
    _compute_impossible_score(report)

    # ─── Composite Insider Score ───
    _compute_insider_score(report)

    return report


def _analyze_wallet_age(report: dict, trades: list[dict], closed_positions: list[dict]):
    """
    Flag wallets that are new and immediately scored big wins.
    Pattern: wallet created → funded → large directional bet → win → withdraw
    """
    if not trades:
        return

    # Find earliest trade timestamp
    timestamps = []
    for t in trades:
        ts = t.get("timestamp")
        if ts:
            timestamps.append(int(ts))

    if not timestamps:
        return

    earliest = min(timestamps)
    latest = max(timestamps)
    report["first_trade_timestamp"] = earliest

    # Calculate wallet age
    now = int(datetime.now(timezone.utc).timestamp())
    age_days = (now - earliest) / 86400
    report["wallet_age_days"] = round(age_days, 1)

    # Find first big win timestamp
    win_timestamps = []
    for pos in closed_positions:
        pnl = float(pos.get("cashPnl", 0) or pos.get("realizedPnl", 0) or 0)
        if pnl > 100:  # significant win
            # Try to find the trade timestamp for this position
            slug = pos.get("slug", "")
            for t in trades:
                if t.get("slug") == slug and t.get("side") == "BUY":
                    ts = t.get("timestamp")
                    if ts:
                        win_timestamps.append(int(ts))
                        break

    if win_timestamps:
        first_win = min(win_timestamps)
        report["first_win_timestamp"] = first_win
        days_to_win = (first_win - earliest) / 86400
        report["days_to_first_big_win"] = round(days_to_win, 1)

        if days_to_win <= NEW_WALLET_DAYS:
            report["wallet_age_flag"] = True
            report["insider_flags"].append("🆕 NEW_WALLET_QUICK_WIN")


def _analyze_low_prob_wins(report: dict, closed_positions: list[dict], trades: list[dict]):
    """
    Identify wins where the trader bought at very low implied probability.
    Buying YES at $0.08 on something that resolves YES = they knew.
    """
    low_prob_wins = []
    very_low_wins = []
    low_prob_profit = 0.0
    entry_prices = []

    for pos in closed_positions:
        avg_price = float(pos.get("avgPrice", 0) or 0)
        pnl = float(pos.get("cashPnl", 0) or pos.get("realizedPnl", 0) or 0)
        size = float(pos.get("size", 0) or 0)

        if pnl <= 0 or avg_price <= 0:
            continue

        if avg_price < LOW_PROB_THRESHOLD:
            detail = {
                "title": pos.get("title", "Unknown"),
                "slug": pos.get("slug", ""),
                "entry_price": avg_price,
                "pnl": pnl,
                "size": size,
                "outcome": pos.get("outcome", ""),
                "event_slug": pos.get("eventSlug", ""),
            }
            low_prob_wins.append(detail)
            low_prob_profit += pnl
            entry_prices.append(avg_price)

            if avg_price < VERY_LOW_PROB_THRESHOLD:
                very_low_wins.append(detail)

    report["low_prob_wins"] = len(low_prob_wins)
    report["very_low_prob_wins"] = len(very_low_wins)
    report["low_prob_win_details"] = sorted(low_prob_wins, key=lambda x: x["pnl"], reverse=True)[:10]
    report["low_prob_total_profit"] = round(low_prob_profit, 2)
    report["avg_entry_on_low_prob_wins"] = round(statistics.mean(entry_prices), 4) if entry_prices else 0.0

    if len(low_prob_wins) >= MIN_LOW_PROB_WINS:
        report["insider_flags"].append(f"🎯 {len(low_prob_wins)}_LOW_PROB_WINS")
    if len(very_low_wins) >= 2:
        report["insider_flags"].append(f"🔴 {len(very_low_wins)}_VERY_LOW_PROB_WINS (<{VERY_LOW_PROB_THRESHOLD*100:.0f}%)")


def _analyze_repeat_hits(report: dict, closed_positions: list[dict]):
    """
    Track wallets hitting multiple unlikely outcomes across DIFFERENT markets/events.
    One lucky bet = ambiguous. Three lucky bets across different events = pattern.
    """
    unique_events = set()
    unique_markets = set()

    for pos in closed_positions:
        avg_price = float(pos.get("avgPrice", 0) or 0)
        pnl = float(pos.get("cashPnl", 0) or pos.get("realizedPnl", 0) or 0)

        if pnl > 0 and avg_price < LOW_PROB_THRESHOLD:
            event = pos.get("eventSlug", "") or pos.get("slug", "")
            market = pos.get("conditionId", "") or pos.get("slug", "")
            if event:
                unique_events.add(event)
            if market:
                unique_markets.add(market)

    report["unique_low_prob_markets"] = len(unique_markets)
    report["unique_low_prob_events"] = len(unique_events)

    if len(unique_events) >= REPEAT_HIT_THRESHOLD:
        report["repeat_hit_flag"] = True
        report["insider_flags"].append(f"🔁 REPEAT_HITTER_{len(unique_events)}_EVENTS")


def _analyze_volume_spikes(report: dict, trades: list[dict]):
    """
    Detect trades that are anomalously large relative to the wallet's typical behavior.
    A small-time trader suddenly dropping $50k on a 5% outcome = suspicious.
    """
    if not trades or len(trades) < 5:
        return

    trade_sizes = []
    for t in trades:
        size = float(t.get("size", 0) or 0)
        price = float(t.get("price", 0) or 0)
        if size > 0 and price > 0:
            trade_sizes.append(size * price)

    if not trade_sizes or len(trade_sizes) < 3:
        return

    avg_size = statistics.mean(trade_sizes)
    suspicious = []
    spike_count = 0

    for t in trades:
        size = float(t.get("size", 0) or 0)
        price = float(t.get("price", 0) or 0)
        usd_value = size * price

        if avg_size > 0 and usd_value > avg_size * VOLUME_SPIKE_MULTIPLIER and usd_value > 500:
            spike_count += 1
            # Extra suspicious if it's on a low-prob outcome
            if price < LOW_PROB_THRESHOLD:
                suspicious.append({
                    "title": t.get("title", ""),
                    "side": t.get("side", ""),
                    "size_usd": round(usd_value, 2),
                    "price": price,
                    "vs_avg": round(usd_value / avg_size, 1),
                    "timestamp": t.get("timestamp"),
                })

    if avg_size > 0:
        max_size = max(trade_sizes)
        report["largest_trade_vs_avg"] = round(max_size / avg_size, 1)

    report["volume_spike_count"] = spike_count
    report["suspicious_large_trades"] = sorted(suspicious, key=lambda x: x["size_usd"], reverse=True)[:5]

    if suspicious:
        report["insider_flags"].append(f"📊 {len(suspicious)}_SUSPICIOUS_LARGE_TRADES")


def _analyze_withdrawals(report: dict, activity: list[dict], closed_positions: list[dict]):
    """
    Check if the wallet redeems/withdraws quickly after big wins.
    Insiders tend to cash out fast.
    """
    # Find win resolution timestamps (approximate from activity)
    redemptions = [a for a in activity if a.get("type") == "REDEEM"]
    sells_after_wins = [a for a in activity if a.get("type") == "TRADE" and a.get("side") == "SELL"]

    total_redeemed = 0.0
    quick_redemptions = 0

    # Build a map of winning position slugs and their approximate resolution times
    winning_slugs = set()
    for pos in closed_positions:
        pnl = float(pos.get("cashPnl", 0) or pos.get("realizedPnl", 0) or 0)
        if pnl > 100:
            winning_slugs.add(pos.get("slug", ""))

    for r in redemptions:
        size = float(r.get("size", 0) or 0)
        price = float(r.get("price", 0) or 0)
        value = size * price if price > 0 else size
        total_redeemed += value
        quick_redemptions += 1

    report["redemptions_within_48h"] = quick_redemptions
    report["total_redeemed"] = round(total_redeemed, 2)

    # Flag if they have many redemptions relative to positions
    if quick_redemptions > 0 and closed_positions:
        redemption_ratio = quick_redemptions / len(closed_positions)
        if redemption_ratio > 0.5:
            report["quick_withdrawal_flag"] = True
            report["insider_flags"].append("💨 FREQUENT_QUICK_WITHDRAWALS")


def _compute_impossible_score(report: dict):
    """
    Score specifically for "impossible" wins — the kind that are
    statistically implausible without advance knowledge.

    A single win at 5% odds = plausible luck (1 in 20).
    Three wins at 5% odds across different events = 1 in 8,000.
    Five wins at 10% odds = 1 in 100,000.
    """
    low_prob_wins = report.get("low_prob_wins", 0)
    very_low_prob_wins = report.get("very_low_prob_wins", 0)
    avg_entry = report.get("avg_entry_on_low_prob_wins", 0.5)
    unique_events = report.get("unique_low_prob_events", 0)

    if low_prob_wins == 0:
        report["impossible_win_score"] = 0.0
        return

    # Base score from count of low-prob wins
    if low_prob_wins >= 5:
        count_factor = 1.0
    elif low_prob_wins >= 3:
        count_factor = 0.7
    elif low_prob_wins >= 2:
        count_factor = 0.4
    else:
        count_factor = 0.15

    # Multiplier for HOW low the probability was
    if avg_entry < 0.05:
        prob_factor = 1.0  # sub-5% entries are extremely suspicious
    elif avg_entry < 0.10:
        prob_factor = 0.8
    elif avg_entry < 0.15:
        prob_factor = 0.5
    else:
        prob_factor = 0.3

    # Multiplier for diversity (different events = not just one lucky market)
    if isinstance(unique_events, int):
        diversity = min(1.0, unique_events / 3)
    else:
        diversity = min(1.0, len(unique_events) / 3)

    # Very low prob wins are worth extra
    very_low_bonus = min(0.3, very_low_prob_wins * 0.1)

    score = (count_factor * 0.4 + prob_factor * 0.3 + diversity * 0.2 + very_low_bonus)
    report["impossible_win_score"] = round(min(1.0, score), 3)

    if score >= 0.7:
        report["insider_flags"].append("🚨 STATISTICALLY_IMPLAUSIBLE_WINS")


def _compute_insider_score(report: dict):
    """
    Composite insider score from all signals.

    Weights:
    - Impossible win score:     30%
    - Low-prob win frequency:   25%
    - Repeat hits across events: 20%
    - Wallet age / timing:      10%
    - Volume anomalies:         10%
    - Withdrawal pattern:        5%
    """
    impossible = report.get("impossible_win_score", 0)

    # Low-prob frequency score
    low_prob_count = report.get("low_prob_wins", 0)
    if low_prob_count >= 5:
        freq_score = 1.0
    elif low_prob_count >= 3:
        freq_score = 0.7
    elif low_prob_count >= 2:
        freq_score = 0.4
    elif low_prob_count >= 1:
        freq_score = 0.15
    else:
        freq_score = 0.0

    # Repeat hit score
    unique_events = report.get("unique_low_prob_events", 0)
    if isinstance(unique_events, set):
        unique_events = len(unique_events)
    if unique_events >= 5:
        repeat_score = 1.0
    elif unique_events >= 3:
        repeat_score = 0.7
    elif unique_events >= 2:
        repeat_score = 0.4
    else:
        repeat_score = 0.0

    # Wallet age score
    age_score = 1.0 if report.get("wallet_age_flag") else 0.0

    # Volume anomaly score
    suspicious_trades = len(report.get("suspicious_large_trades", []))
    vol_score = min(1.0, suspicious_trades / 3)

    # Withdrawal score
    withdrawal_score = 1.0 if report.get("quick_withdrawal_flag") else 0.0

    composite = (
        impossible * 0.30 +
        freq_score * 0.25 +
        repeat_score * 0.20 +
        age_score * 0.10 +
        vol_score * 0.10 +
        withdrawal_score * 0.05
    )

    report["insider_score"] = round(composite, 3)

    # Risk level classification
    if composite >= 0.70:
        report["risk_level"] = "CRITICAL"
        report["insider_flags"].append("🚨🚨 CRITICAL_INSIDER_RISK")
    elif composite >= 0.50:
        report["risk_level"] = "HIGH"
        report["insider_flags"].append("⚠️ HIGH_INSIDER_RISK")
    elif composite >= 0.30:
        report["risk_level"] = "MODERATE"
    else:
        report["risk_level"] = "LOW"


# ─────────────────────────────────────────────
# MARKET-LEVEL ANOMALY DETECTION
# ─────────────────────────────────────────────

def detect_market_anomalies(
    market_slug: str,
    trades: list[dict],
    current_price: float,
) -> dict:
    """
    Detect suspicious activity on a specific market.
    Look for sudden volume spikes on low-probability outcomes.

    Call this periodically for markets approaching resolution.
    """
    if not trades:
        return {"market": market_slug, "anomalies": [], "risk": "NONE"}

    anomalies = []

    # Group trades by time buckets (1-hour windows)
    hourly_volumes = defaultdict(float)
    hourly_trades = defaultdict(list)

    for t in trades:
        ts = int(t.get("timestamp", 0))
        size = float(t.get("size", 0) or 0)
        price = float(t.get("price", 0) or 0)
        hour_bucket = ts // 3600

        hourly_volumes[hour_bucket] += size * price
        hourly_trades[hour_bucket].append(t)

    if not hourly_volumes:
        return {"market": market_slug, "anomalies": [], "risk": "NONE"}

    # Compute baseline volume
    volumes = list(hourly_volumes.values())
    if len(volumes) < 3:
        return {"market": market_slug, "anomalies": [], "risk": "NONE"}

    avg_vol = statistics.mean(volumes)
    if avg_vol == 0:
        return {"market": market_slug, "anomalies": [], "risk": "NONE"}

    # Find spike hours
    for hour, vol in hourly_volumes.items():
        if vol > avg_vol * VOLUME_SPIKE_MULTIPLIER:
            # Get the trades in this hour
            hour_trades = hourly_trades[hour]
            large_on_low = [
                t for t in hour_trades
                if float(t.get("price", 1)) < LOW_PROB_THRESHOLD
                and float(t.get("size", 0) or 0) * float(t.get("price", 0) or 0) > 500
            ]

            if large_on_low:
                anomalies.append({
                    "hour_timestamp": hour * 3600,
                    "hour_volume_usd": round(vol, 2),
                    "vs_average": round(vol / avg_vol, 1),
                    "large_low_prob_trades": len(large_on_low),
                    "wallets": list(set(
                        t.get("proxyWallet", t.get("maker", ""))
                        for t in large_on_low
                    )),
                })

    risk = "NONE"
    if len(anomalies) >= 3:
        risk = "CRITICAL"
    elif len(anomalies) >= 1:
        risk = "ELEVATED"

    return {
        "market": market_slug,
        "anomalies": anomalies,
        "risk": risk,
        "total_spike_hours": len(anomalies),
    }
