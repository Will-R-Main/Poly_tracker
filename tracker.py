#!/usr/bin/env python3
"""
Polymarket Smart Money Tracker
==============================
Identifies potential insider/smart-money wallets on Polymarket
and monitors their trades in real time.

Usage:
    python3 tracker.py scan              # Scan leaderboard, score wallets, build rankings
    python3 tracker.py scan --full       # Include withdrawal/activity analysis (slower)
    python3 tracker.py rankings          # Show current rankings from database
    python3 tracker.py analyze WALLET    # Deep-dive a single wallet
    python3 tracker.py monitor           # Real-time alerts on flagged wallets' new trades
    python3 tracker.py alerts            # Show recent alerts from database
    python3 tracker.py insiders          # Show wallets ranked by insider score
    python3 tracker.py watchlist         # Scan & monitor wallets from watchlist.txt
    python3 tracker.py test-telegram     # Test your Telegram bot connection
"""

import sys
import os
import time
import argparse
from datetime import datetime, timezone

import tracker_config as cfg
from tracker_data import (
    fetch_leaderboard,
    fetch_positions,
    fetch_trades,
    fetch_activity,
    fetch_latest_trades,
)
from tracker_scorer import analyze_wallet, rank_wallets
from insider_detector import analyze_insider_signals
from telegram_alerts import send_telegram, format_trade_alert, format_insider_flag, format_scan_summary, test_telegram
from tracker_storage import (
    init_db,
    save_wallet_score,
    add_monitored_wallet,
    get_monitored_wallets,
    update_last_trade_timestamp,
    log_alert,
    get_top_wallets,
    get_recent_alerts,
)
from tracker_display import (
    console,
    print_banner,
    print_scan_progress,
    print_wallet_report,
    print_rankings_table,
    print_alert,
    print_monitor_status,
)


def _print_insider_report(report: dict, rank: int = 0):
    """Print an insider analysis report for a wallet."""
    from rich.panel import Panel
    from rich import box

    score = report.get("insider_score", 0)
    risk = report.get("risk_level", "LOW")

    if risk == "CRITICAL":
        border = "bright_red"
    elif risk == "HIGH":
        border = "red"
    elif risk == "MODERATE":
        border = "yellow"
    else:
        border = "dim"

    flags_str = "  ".join(report.get("insider_flags", [])) or "[dim]none[/dim]"

    lines = []
    rank_str = f"#{rank} " if rank else ""
    lines.append(f"[bold white]{rank_str}Wallet: {report['wallet'][:20]}...[/bold white]")
    lines.append(f"  Insider Score: [bold]{score:.3f}[/bold]  │  Risk: [bold {border}]{risk}[/bold {border}]")
    lines.append(f"  Flags: {flags_str}")
    lines.append("")
    lines.append(f"  [bold]Signal Breakdown:[/bold]")

    age = report.get("wallet_age_days")
    age_str = f"{age:.0f} days" if age else "unknown"
    age_flag = "🚩" if report.get("wallet_age_flag") else "  "
    d2w = report.get("days_to_first_big_win")
    d2w_str = f"{d2w:.0f} days" if d2w is not None else "N/A"
    lines.append(f"  {age_flag} Wallet Age: {age_str}  │  Days to 1st Win: {d2w_str}")

    lpw = report.get("low_prob_wins", 0)
    vlpw = report.get("very_low_prob_wins", 0)
    lp_profit = report.get("low_prob_total_profit", 0)
    avg_entry = report.get("avg_entry_on_low_prob_wins", 0)
    lp_flag = "🚩" if lpw >= 2 else "  "
    lines.append(f"  {lp_flag} Low-Prob Wins (<15%): {lpw}  │  Very Low (<8%): {vlpw}")
    lines.append(f"     Profit from low-prob: ${lp_profit:,.2f}  │  Avg Entry: {avg_entry:.4f}")

    ue = report.get("unique_low_prob_events", 0)
    if isinstance(ue, set):
        ue = len(ue)
    repeat_flag = "🚩" if report.get("repeat_hit_flag") else "  "
    lines.append(f"  {repeat_flag} Unique Low-Prob Events: {ue}  │  Repeat Hitter: {'YES' if report.get('repeat_hit_flag') else 'NO'}")

    sus = len(report.get("suspicious_large_trades", []))
    vol_flag = "🚩" if sus > 0 else "  "
    lines.append(f"  {vol_flag} Suspicious Large Trades: {sus}  │  Volume Spikes: {report.get('volume_spike_count', 0)}")

    wd_flag = "🚩" if report.get("quick_withdrawal_flag") else "  "
    lines.append(f"  {wd_flag} Quick Withdrawals: {'YES' if report.get('quick_withdrawal_flag') else 'NO'}  │  Redeemed: ${report.get('total_redeemed', 0):,.0f}")

    imp = report.get("impossible_win_score", 0)
    lines.append(f"     Impossible Win Score: {imp:.3f}")

    details = report.get("low_prob_win_details", [])
    if details:
        lines.append("")
        lines.append(f"  [bold]Top Low-Probability Wins:[/bold]")
        for d in details[:5]:
            lines.append(
                f"    🎯 {d['title'][:55]}  │  entry: {d['entry_price']:.2f}  │  PnL: [green]${d['pnl']:,.2f}[/green]"
            )

    sus_trades = report.get("suspicious_large_trades", [])
    if sus_trades:
        lines.append("")
        lines.append(f"  [bold]Suspicious Large Trades:[/bold]")
        for s in sus_trades[:3]:
            lines.append(
                f"    📊 {s.get('side', '')} ${s['size_usd']:,.0f} @ {s['price']:.2f}"
                f"  ({s['vs_avg']}x avg)  │  {s.get('title', '')[:40]}"
            )

    content = "\n".join(lines)
    panel = Panel(content, border_style=border, box=box.ROUNDED, padding=(1, 2))
    console.print(panel)


