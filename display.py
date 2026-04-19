"""
Display Layer: Rich terminal output for the arbitrage scanner.
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


def print_banner():
    banner = Text()
    banner.append("╔══════════════════════════════════════════════════════════╗\n", style="bold cyan")
    banner.append("║  ", style="bold cyan")
    banner.append("CROSS-MARKET ARBITRAGE SIMULATOR", style="bold white")
    banner.append("                   ║\n", style="bold cyan")
    banner.append("║  ", style="bold cyan")
    banner.append("Kalshi ↔ Polymarket  │  SIMULATION ONLY", style="dim white")
    banner.append("             ║\n", style="bold cyan")
    banner.append("╚══════════════════════════════════════════════════════════╝", style="bold cyan")
    console.print(banner)
    console.print()


def print_scan_header(cycle: int):
    console.rule(f"[bold yellow]Scan Cycle #{cycle}[/bold yellow]", style="yellow")


def print_fetch_status(platform: str, count: int):
    icon = "🟢" if count > 0 else "🔴"
    console.print(f"  {icon} {platform}: {count} active markets fetched")


def print_match_summary(matches: int, total_k: int, total_p: int):
    console.print(f"  🔗 Matched [bold]{matches}[/bold] event pairs across {total_k} Kalshi × {total_p} Polymarket markets")


def print_opportunity(opp: dict):
    """Print a single arbitrage signal in the spec format."""
    status = opp.get("status", "")
    is_valid = "VALID" in status

    # Color scheme based on status
    if "VALID" in status:
        border_style = "green"
        status_style = "bold green"
    elif "MARGINAL" in status:
        border_style = "yellow"
        status_style = "bold yellow"
    else:
        border_style = "red"
        status_style = "bold red"

    lines = []
    lines.append(f"[bold white]EVENT:[/bold white] {opp.get('kalshi_title', 'N/A')}")
    lines.append(f"  Kalshi:     {opp.get('leg_1_side', '')} @ {opp.get('leg_1_price', 0):.4f}  (market: {opp.get('kalshi_market', '')})")
    lines.append(f"  Polymarket: {opp.get('leg_2_side', '')} @ {opp.get('leg_2_price', 0):.4f}  (market: {opp.get('polymarket_market', '')[:20]}...)")
    lines.append("")
    lines.append(f"[bold]STRATEGY:[/bold] {opp.get('strategy', 'N/A')}")
    lines.append(f"  Total Cost:          {opp.get('total_cost', 0):.4f}")
    lines.append(f"  Theoretical Profit:  {opp.get('theoretical_profit', 0):.4f}")
    lines.append(f"  Fees:                {opp.get('fees', 0):.4f}")
    lines.append(f"  Slippage:            {opp.get('slippage', 0):.4f}")
    lines.append(f"  [bold]Net Expected Profit:  {opp.get('net_profit', 0):.4f}[/bold]")
    lines.append("")
    lines.append(f"  STATUS:     [{status_style}]{status}[/{status_style}]")
    lines.append(f"  EDGE:       {opp.get('edge_label', 'N/A')}")
    lines.append(f"  LIQUIDITY:  K=${opp.get('kalshi_liquidity', 0):.0f}  P=${opp.get('polymarket_liquidity', 0):.0f}  {'✅' if opp.get('liquidity_ok') else '⚠️'}")
    lines.append(f"  CONFIDENCE: {opp.get('confidence', 0):.2f}")

    # Simulation results if present
    if opp.get("simulated"):
        lines.append("")
        lines.append("[bold dim]─── Simulation ───[/bold dim]")
        survived = opp.get("sim_survived", False)
        surv_icon = "✅" if survived else "❌"
        lines.append(f"  Sim Fill Price L1:   {opp.get('sim_leg_1_fill_price', 0):.4f}")
        lines.append(f"  Sim Fill Price L2:   {opp.get('sim_leg_2_fill_price', 0):.4f}")
        lines.append(f"  Sim Fill Fraction:   {opp.get('sim_fill_fraction', 0):.1%}")
        lines.append(f"  Sim Delay:           {opp.get('sim_delay_seconds', 0):.1f}s")
        lines.append(f"  Sim Net Profit:      {opp.get('sim_net_profit', 0):.4f}")
        lines.append(f"  [bold]Sim P&L (${100} notional): ${opp.get('sim_pnl_usd', 0):.2f}[/bold]")
        lines.append(f"  Survived Friction:   {surv_icon}")

    content = "\n".join(lines)
    panel = Panel(content, border_style=border_style, box=box.ROUNDED, padding=(1, 2))
    console.print(panel)


def print_no_opportunities():
    console.print("  [dim]No arbitrage opportunities detected this cycle.[/dim]")


def print_cycle_summary(scan_data: dict):
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("Metric", style="dim")
    table.add_column("Value", style="bold")

    table.add_row("Matches", str(scan_data.get("matches_found", 0)))
    table.add_row("Opportunities", str(scan_data.get("opportunities_found", 0)))
    table.add_row("Valid", str(scan_data.get("valid_opportunities", 0)))
    table.add_row("Scan Time", f"{scan_data.get('scan_duration_seconds', 0):.1f}s")

    console.print(table)


def print_session_stats(stats: dict):
    console.print()
    console.rule("[bold cyan]Session Statistics[/bold cyan]", style="cyan")

    table = Table(box=box.ROUNDED, border_style="cyan", padding=(0, 2))
    table.add_column("Metric", style="bold white")
    table.add_column("Value", style="bold yellow", justify="right")

    table.add_row("Total Scans", str(stats.get("total_scans", 0)))
    table.add_row("Total Signals Logged", str(stats.get("total_signals", 0)))
    table.add_row("Opportunities Found", str(stats.get("total_opportunities", 0)))
    table.add_row("Valid Opportunities", str(stats.get("valid_opportunities", 0)))
    table.add_row("Avg Net Profit", f"{stats.get('avg_net_profit', 0):.4f}")
    table.add_row("Simulated Trades", str(stats.get("total_simulated", 0)))
    table.add_row("Survived Friction", str(stats.get("survived_simulation", 0)))
    table.add_row("Sim Survival Rate", f"{stats.get('sim_survival_rate', 0):.0%}")
    table.add_row("Total Sim P&L", f"${stats.get('total_sim_pnl_usd', 0):.2f}")

    console.print(table)


def print_error(msg: str):
    console.print(f"  [bold red]ERROR:[/bold red] {msg}")


def print_waiting(seconds: int):
    console.print(f"\n  [dim]Next scan in {seconds}s... (Ctrl+C to stop)[/dim]\n")
