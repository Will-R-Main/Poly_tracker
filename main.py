#!/usr/bin/env python3
"""
Cross-Market Prediction Arbitrage Simulator Bot (MVP)
=====================================================
Kalshi ↔ Polymarket

SIMULATION ONLY — No real trading, no order submission.

Answers the question:
"If I had perfect execution, would arbitrage exist —
 and would it survive real-world constraints?"

Usage:
    python main.py              # Run continuous scanner
    python main.py --once       # Run a single scan and exit
    python main.py --stats      # Show session statistics and exit
"""

import sys
import time
import argparse
from datetime import datetime, timezone

import config
from data_layer import (
    fetch_kalshi_markets,
    fetch_polymarket_markets,
    normalize_kalshi_market,
    normalize_polymarket_market,
    enrich_with_orderbook,
)
from matcher import find_matches
from arbitrage import detect_arbitrage, simulate_trade
from storage import init_db, log_signal, log_scan, get_summary_stats
from display import (
    console,
    print_banner,
    print_scan_header,
    print_fetch_status,
    print_match_summary,
    print_opportunity,
    print_no_opportunities,
    print_cycle_summary,
    print_session_stats,
    print_error,
    print_waiting,
)


def run_scan(conn, cycle: int) -> dict:
    """Execute one full scan cycle. Returns scan summary dict."""
    scan_start = time.time()
    ts = datetime.now(timezone.utc).isoformat()

    print_scan_header(cycle)

    # ── Step 1: Fetch raw markets ──
    console.print("  [dim]Fetching Kalshi markets...[/dim]")
    raw_kalshi = fetch_kalshi_markets()
    print_fetch_status("Kalshi", len(raw_kalshi))

    console.print("  [dim]Fetching Polymarket markets...[/dim]")
    raw_poly = fetch_polymarket_markets()
    print_fetch_status("Polymarket", len(raw_poly))

    if not raw_kalshi or not raw_poly:
        print_error("Failed to fetch markets from one or both platforms.")
        return {
            "timestamp": ts,
            "kalshi_markets_fetched": len(raw_kalshi),
            "polymarket_markets_fetched": len(raw_poly),
            "matches_found": 0,
            "opportunities_found": 0,
            "valid_opportunities": 0,
            "scan_duration_seconds": round(time.time() - scan_start, 2),
        }

    # ── Step 2: Normalize ──
    console.print("  [dim]Normalizing market data...[/dim]")
    kalshi_markets = [normalize_kalshi_market(m) for m in raw_kalshi]
    poly_markets = [normalize_polymarket_market(m) for m in raw_poly]

    # Filter out markets with no prices
    kalshi_markets = [m for m in kalshi_markets if m["yes_bid"] > 0 or m["yes_ask"] > 0]
    poly_markets = [m for m in poly_markets if m["yes_bid"] > 0 or m["yes_ask"] > 0]

    # ── Step 3: Match events ──
    console.print("  [dim]Matching events across platforms...[/dim]")
    matches = find_matches(kalshi_markets, poly_markets)
    print_match_summary(len(matches), len(kalshi_markets), len(poly_markets))

    # ── Step 4: Enrich with order book data & detect arbitrage ──
    opportunities_found = 0
    valid_opportunities = 0

    if matches:
        console.print(f"  [dim]Enriching {len(matches)} matches with order book data...[/dim]")

    for match in matches:
        # Fetch real bid/ask from order books
        match["kalshi"] = enrich_with_orderbook(match["kalshi"])
        match["polymarket"] = enrich_with_orderbook(match["polymarket"])

        # Detect arbitrage
        opp = detect_arbitrage(match)

        if opp["is_opportunity"]:
            opportunities_found += 1

            # Simulate trade
            opp = simulate_trade(opp)

            if "VALID" in opp.get("status", ""):
                valid_opportunities += 1

            print_opportunity(opp)

        elif config.SHOW_ALL_MATCHES:
            print_opportunity(opp)

        # Log every signal to database
        log_signal(conn, opp)

    if opportunities_found == 0:
        print_no_opportunities()

    scan_duration = round(time.time() - scan_start, 2)

    scan_data = {
        "timestamp": ts,
        "kalshi_markets_fetched": len(raw_kalshi),
        "polymarket_markets_fetched": len(raw_poly),
        "matches_found": len(matches),
        "opportunities_found": opportunities_found,
        "valid_opportunities": valid_opportunities,
        "scan_duration_seconds": scan_duration,
    }

    log_scan(conn, scan_data)
    print_cycle_summary(scan_data)

    return scan_data


def main():
    parser = argparse.ArgumentParser(description="Cross-Market Arbitrage Simulator")
    parser.add_argument("--once", action="store_true", help="Run a single scan and exit")
    parser.add_argument("--stats", action="store_true", help="Show session stats and exit")
    parser.add_argument("--show-all", action="store_true", help="Show all matches, not just opportunities")
    parser.add_argument("--interval", type=int, default=config.POLL_INTERVAL_SECONDS, help="Seconds between scans")
    parser.add_argument("--threshold", type=float, default=config.MATCH_CONFIDENCE_THRESHOLD, help="Match confidence threshold (0-1)")
    args = parser.parse_args()

    # Apply CLI overrides
    if args.show_all:
        config.SHOW_ALL_MATCHES = True
    if args.threshold != config.MATCH_CONFIDENCE_THRESHOLD:
        config.MATCH_CONFIDENCE_THRESHOLD = args.threshold

    # Initialize database
    conn = init_db()

    if args.stats:
        stats = get_summary_stats(conn)
        print_banner()
        print_session_stats(stats)
        conn.close()
        return

    print_banner()
    console.print(f"  [dim]Poll interval: {args.interval}s | Confidence threshold: {config.MATCH_CONFIDENCE_THRESHOLD} | Min net profit: {config.MIN_NET_PROFIT}[/dim]")
    console.print(f"  [dim]Database: {config.DB_PATH} | Simulated position: ${config.SIMULATED_POSITION_SIZE}[/dim]")
    console.print(f"  [dim]Fee per leg: {config.FEE_PER_LEG} | Slippage buffer: {config.SLIPPAGE_BUFFER}[/dim]")
    console.print()

    if args.once:
        run_scan(conn, 1)
        stats = get_summary_stats(conn)
        print_session_stats(stats)
        conn.close()
        return

    # Continuous loop
    cycle = 0
    try:
        while True:
            cycle += 1
            run_scan(conn, cycle)
            print_waiting(args.interval)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        console.print("\n\n  [bold yellow]Scanner stopped by user.[/bold yellow]")
        stats = get_summary_stats(conn)
        print_session_stats(stats)
    finally:
        conn.close()
        console.print("  [dim]Database connection closed. Goodbye.[/dim]\n")


if __name__ == "__main__":
    main()
