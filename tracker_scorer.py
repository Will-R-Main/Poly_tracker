"""
Smart Money Scoring Engine.

Analyzes a Polymarket wallet and produces a composite "smart score" (0-1)
based on four signals:

1. Early Entry Score  (weight: 0.35) — Did they buy cheap before the price moved?
2. Win Rate Score     (weight: 0.25) — What % of their resolved markets were winners?
3. Conviction Score   (weight: 0.20) — Do they bet big on few markets (concentrated)?
4. PnL Consistency    (weight: 0.20) — Steady profits vs. one lucky hit?

A high composite score flags a wallet as potential "smart money" / insider.
"""

import statistics
from collections import defaultdict
from typing import Optional
import tracker_config as cfg


def analyze_wallet(
    wallet: str,
    closed_positions: list[dict],
    open_positions: list[dict],
    trades: list[dict],
    leaderboard_entry: dict = None,
) -> dict:
    """
    Full analysis of a wallet. Returns a score report.
    """
    report = {
        "wallet": wallet,
        "username": "",
        "total_pnl": 0.0,
        "total_volume": 0.0,
        "resolved_markets": 0,
        "wins": 0,
        "losses": 0,
        "win_rate": 0.0,
        "avg_entry_price_on_wins": 0.0,
        "avg_profit_per_win": 0.0,
        "max_single_win": 0.0,
        "max_single_loss": 0.0,
        "markets_traded": 0,
        "avg_position_size": 0.0,
        "concentration_ratio": 0.0,
        "pnl_stddev": 0.0,
        "early_entry_score": 0.0,
        "win_rate_score": 0.0,
        "conviction_score": 0.0,
        "consistency_score": 0.0,
        "smart_score": 0.0,
        "flags": [],
        "top_wins": [],
        "active_positions": [],
    }

    if leaderboard_entry:
        report["username"] = leaderboard_entry.get("userName", "") or leaderboard_entry.get("pseudonym", "")
        report["total_pnl"] = float(leaderboard_entry.get("pnl", 0) or 0)
        report["total_volume"] = float(leaderboard_entry.get("vol", 0) or 0)

    # ─────────────────────────────────────────
    # Analyze closed positions (resolved markets)
    # ─────────────────────────────────────────
    if not closed_positions:
        report["flags"].append("NO_CLOSED_POSITIONS")
        return report

    wins = []
    losses = []
    market_pnls = []
    entry_prices_on_wins = []

    for pos in closed_positions:
        cash_pnl = float(pos.get("cashPnl", 0) or 0)
        avg_price = float(pos.get("avgPrice", 0) or 0)
        size = float(pos.get("size", 0) or 0)
        initial_value = float(pos.get("initialValue", 0) or 0)

        market_pnls.append(cash_pnl)

        if cash_pnl > 0:
            wins.append(pos)
            if avg_price > 0:
                entry_prices_on_wins.append(avg_price)
        elif cash_pnl < 0:
            losses.append(pos)

    report["resolved_markets"] = len(closed_positions)
    report["wins"] = len(wins)
    report["losses"] = len(losses)
    report["win_rate"] = len(wins) / len(closed_positions) if closed_positions else 0

    if wins:
        win_pnls = [float(w.get("cashPnl", 0) or 0) for w in wins]
        report["avg_profit_per_win"] = statistics.mean(win_pnls)
        report["max_single_win"] = max(win_pnls)
        report["top_wins"] = sorted(wins, key=lambda w: float(w.get("cashPnl", 0) or 0), reverse=True)[:5]

    if losses:
        loss_pnls = [float(l.get("cashPnl", 0) or 0) for l in losses]
        report["max_single_loss"] = min(loss_pnls)

    if entry_prices_on_wins:
        report["avg_entry_price_on_wins"] = statistics.mean(entry_prices_on_wins)

    # ─────────────────────────────────────────
    # SCORE 1: Early Entry (0.35 weight)
    # ─────────────────────────────────────────
    # Measures: on winning positions, how cheap did they buy?
    # Buying YES at 0.20 on a market that resolves YES (pays $1) = huge edge
    # Score = how far below 0.50 their avg winning entry price is
    report["early_entry_score"] = _score_early_entry(entry_prices_on_wins)

    # ─────────────────────────────────────────
    # SCORE 2: Win Rate (0.25 weight)
    # ─────────────────────────────────────────
    # Adjusted for sample size — need enough resolved markets
    report["win_rate_score"] = _score_win_rate(report["win_rate"], report["resolved_markets"])

    # ─────────────────────────────────────────
    # SCORE 3: Conviction / Concentration (0.20 weight)
    # ─────────────────────────────────────────
    # Insiders don't diversify — they hit a few markets hard
    all_positions = closed_positions + open_positions
    report["markets_traded"] = len(set(
        p.get("conditionId", "") or p.get("slug", "") for p in all_positions
    ))
    position_sizes = [float(p.get("initialValue", 0) or 0) for p in all_positions if float(p.get("initialValue", 0) or 0) > 0]
    report["avg_position_size"] = statistics.mean(position_sizes) if position_sizes else 0

    report["conviction_score"] = _score_conviction(position_sizes, report["markets_traded"], report["win_rate"])

    # ─────────────────────────────────────────
    # SCORE 4: PnL Consistency (0.20 weight)
    # ─────────────────────────────────────────
    # Steady small wins > one massive lucky hit
    report["consistency_score"] = _score_consistency(market_pnls)

    if market_pnls and len(market_pnls) > 1:
        report["pnl_stddev"] = statistics.stdev(market_pnls)

    # ─────────────────────────────────────────
    # COMPOSITE SMART SCORE
    # ─────────────────────────────────────────
    report["smart_score"] = (
        report["early_entry_score"] * cfg.WEIGHT_EARLY_ENTRY +
        report["win_rate_score"] * cfg.WEIGHT_WIN_RATE +
        report["conviction_score"] * cfg.WEIGHT_CONVICTION +
        report["consistency_score"] * cfg.WEIGHT_PNL_CONSISTENCY
    )

    # ─────────────────────────────────────────
    # FLAGS
    # ─────────────────────────────────────────
    if report["win_rate"] >= 0.85 and report["resolved_markets"] >= 10:
        report["flags"].append("🔥 EXTREMELY_HIGH_WIN_RATE")
    if report["avg_entry_price_on_wins"] < 0.25 and report["wins"] >= 5:
        report["flags"].append("🎯 CONSISTENTLY_EARLY_ENTRIES")
    if report["smart_score"] >= 0.80:
        report["flags"].append("🧠 TOP_TIER_SMART_MONEY")
    if report["smart_score"] >= cfg.MIN_SMART_SCORE:
        report["flags"].append("💰 SMART_MONEY_CANDIDATE")
    if report["total_pnl"] >= 50000:
        report["flags"].append("🐋 WHALE")
    if report["markets_traded"] <= 10 and report["win_rate"] >= 0.80:
        report["flags"].append("⚡ CONCENTRATED_WINNER")

    # Active positions for copy-trading
    report["active_positions"] = [
        {
            "title": p.get("title", ""),
            "slug": p.get("slug", ""),
            "outcome": p.get("outcome", ""),
            "size": float(p.get("size", 0) or 0),
            "avg_price": float(p.get("avgPrice", 0) or 0),
            "current_price": float(p.get("curPrice", 0) or 0),
            "current_value": float(p.get("currentValue", 0) or 0),
            "unrealized_pnl": float(p.get("cashPnl", 0) or 0),
        }
        for p in open_positions[:20]
    ]

    return report


