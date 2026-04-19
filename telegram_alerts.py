"""
Telegram Alert Module.
Sends real-time notifications when monitored wallets make trades.

Setup:
1. Message @BotFather on Telegram
2. Send /newbot, follow prompts, get your bot token
3. Message your new bot, then visit:
   https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates
   to find your chat_id
4. Put both in tracker_config.py
"""

import requests
import tracker_config as cfg


def send_telegram(message: str) -> bool:
    """Send a message via Telegram bot. Returns True on success."""
    token = cfg.TELEGRAM_BOT_TOKEN
    chat_id = cfg.TELEGRAM_CHAT_ID

    if not token or not chat_id:
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        resp = requests.post(url, json=payload, timeout=10)
        return resp.status_code == 200
    except requests.exceptions.RequestException:
        return False


def format_trade_alert(alert: dict) -> str:
    """Format a trade alert for Telegram."""
    side = alert.get("trade_side", "")
    side_emoji = "🟢" if side == "BUY" else "🔴"
    name = alert.get("username") or alert.get("wallet", "")[:16]
    price = alert.get("trade_price", 0)
    size = alert.get("trade_size", 0)
    title = alert.get("market_title", "")[:80]
    outcome = alert.get("outcome", "")
    alert_type = alert.get("alert_type", "")

    # Extra warning for low-prob bets
    header = "⚠️ <b>SMART MONEY ALERT</b>" if "LOW_PROB" not in alert_type else "🚨 <b>LOW-PROB BET ALERT</b>"

    msg = (
        f"{header}\n"
        f"\n"
        f"{side_emoji} <b>{side}</b> by <b>{name}</b>\n"
        f"Market: <i>{title}</i>\n"
        f"Outcome: {outcome}\n"
        f"Price: {price:.2f}  |  Size: ${size:,.2f}\n"
    )

    if price < 0.15:
        msg += f"\n⚡ Entry below 15% — potential insider signal"

    wallet = alert.get("wallet", "")
    if wallet:
        msg += f"\n\n<a href='https://polymarket.com/profile/{wallet}'>View Profile</a>"

    return msg


def format_scan_summary(stats: dict) -> str:
    """Format a scan completion summary for Telegram."""
    msg = (
        f"📊 <b>Scan Complete</b>\n"
        f"\n"
        f"Wallets analyzed: {stats.get('total_wallets', 0)}\n"
        f"Smart money found: {stats.get('smart_money', 0)}\n"
        f"Insider flags: {stats.get('insider_flags', 0)}\n"
        f"Now monitoring: {stats.get('monitored', 0)} wallets\n"
    )
    return msg


def format_insider_flag(insider: dict) -> str:
    """Format an insider detection flag for Telegram."""
    wallet = insider.get("wallet", "")[:16]
    score = insider.get("insider_score", 0)
    risk = insider.get("risk_level", "LOW")
    flags = insider.get("insider_flags", [])
    lpw = insider.get("low_prob_wins", 0)
    profit = insider.get("low_prob_total_profit", 0)

    risk_emoji = {"CRITICAL": "🚨🚨", "HIGH": "🚨", "MODERATE": "⚠️", "LOW": "ℹ️"}.get(risk, "")

    msg = (
        f"{risk_emoji} <b>INSIDER RISK: {risk}</b>\n"
        f"\n"
        f"Wallet: <code>{wallet}...</code>\n"
        f"Insider Score: {score:.3f}\n"
        f"Low-prob wins: {lpw}  |  Profit: ${profit:,.0f}\n"
    )

    if flags:
        msg += "\nFlags:\n"
        for f in flags[:5]:
            msg += f"  • {f}\n"

    details = insider.get("low_prob_win_details", [])
    if details:
        msg += "\nTop wins:\n"
        for d in details[:3]:
            msg += f"  🎯 {d['title'][:40]} @ {d['entry_price']:.2f} → ${d['pnl']:,.0f}\n"

    if wallet:
        full_wallet = insider.get("wallet", "")
        msg += f"\n<a href='https://polymarket.com/profile/{full_wallet}'>View Profile</a>"

    return msg


def test_telegram():
    """Send a test message to verify setup."""
    success = send_telegram("✅ Polymarket Smart Money Tracker connected successfully!")
    if success:
        print("  ✅ Telegram test message sent!")
    else:
        print("  ❌ Telegram failed. Check your TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in tracker_config.py")
    return success