def cmd_scan(conn, full: bool = False):
    """Scan the Polymarket leaderboard, analyze each wallet, rank them."""
    print_banner()
    console.print("[bold]Scanning Polymarket leaderboard for smart money...[/bold]\n")

    all_wallets = {}
    for period in cfg.LEADERBOARD_PERIODS:
        print_scan_progress(f"Fetching leaderboard ({period})...")
        entries = fetch_leaderboard(period=period, limit=cfg.LEADERBOARD_LIMIT)
        print_scan_progress(f"  → {len(entries)} traders found")
        for entry in entries:
            wallet = entry.get("proxyWallet", "")
            if wallet and wallet not in all_wallets:
                all_wallets[wallet] = entry

    console.print(f"\n  [bold]{len(all_wallets)}[/bold] unique wallets to analyze\n")

    reports = []
    insider_reports = []

    for i, (wallet, lb_entry) in enumerate(all_wallets.items(), 1):
        name = lb_entry.get("userName") or wallet[:12]
        print_scan_progress(f"[{i}/{len(all_wallets)}] Analyzing {name}...")

        closed = fetch_positions(wallet, closed=True)
        open_pos = fetch_positions(wallet, closed=False)
        trades = fetch_trades(wallet, limit=200)

        activity = []
        if full:
            activity = fetch_activity(wallet)

        print_scan_progress(f"  → {len(closed)} closed, {len(open_pos)} open, {len(trades)} trades")

        # Smart money score
        report = analyze_wallet(
            wallet=wallet,
            closed_positions=closed,
            open_positions=open_pos,
            trades=trades,
            leaderboard_entry=lb_entry,
        )

        # Insider detection
        insider = analyze_insider_signals(
            wallet=wallet,
            closed_positions=closed,
            open_positions=open_pos,
            trades=trades,
            activity=activity if activity else None,
        )

        # Merge insider data into main report
        report["insider_score"] = insider["insider_score"]
        report["insider_flags"] = insider["insider_flags"]
        report["risk_level"] = insider["risk_level"]
        report["low_prob_wins"] = insider["low_prob_wins"]
        report["impossible_win_score"] = insider["impossible_win_score"]

        reports.append(report)
        insider_reports.append(insider)
        save_wallet_score(conn, report)
        time.sleep(0.5)

    # Smart money rankings
    ranked = rank_wallets(reports)
    console.print(f"\n  [bold green]{len(ranked)}[/bold green] wallets passed smart money filters\n")

    if ranked:
        print_rankings_table(ranked[:cfg.TOP_N_DISPLAY])
        console.print("\n[bold]Top Smart Money Candidates:[/bold]\n")
        for i, report in enumerate(ranked[:5], 1):
            print_wallet_report(report, rank=i)

        for report in ranked[:cfg.MAX_MONITORED_WALLETS]:
            if report["smart_score"] >= cfg.MIN_SMART_SCORE:
                add_monitored_wallet(conn, report["wallet"], report.get("username", ""), report["smart_score"])

    # Insider risk flags
    flagged = [r for r in insider_reports if r["insider_score"] > 0.2]
    flagged.sort(key=lambda r: r["insider_score"], reverse=True)

    if flagged:
        console.print(f"\n[bold red]⚠️  Insider Risk Flags ({len(flagged)} wallets):[/bold red]\n")
        for i, insider in enumerate(flagged[:10], 1):
            _print_insider_report(insider, rank=i)
        for insider in flagged:
            if insider["insider_score"] >= 0.4:
                add_monitored_wallet(conn, insider["wallet"], "", insider["insider_score"])
    else:
        console.print("\n  [dim]No significant insider risk flags this scan.[/dim]")

    monitored = get_monitored_wallets(conn)
    console.print(f"\n  [bold]{len(monitored)}[/bold] wallets now being monitored.")
    console.print("  Run [bold]python3 tracker.py monitor[/bold] for live alerts.\n")


