"""
Display Layer for the Smart Money Tracker.
Rich terminal output for wallet analysis, rankings, and alerts.
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


def print_banner():
    banner = Text()
    banner.append("╔══════════════════════════════════════════════════════════╗\n", style="bold magenta")
    banner.append("║  ", style="bold magenta")
    banner.append("POLYMARKET SMART MONEY TRACKER", style="bold white")
    banner.append("                     ║\n", style="bold magenta")
    banner.append("║  ", style="bold magenta")
    banner.append("Insider Detection & Copy-Trade Alerts", style="dim white")
    banner.append("              ║\n", style="bold magenta")
    banner.append("╚══════════════════════════════════════════════════════════╝", style="bold magenta")
    console.print(banner)
    console.print()


def print_scan_progress(step: str, detail: str = ""):
    console.print(f"  [dim]{step}[/dim] {detail}")


def print_wallet_report(report: dict, rank: int = 0):
    """Print a single wallet analysis."""
    score = report["smart_score"]
    if score >= 0.80:
        border = "bright_green"
    elif score >= 0.60:
        border = "yellow"
    else:
        border = "dim"

    flags_str = "  ".join(report.get("flags", [])) or "[dim]none[/dim]"

    lines = []
    rank_str = f"#{rank} " if rank else ""
    name = report.get("username") or report["wallet"][:12] + "..."
    lines.append(f"[bold white]{rank_str}{name}[/bold white]")
    lines.append(f"  Wallet: [dim]{report['wallet']}[/dim]")
    lines.append("")
    lines.append(f"  [bold]SMART SCORE: {score:.2f}[/bold]  │  Flags: {flags_str}")
    lines.append("")
    lines.append(f"  ┌─ Scores ─────────────────────────────────────┐")
    lines.append(f"  │  Early Entry:    {_bar(report['early_entry_score'])}  {report['early_entry_score']:.2f}  │")
    lines.append(f"  │  Win Rate:       {_bar(report['win_rate_score'])}  {report['win_rate_score']:.2f}  │")
    lines.append(f"  │  Conviction:     {_bar(report['conviction_score'])}  {report['conviction_score']:.2f}  │")
    lines.append(f"  │  Consistency:    {_bar(report['consistency_score'])}  {report['consistency_score']:.2f}  │")
    lines.append(f"  └──────────────────────────────────────────────┘")
    lines.append("")
    lines.append(f"  Total PnL:     [bold green]${report['total_pnl']:,.2f}[/bold green]")
    lines.append(f"  Win Rate:      {report['win_rate']:.1%} ({report['wins']}W / {report['losses']}L across {report['resolved_markets']} markets)")
    lines.append(f"  Avg Entry (wins): {report['avg_entry_price_on_wins']:.2f}  │  Max Win: ${report.get('max_single_win', 0):,.2f}")
    lines.append(f"  Markets Traded:   {report['markets_traded']}  │  Avg Size: ${report['avg_position_size']:,.0f}")

    # Active positions
    active = report.get("active_positions", [])
    if active:
        lines.append("")
        lines.append("  [bold]Current Open Positions:[/bold]")
        for pos in active[:5]:
            side_color = "green" if pos["outcome"] == "Yes" else "red"
            lines.append(
                f"    [{side_color}]{pos['outcome']}[/{side_color}] {pos['title'][:60]}"
                f"  │  entry: {pos['avg_price']:.2f}  now: {pos['current_price']:.2f}"
                f"  │  ${pos['current_value']:,.0f}"
            )

    content = "\n".join(lines)
    panel = Panel(content, border_style=border, box=box.ROUNDED, padding=(1, 2))
    console.print(panel)


def print_rankings_table(wallets: list[dict]):
    """Print a compact rankings table."""
    table = Table(
        title="🏆 Smart Money Rankings",
        box=box.ROUNDED,
        border_style="magenta",
        show_lines=True,
        padding=(0, 1),
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("Trader", style="bold", max_width=20)
    table.add_column("Score", justify="center", width=7)
    table.add_column("PnL", justify="right", width=12)
    table.add_column("Win%", justify="center", width=7)
    table.add_column("Markets", justify="center", width=8)
    table.add_column("Avg Entry", justify="center", width=9)
    table.add_column("Flags", max_width=35)

    for i, w in enumerate(wallets, 1):
        score = w["smart_score"]
        if score >= 0.80:
            score_style = "bold bright_green"
        elif score >= 0.60:
            score_style = "bold yellow"
        else:
            score_style = "dim"

        name = w.get("username") or (w["wallet"][:10] + "...")
        flags = " ".join(w.get("flags", []))[:35]

        table.add_row(
            str(i),
            name,
            f"[{score_style}]{score:.2f}[/{score_style}]",
            f"[green]${w['total_pnl']:,.0f}[/green]",
            f"{w['win_rate']:.0%}",
            str(w.get("resolved_markets", 0)),
            f"{w.get('avg_entry_price_on_wins', 0):.2f}",
            flags,
        )

    console.print(table)


def print_alert(alert: dict):
    """Print a real-time trade alert."""
    side = alert.get("trade_side", "")
    side_color = "green" if side == "BUY" else "red"
    name = alert.get("username") or alert.get("wallet", "")[:12]

    console.print(
        f"  🚨 [bold {side_color}]{side}[/bold {side_color}] alert from "
        f"[bold]{name}[/bold]: "
        f"{alert.get('outcome', '')} on [italic]{alert.get('market_title', '')[:50]}[/italic]  │  "
        f"size: ${alert.get('trade_size', 0):,.2f}  │  "
        f"price: {alert.get('trade_price', 0):.2f}"
    )


def print_monitor_status(wallet_count: int, interval: int):
    console.print(
        f"\n  [dim]Monitoring {wallet_count} wallets every {interval}s... (Ctrl+C to stop)[/dim]\n"
    )


def _bar(value: float, width: int = 10) -> str:
    """Simple ASCII progress bar."""
    filled = int(value * width)
    empty = width - filled
    return f"[green]{'█' * filled}[/green][dim]{'░' * empty}[/dim]"
