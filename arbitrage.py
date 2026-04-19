"""
Arbitrage Detection Engine & Simulation Engine.
Detects theoretical arbitrage opportunities and simulates trades.
"""

import random
import time
from datetime import datetime, timezone
import config


def detect_arbitrage(matched_pair: dict) -> dict:
    """
    Given a matched pair of markets, detect whether an arbitrage opportunity exists.

    Two-leg hedge strategies:
    Strategy 1: Buy YES on Kalshi + Buy NO on Polymarket
    Strategy 2: Buy YES on Polymarket + Buy NO on Kalshi

    Condition for arb: cost of YES_A + NO_B < 1.0

    Returns an opportunity dict (or None-status dict if no opportunity).
    """
    k = matched_pair["kalshi"]
    p = matched_pair["polymarket"]
    confidence = matched_pair["confidence"]
    ts = datetime.now(timezone.utc).isoformat()

    # Extract prices — use ask for buying (worst-case entry)
    k_yes_ask = k.get("yes_ask", 0) or k.get("yes_bid", 0)
    k_no_ask = k.get("no_ask", 0) or k.get("no_bid", 0)
    p_yes_ask = p.get("yes_ask", 0) or p.get("yes_bid", 0)
    p_no_ask = p.get("no_ask", 0) or p.get("no_bid", 0)

    # Also try with bid prices for the "sell" interpretation
    k_yes_bid = k.get("yes_bid", 0)
    k_no_bid = k.get("no_bid", 0)
    p_yes_bid = p.get("yes_bid", 0)
    p_no_bid = p.get("no_bid", 0)

    results = []

    # Strategy 1: Buy Kalshi YES + Buy Polymarket NO
    if k_yes_ask > 0 and p_no_ask > 0:
        cost_1 = k_yes_ask + p_no_ask
        theoretical_profit_1 = 1.0 - cost_1
        results.append({
            "strategy": "Buy Kalshi YES + Buy Polymarket NO",
            "leg_1": {"platform": "kalshi", "side": "YES", "price": k_yes_ask},
            "leg_2": {"platform": "polymarket", "side": "NO", "price": p_no_ask},
            "total_cost": cost_1,
            "theoretical_profit": theoretical_profit_1,
        })

    # Strategy 2: Buy Polymarket YES + Buy Kalshi NO
    if p_yes_ask > 0 and k_no_ask > 0:
        cost_2 = p_yes_ask + k_no_ask
        theoretical_profit_2 = 1.0 - cost_2
        results.append({
            "strategy": "Buy Polymarket YES + Buy Kalshi NO",
            "leg_1": {"platform": "polymarket", "side": "YES", "price": p_yes_ask},
            "leg_2": {"platform": "kalshi", "side": "NO", "price": k_no_ask},
            "total_cost": cost_2,
            "theoretical_profit": theoretical_profit_2,
        })

    if not results:
        return _no_opportunity(k, p, confidence, ts, "No valid price data")

    # Pick the best strategy
    best = max(results, key=lambda r: r["theoretical_profit"])

    if best["theoretical_profit"] < config.MIN_THEORETICAL_PROFIT:
        return _no_opportunity(
            k, p, confidence, ts,
            f"Theoretical profit {best['theoretical_profit']:.4f} below threshold {config.MIN_THEORETICAL_PROFIT}",
        )

    # Apply friction costs
    fees = config.FEE_PER_LEG * 2
    slippage = config.SLIPPAGE_BUFFER * 2
    net_profit = best["theoretical_profit"] - fees - slippage

    # Liquidity check
    k_liquidity = k.get("liquidity", 0)
    p_liquidity = p.get("liquidity", 0)
    liquidity_ok = (k_liquidity >= config.MIN_LIQUIDITY_USD or k_liquidity == 0) and \
                   (p_liquidity >= config.MIN_LIQUIDITY_USD or p_liquidity == 0)

    # Classify the opportunity
    if net_profit >= config.MIN_NET_PROFIT and liquidity_ok:
        status = "VALID"
    elif net_profit >= config.MIN_NET_PROFIT and not liquidity_ok:
        status = "VALID (LOW LIQUIDITY)"
    elif net_profit > 0:
        status = "MARGINAL"
    else:
        status = "INVALID (COSTS EXCEED EDGE)"

    edge_label = _edge_label(net_profit)

    return {
        "timestamp": ts,
        "kalshi_event": k.get("event_id", ""),
        "kalshi_market": k.get("market_id", ""),
        "kalshi_title": k.get("title", ""),
        "polymarket_event": p.get("event_id", ""),
        "polymarket_market": p.get("market_id", ""),
        "polymarket_title": p.get("title", ""),
        "confidence": confidence,
        "strategy": best["strategy"],
        "leg_1_platform": best["leg_1"]["platform"],
        "leg_1_side": best["leg_1"]["side"],
        "leg_1_price": best["leg_1"]["price"],
        "leg_2_platform": best["leg_2"]["platform"],
        "leg_2_side": best["leg_2"]["side"],
        "leg_2_price": best["leg_2"]["price"],
        "total_cost": best["total_cost"],
        "theoretical_profit": best["theoretical_profit"],
        "fees": fees,
        "slippage": slippage,
        "net_profit": net_profit,
        "kalshi_liquidity": k_liquidity,
        "polymarket_liquidity": p_liquidity,
        "liquidity_ok": liquidity_ok,
        "status": status,
        "edge_label": edge_label,
        "is_opportunity": net_profit > 0,
    }