def cmd_rankings(conn):
    print_banner()
    wallets = get_top_wallets(conn, limit=cfg.TOP_N_DISPLAY)
    if wallets:
        print_rankings_table(wallets)
    else:
        console.print("  [dim]No wallet data yet. Run 'python3 tracker.py scan' first.[/dim]")


def cmd_analyze(conn, wallet: str):
    """Full deep-dive on a single wallet."""
    print_banner()
    console.print(f"[bold]Deep-dive analysis: {wallet}[/bold]\n")

    print_scan_progress("Fetching closed positions...")
    closed = fetch_positions(wallet, closed=True)
    print_scan_progress(f"  → {len(closed)} closed positions")

    print_scan_progress("Fetching open positions...")
    open_pos = fetch_positions(wallet, closed=False)
    print_scan_progress(f"  → {len(open_pos)} open positions")

    print_scan_progress("Fetching trade history...")
    trades = fetch_trades(wallet, limit=500)
    print_scan_progress(f"  → {len(trades)} trades")

    print_scan_progress("Fetching activity (redemptions, withdrawals)...")
    activity = fetch_activity(wallet)
    print_scan_progress(f"  → {len(activity)} activity records")

    report = analyze_wallet(wallet=wallet, closed_positions=closed, open_positions=open_pos, trades=trades)
    save_wallet_score(conn, report)
    console.print()
    print_wallet_report(report)

    console.print("\n[bold red]Insider Detection Analysis:[/bold red]\n")
    insider = analyze_insider_signals(
        wallet=wallet, closed_positions=closed, open_positions=open_pos,
        trades=trades, activity=activity,
    )
    _print_insider_report(insider)


def cmd_insiders(conn):
    print_banner()
    wallets = get_top_wallets(conn, limit=50)
    if not wallets:
        console.print("  [dim]No data. Run 'python3 tracker.py scan' first.[/dim]")
        return

    console.print("[bold red]Wallets with Insider Risk Flags:[/bold red]\n")
    flagged = [w for w in wallets if w.get("flags") and
               any(f for f in w.get("flags", []) if any(k in f for k in ["INSIDER", "LOW_PROB", "EARLY", "IMPLAUSIBLE", "REPEAT"]))]
    if flagged:
        for w in flagged:
            flags = " ".join(w.get("flags", []))
            name = w.get("username") or w["wallet"][:12]
            console.print(f"  {name:20s}  │  PnL: [green]${w['total_pnl']:>10,.0f}[/green]  │  Win: {w['win_rate']:.0%}  │  {flags}")
    else:
        console.print("  [dim]No insider flags found yet.[/dim]")