# ─────────────────────────────────────────────
# SCORING FUNCTIONS
# ─────────────────────────────────────────────

def _score_early_entry(entry_prices: list[float]) -> float:
    """
    Score 0-1 based on how cheap the trader bought before winning.
    Avg entry of 0.10 → score ~1.0 (bought very early)
    Avg entry of 0.50 → score ~0.0 (no early edge)
    Avg entry of 0.80 → score ~0.0 (bought expensive favorites)
    """
    if not entry_prices or len(entry_prices) < 3:
        return 0.0

    avg = statistics.mean(entry_prices)

    if avg >= 0.50:
        return 0.0  # no early entry signal
    if avg <= 0.05:
        return 1.0  # extremely early

    # Linear scale: 0.05 → 1.0, 0.50 → 0.0
    score = (0.50 - avg) / 0.45
    return max(0.0, min(1.0, score))


def _score_win_rate(win_rate: float, sample_size: int) -> float:
    """
    Win rate score adjusted for sample size.
    80% win rate with 3 markets = not convincing.
    80% win rate with 30 markets = very convincing.
    """
    if sample_size < cfg.MIN_RESOLVED_MARKETS:
        return 0.0

    # Raw win rate score (65% → 0.0, 100% → 1.0)
    if win_rate < cfg.MIN_WIN_RATE:
        return 0.0
    raw = (win_rate - cfg.MIN_WIN_RATE) / (1.0 - cfg.MIN_WIN_RATE)

    # Sample size confidence multiplier (5 → 0.3, 10 → 0.6, 20+ → 1.0)
    confidence = min(1.0, sample_size / 20)

    return raw * confidence


