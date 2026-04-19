"""
Storage Layer: SQLite database for logging all signals and simulation results.
"""

import sqlite3
import json
from datetime import datetime, timezone
import config


def init_db(db_path: str = None) -> sqlite3.Connection:
    """Initialize the database and create tables if they don't exist."""
    path = db_path or config.DB_PATH
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            kalshi_event TEXT,
            kalshi_market TEXT,
            kalshi_title TEXT,
            polymarket_event TEXT,
            polymarket_market TEXT,
            polymarket_title TEXT,
            confidence REAL,
            strategy TEXT,
            leg_1_platform TEXT,
            leg_1_side TEXT,
            leg_1_price REAL,
            leg_2_platform TEXT,
            leg_2_side TEXT,
            leg_2_price REAL,
            total_cost REAL,
            theoretical_profit REAL,
            fees REAL,
            slippage REAL,
            net_profit REAL,
            kalshi_liquidity REAL,
            polymarket_liquidity REAL,
            liquidity_ok INTEGER,
            status TEXT,
            edge_label TEXT,
            is_opportunity INTEGER,
            simulated INTEGER DEFAULT 0,
            sim_delay_seconds REAL,
            sim_leg_1_fill_price REAL,
            sim_leg_2_fill_price REAL,
            sim_fill_fraction REAL,
            sim_total_cost REAL,
            sim_net_profit REAL,
            sim_pnl_usd REAL,
            sim_survived INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scan_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            kalshi_markets_fetched INTEGER,
            polymarket_markets_fetched INTEGER,
            matches_found INTEGER,
            opportunities_found INTEGER,
            valid_opportunities INTEGER,
            scan_duration_seconds REAL
        )
    """)
    conn.commit()
    return conn


def log_signal(conn: sqlite3.Connection, signal: dict):
    """Insert a signal record into the database."""
    conn.execute("""
        INSERT INTO signals (
            timestamp, kalshi_event, kalshi_market, kalshi_title,
            polymarket_event, polymarket_market, polymarket_title,
            confidence, strategy,
            leg_1_platform, leg_1_side, leg_1_price,
            leg_2_platform, leg_2_side, leg_2_price,
            total_cost, theoretical_profit, fees, slippage, net_profit,
            kalshi_liquidity, polymarket_liquidity, liquidity_ok,
            status, edge_label, is_opportunity,
            simulated, sim_delay_seconds,
            sim_leg_1_fill_price, sim_leg_2_fill_price,
            sim_fill_fraction, sim_total_cost, sim_net_profit,
            sim_pnl_usd, sim_survived
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
    """, (
        signal.get("timestamp"),
        signal.get("kalshi_event"),
        signal.get("kalshi_market"),
        signal.get("kalshi_title"),
        signal.get("polymarket_event"),
        signal.get("polymarket_market"),
        signal.get("polymarket_title"),
        signal.get("confidence"),
        signal.get("strategy"),
        signal.get("leg_1_platform"),
        signal.get("leg_1_side"),
        signal.get("leg_1_price"),
        signal.get("leg_2_platform"),
        signal.get("leg_2_side"),
        signal.get("leg_2_price"),
        signal.get("total_cost"),
        signal.get("theoretical_profit"),
        signal.get("fees"),
        signal.get("slippage"),
        signal.get("net_profit"),
        signal.get("kalshi_liquidity"),
        signal.get("polymarket_liquidity"),
        1 if signal.get("liquidity_ok") else 0,
        signal.get("status"),
        signal.get("edge_label"),
        1 if signal.get("is_opportunity") else 0,
        1 if signal.get("simulated") else 0,
        signal.get("sim_delay_seconds"),
        signal.get("sim_leg_1_fill_price"),
        signal.get("sim_leg_2_fill_price"),
        signal.get("sim_fill_fraction"),
        signal.get("sim_total_cost"),
        signal.get("sim_net_profit"),
        signal.get("sim_pnl_usd"),
        1 if signal.get("sim_survived") else 0,
    ))
    conn.commit()


def log_scan(conn: sqlite3.Connection, scan_data: dict):
    """Log a scan cycle summary."""
    conn.execute("""
        INSERT INTO scan_log (
            timestamp, kalshi_markets_fetched, polymarket_markets_fetched,
            matches_found, opportunities_found, valid_opportunities,
            scan_duration_seconds
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        scan_data.get("timestamp"),
        scan_data.get("kalshi_markets_fetched"),
        scan_data.get("polymarket_markets_fetched"),
        scan_data.get("matches_found"),
        scan_data.get("opportunities_found"),
        scan_data.get("valid_opportunities"),
        scan_data.get("scan_duration_seconds"),
    ))
    conn.commit()


def get_summary_stats(conn: sqlite3.Connection) -> dict:
    """Get aggregate stats from the database."""
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM signals")
    total_signals = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM signals WHERE is_opportunity = 1")
    total_opportunities = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM signals WHERE status LIKE 'VALID%'")
    valid_opportunities = cur.fetchone()[0]

    cur.execute("SELECT AVG(net_profit) FROM signals WHERE is_opportunity = 1")
    avg_net_profit = cur.fetchone()[0] or 0

    cur.execute("SELECT COUNT(*) FROM signals WHERE simulated = 1 AND sim_survived = 1")
    survived_sim = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM signals WHERE simulated = 1")
    total_simulated = cur.fetchone()[0]

    cur.execute("SELECT SUM(sim_pnl_usd) FROM signals WHERE simulated = 1 AND sim_survived = 1")
    total_sim_pnl = cur.fetchone()[0] or 0

    cur.execute("SELECT COUNT(*) FROM scan_log")
    total_scans = cur.fetchone()[0]

    return {
        "total_signals": total_signals,
        "total_opportunities": total_opportunities,
        "valid_opportunities": valid_opportunities,
        "avg_net_profit": round(avg_net_profit, 4),
        "total_simulated": total_simulated,
        "survived_simulation": survived_sim,
        "sim_survival_rate": round(survived_sim / total_simulated, 2) if total_simulated else 0,
        "total_sim_pnl_usd": round(total_sim_pnl, 2),
        "total_scans": total_scans,
    }