def cmd_monitor(conn):
    print_banner()
    monitored = get_monitored_wallets(conn)
    if not monitored:
        console.print("  [dim]No wallets to monitor. Run 'python3 tracker.py scan' first.[/dim]")
        return

    console.print(f"  [bold]Monitoring {len(monitored)} wallets for new trades...[/bold]\n")
    for w in monitored[:10]:
        name = w.get("username") or w["wallet"][:12]
        console.print(f"    👁  {name}  (score: {w['smart_score']:.2f})")
    if len(monitored) > 10:
        console.print(f"    ... and {len(monitored) - 10} more")

    print_monitor_status(len(monitored), cfg.MONITOR_POLL_INTERVAL)

    try:
        while True:
            for w in monitored:
                wallet = w["wallet"]
                last_ts = w.get("last_trade_timestamp", 0) or 0
                new_trades = fetch_latest_trades(wallet, since_timestamp=last_ts)

                for trade in new_trades:
                    ts = int(trade.get("timestamp", 0))
                    size = float(trade.get("size", 0) or 0)
                    price = float(trade.get("price", 0) or 0)
                    usd_value = size * price
                    if usd_value < cfg.ALERT_MIN_TRADE_SIZE_USD:
                        continue

                    alert_type = "SMART_MONEY_TRADE"
                    if price < 0.15:
                        alert_type = "🚨 LOW_PROB_BET"

                    alert = {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "wallet": wallet,
                        "username": w.get("username", ""),
                        "trade_side": trade.get("side", ""),
                        "trade_size": usd_value,
                        "trade_price": price,
                        "market_title": trade.get("title", ""),
                        "market_slug": trade.get("slug", ""),
                        "outcome": trade.get("outcome", ""),
                        "alert_type": alert_type,
                    }

                    # Always log to terminal and DB
                    print_alert(alert)
                    log_alert(conn, alert)

                    # TELEGRAM: only send if this is actually actionable
                    # Must pass: category filter + BUY + high-signal condition
                    should_telegram = False
                    reasons = []

                    # Check if this market is in our target categories
                    from market_filter import is_trackable_market
                    market_check = is_trackable_market(
                        trade.get("title", ""),
                        trade.get("category", ""),
                    )

                    if not market_check["allowed"]:
                        # Skip Telegram for blocked categories (sports, etc.)
                        pass
                    else:
                        is_buy = trade.get("side", "") == "BUY"
                        is_low_prob = price < 0.20
                        is_very_low_prob = price < 0.08
                        is_large = usd_value >= cfg.TELEGRAM_MIN_TRADE_USD
                        is_high_score = w.get("smart_score", 0) >= cfg.TELEGRAM_MIN_SMART_SCORE
                        is_high_priority = market_check["priority"] in ("HIGH", "MEDIUM")

                        if is_buy and is_low_prob and is_large and is_high_priority:
                            should_telegram = True
                            reasons.append(f"low-prob entry ({price:.0%})")
                        if is_buy and is_very_low_prob and is_high_priority:
                            should_telegram = True
                            reasons.append(f"very low-prob entry ({price:.0%})")
                        if is_buy and is_large and is_high_score and is_high_priority:
                            should_telegram = True
                            reasons.append(f"high-score wallet ({w.get('smart_score', 0):.2f})")

                        if market_check["matched_keywords"]:
                            reasons.append(f"market: {market_check['priority'].lower()} priority")

                    if should_telegram:
                        alert["telegram_reasons"] = reasons
                        tg_msg = format_trade_alert(alert)
                        send_telegram(tg_msg)

                    if ts > last_ts:
                        last_ts = ts
                        w["last_trade_timestamp"] = ts
                        update_last_trade_timestamp(conn, wallet, ts)

                time.sleep(0.3)

            print_monitor_status(len(monitored), cfg.MONITOR_POLL_INTERVAL)
            time.sleep(cfg.MONITOR_POLL_INTERVAL)
    except KeyboardInterrupt:
        console.print("\n  [bold yellow]Monitoring stopped.[/bold yellow]\n")