def simulate_trade(opportunity: dict) -> dict:
    """
    Simulate execution of a detected opportunity.
    Adds realistic execution assumptions: delay, fill quality, adjusted prices.
    """
    if not opportunity.get("is_opportunity"):
        return {**opportunity, "simulated": False}

    # Simulate execution delay
    delay = random.uniform(*config.EXECUTION_DELAY_RANGE)
    time.sleep(0)  # don't actually sleep in the bot loop, just model it

    # Simulate price movement during delay (adverse selection)
    price_drift = random.uniform(0.001, 0.01)  # prices move against us
    sim_leg_1_price = opportunity["leg_1_price"] + price_drift
    sim_leg_2_price = opportunity["leg_2_price"] + price_drift

    # Simulate partial fill probability
    fill_probability = random.uniform(0.7, 1.0)
    fill_fraction = min(1.0, fill_probability)

    sim_cost = sim_leg_1_price + sim_leg_2_price
    sim_theoretical = 1.0 - sim_cost
    sim_net = sim_theoretical - opportunity["fees"] - opportunity["slippage"]
    sim_pnl = sim_net * config.SIMULATED_POSITION_SIZE * fill_fraction

    return {
        **opportunity,
        "simulated": True,
        "sim_delay_seconds": round(delay, 2),
        "sim_leg_1_fill_price": round(sim_leg_1_price, 4),
        "sim_leg_2_fill_price": round(sim_leg_2_price, 4),
        "sim_fill_fraction": round(fill_fraction, 3),
        "sim_total_cost": round(sim_cost, 4),
        "sim_net_profit": round(sim_net, 4),
        "sim_pnl_usd": round(sim_pnl, 2),
        "sim_survived": sim_net > 0,
    }


def _edge_label(net_profit: float) -> str:
    if net_profit >= 0.05:
        return "HIGH EDGE"
    elif net_profit >= 0.02:
        return "MEDIUM EDGE"
    elif net_profit >= 0.005:
        return "LOW EDGE"
    elif net_profit > 0:
        return "MICRO EDGE"
    else:
        return "NO EDGE"


def _no_opportunity(k: dict, p: dict, confidence: float, ts: str, reason: str) -> dict:
    return {
        "timestamp": ts,
        "kalshi_event": k.get("event_id", ""),
        "kalshi_market": k.get("market_id", ""),
        "kalshi_title": k.get("title", ""),
        "polymarket_event": p.get("event_id", ""),
        "polymarket_market": p.get("market_id", ""),
        "polymarket_title": p.get("title", ""),
        "confidence": confidence,
        "strategy": "N/A",
        "leg_1_platform": "",
        "leg_1_side": "",
        "leg_1_price": 0.0,
        "leg_2_platform": "",
        "leg_2_side": "",
        "leg_2_price": 0.0,
        "total_cost": 0.0,
        "theoretical_profit": 0.0,
        "fees": 0.0,
        "slippage": 0.0,
        "net_profit": 0.0,
        "kalshi_liquidity": k.get("liquidity", 0),
        "polymarket_liquidity": p.get("liquidity", 0),
        "liquidity_ok": False,
        "status": f"NO OPPORTUNITY ({reason})",
        "edge_label": "NO EDGE",
        "is_opportunity": False,
    }