def _score_conviction(position_sizes: list[float], market_count: int, win_rate: float) -> float:
    """
    Score based on concentration: few markets, large bets, high win rate.
    Insiders don't diversify — they know which markets to hit.
    """
    if not position_sizes or market_count == 0:
        return 0.0

    avg_size = statistics.mean(position_sizes)

    # Concentration: fewer markets = higher score
    if market_count <= 5:
        concentration = 1.0
    elif market_count <= 15:
        concentration = 0.7
    elif market_count <= 30:
        concentration = 0.4
    else:
        concentration = 0.2

    # Size factor: bigger bets = more conviction
    if avg_size >= 5000:
        size_factor = 1.0
    elif avg_size >= 1000:
        size_factor = 0.7
    elif avg_size >= 200:
        size_factor = 0.4
    else:
        size_factor = 0.2

    # Only counts if they're also winning
    win_factor = min(1.0, win_rate / 0.70) if win_rate > 0.5 else 0.2

    return concentration * 0.4 + size_factor * 0.3 + win_factor * 0.3


def _score_consistency(market_pnls: list[float]) -> float:
    """
    Score based on PnL consistency across markets.
    Many small wins → high score (consistent edge)
    One huge win, rest losses → low score (lucky)
    """
    if not market_pnls or len(market_pnls) < 3:
        return 0.0

    positive_pnls = [p for p in market_pnls if p > 0]
    if not positive_pnls:
        return 0.0

    total_profit = sum(positive_pnls)
    max_single = max(positive_pnls)

    if total_profit <= 0:
        return 0.0

    # What fraction of total profit came from the single best trade?
    # If one trade = 80% of profit, they got lucky.
    # If top trade = 10% of profit, they have a consistent edge.
    concentration = max_single / total_profit

    if concentration >= 0.80:
        return 0.1  # one lucky hit
    elif concentration >= 0.50:
        return 0.3
    elif concentration >= 0.30:
        return 0.6
    else:
        return 0.9  # profits spread across many wins


def rank_wallets(reports: list[dict]) -> list[dict]:
    """Sort wallet reports by smart_score descending, apply filters."""
    filtered = [
        r for r in reports
        if r["resolved_markets"] >= cfg.MIN_RESOLVED_MARKETS
        and r["total_pnl"] >= cfg.MIN_PNL_USD
    ]
    return sorted(filtered, key=lambda r: r["smart_score"], reverse=True)