def cmd_alerts(conn):
    print_banner()
    alerts = get_recent_alerts(conn, limit=30)
    if not alerts:
        console.print("  [dim]No alerts yet. Run 'python3 tracker.py monitor' to start collecting.[/dim]")
        return
    console.print(f"  [bold]Recent Alerts ({len(alerts)}):[/bold]\n")
    for a in alerts:
        print_alert(a)


def cmd_watchlist(conn):
    """Scan and monitor wallets from watchlist.txt."""
    print_banner()
    watchlist_path = cfg.WATCHLIST_FILE

    if not os.path.exists(watchlist_path):
        console.print(f"  [dim]No {watchlist_path} found. Create one with wallet addresses, one per line.[/dim]")
        return

    wallets = []
    with open(watchlist_path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            address = parts[0]
            label = parts[1] if len(parts) > 1 else ""
            if address.startswith("0x"):
                wallets.append((address, label))

    if not wallets:
        console.print(f"  [dim]No wallets in {watchlist_path}. Add addresses (one per line).[/dim]")
        return

    console.print(f"  [bold]Scanning {len(wallets)} wallets from watchlist...[/bold]\n")

    for i, (wallet, label) in enumerate(wallets, 1):
        name = label or wallet[:12]
        console.print(f"  [{i}/{len(wallets)}] Analyzing {name}...")

        closed = fetch_positions(wallet, closed=True)
        open_pos = fetch_positions(wallet, closed=False)
        trades = fetch_trades(wallet, limit=500)
        activity = fetch_activity(wallet)

        print_scan_progress(f"  → {len(closed)} closed, {len(open_pos)} open, {len(trades)} trades")

        # Smart money score
        report = analyze_wallet(
            wallet=wallet, closed_positions=closed,
            open_positions=open_pos, trades=trades,
        )
        if label:
            report["username"] = label
        save_wallet_score(conn, report)

        console.print()
        print_wallet_report(report)

        # Insider detection
        insider = analyze_insider_signals(
            wallet=wallet, closed_positions=closed,
            open_positions=open_pos, trades=trades, activity=activity,
        )
        _print_insider_report(insider)

        # Send Telegram if insider risk is elevated
        if insider["insider_score"] >= 0.3 and cfg.TELEGRAM_BOT_TOKEN:
            send_telegram(format_insider_flag(insider))

        # Add to monitoring
        add_monitored_wallet(conn, wallet, label, max(report["smart_score"], insider["insider_score"]))
        time.sleep(0.5)

    monitored = get_monitored_wallets(conn)
    console.print(f"\n  [bold]{len(monitored)}[/bold] wallets now being monitored.")
    console.print("  Run [bold]python3 tracker.py monitor[/bold] for live Telegram alerts.\n")


def main():
    parser = argparse.ArgumentParser(description="Polymarket Smart Money Tracker")
    subparsers = parser.add_subparsers(dest="command")

    scan_parser = subparsers.add_parser("scan", help="Scan leaderboard and score wallets")
    scan_parser.add_argument("--full", action="store_true", help="Include withdrawal analysis (slower)")

    subparsers.add_parser("rankings", help="Show current rankings")
    analyze_parser = subparsers.add_parser("analyze", help="Deep-dive a specific wallet")
    analyze_parser.add_argument("wallet", help="Wallet address (0x...)")
    subparsers.add_parser("monitor", help="Real-time trade alerts")
    subparsers.add_parser("alerts", help="Show recent alerts")
    subparsers.add_parser("insiders", help="Show insider risk rankings")
    subparsers.add_parser("watchlist", help="Scan & monitor wallets from watchlist.txt")
    subparsers.add_parser("test-telegram", help="Test Telegram bot connection")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    if args.command == "test-telegram":
        print_banner()
        test_telegram()
        return

    conn = init_db()
    try:
        if args.command == "scan":
            cmd_scan(conn, full=args.full)
        elif args.command == "rankings":
            cmd_rankings(conn)
        elif args.command == "analyze":
            cmd_analyze(conn, args.wallet)
        elif args.command == "monitor":
            cmd_monitor(conn)
        elif args.command == "alerts":
            cmd_alerts(conn)
        elif args.command == "insiders":
            cmd_insiders(conn)
        elif args.command == "watchlist":
            cmd_watchlist(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()