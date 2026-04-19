"""
Storage for the Smart Money Tracker.
SQLite database for wallet scores, monitored wallets, and alerts.
"""

import sqlite3
import json
from datetime import datetime, timezone
import tracker_config as cfg


def init_db(db_path: str = None) -> sqlite3.Connection:
    path = db_path or cfg.DB_PATH
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS wallet_scores (
            wallet TEXT PRIMARY KEY,
            username TEXT,
            smart_score REAL,
            early_entry_score REAL,
            win_rate_score REAL,
            conviction_score REAL,
            consistency_score REAL,
            total_pnl REAL,
            total_volume REAL,
            win_rate REAL,
            resolved_markets INTEGER,
            wins INTEGER,
            losses INTEGER,
            avg_entry_price_on_wins REAL,
            markets_traded INTEGER,
            avg_position_size REAL,
            max_single_win REAL,
            flags TEXT,
            last_scanned TEXT,
            active_positions TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS monitored_wallets (
            wallet TEXT PRIMARY KEY,
            username TEXT,
            smart_score REAL,
            added_at TEXT,
            last_trade_timestamp INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            wallet TEXT,
            username TEXT,
            trade_side TEXT,
            trade_size REAL,
            trade_price REAL,
            market_title TEXT,
            market_slug TEXT,
            outcome TEXT,
            alert_type TEXT
        )
    """)

    conn.commit()
    return conn


def save_wallet_score(conn: sqlite3.Connection, report: dict):
    conn.execute("""
        INSERT OR REPLACE INTO wallet_scores (
            wallet, username, smart_score,
            early_entry_score, win_rate_score, conviction_score, consistency_score,
            total_pnl, total_volume, win_rate,
            resolved_markets, wins, losses,
            avg_entry_price_on_wins, markets_traded, avg_position_size,
            max_single_win, flags, last_scanned, active_positions
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        report["wallet"],
        report.get("username", ""),
        report["smart_score"],
        report["early_entry_score"],
        report["win_rate_score"],
        report["conviction_score"],
        report["consistency_score"],
        report["total_pnl"],
        report["total_volume"],
        report["win_rate"],
        report["resolved_markets"],
        report["wins"],
        report["losses"],
        report["avg_entry_price_on_wins"],
        report["markets_traded"],
        report["avg_position_size"],
        report["max_single_win"],
        json.dumps(report.get("flags", [])),
        datetime.now(timezone.utc).isoformat(),
        json.dumps(report.get("active_positions", [])[:10]),
    ))
    conn.commit()


def add_monitored_wallet(conn: sqlite3.Connection, wallet: str, username: str, smart_score: float):
    conn.execute("""
        INSERT OR REPLACE INTO monitored_wallets (wallet, username, smart_score, added_at, is_active)
        VALUES (?, ?, ?, ?, 1)
    """, (wallet, username, smart_score, datetime.now(timezone.utc).isoformat()))
    conn.commit()


def get_monitored_wallets(conn: sqlite3.Connection) -> list[dict]:
    cur = conn.execute("SELECT wallet, username, smart_score, last_trade_timestamp FROM monitored_wallets WHERE is_active = 1")
    return [
        {"wallet": r[0], "username": r[1], "smart_score": r[2], "last_trade_timestamp": r[3]}
        for r in cur.fetchall()
    ]


def update_last_trade_timestamp(conn: sqlite3.Connection, wallet: str, timestamp: int):
    conn.execute("UPDATE monitored_wallets SET last_trade_timestamp = ? WHERE wallet = ?", (timestamp, wallet))
    conn.commit()


def log_alert(conn: sqlite3.Connection, alert: dict):
    conn.execute("""
        INSERT INTO alerts (timestamp, wallet, username, trade_side, trade_size, trade_price,
                           market_title, market_slug, outcome, alert_type)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        alert.get("timestamp"),
        alert.get("wallet"),
        alert.get("username"),
        alert.get("trade_side"),
        alert.get("trade_size"),
        alert.get("trade_price"),
        alert.get("market_title"),
        alert.get("market_slug"),
        alert.get("outcome"),
        alert.get("alert_type"),
    ))
    conn.commit()


def get_top_wallets(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    cur = conn.execute("""
        SELECT wallet, username, smart_score, total_pnl, win_rate, resolved_markets,
               avg_entry_price_on_wins, flags, active_positions
        FROM wallet_scores
        ORDER BY smart_score DESC
        LIMIT ?
    """, (limit,))
    return [
        {
            "wallet": r[0], "username": r[1], "smart_score": r[2],
            "total_pnl": r[3], "win_rate": r[4], "resolved_markets": r[5],
            "avg_entry_price_on_wins": r[6],
            "flags": json.loads(r[7]) if r[7] else [],
            "active_positions": json.loads(r[8]) if r[8] else [],
        }
        for r in cur.fetchall()
    ]


def get_recent_alerts(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    cur = conn.execute("""
        SELECT timestamp, wallet, username, trade_side, trade_size, trade_price,
               market_title, outcome, alert_type
        FROM alerts ORDER BY id DESC LIMIT ?
    """, (limit,))
    return [
        {
            "timestamp": r[0], "wallet": r[1], "username": r[2],
            "trade_side": r[3], "trade_size": r[4], "trade_price": r[5],
            "market_title": r[6], "outcome": r[7], "alert_type": r[8],
        }
        for r in cur.fetchall()
    ]
