# Cross-Market Arbitrage Simulator Bot

**Kalshi ↔ Polymarket | SIMULATION ONLY**

Scans for theoretical arbitrage opportunities between Kalshi and Polymarket prediction markets. No real trading — this bot answers the question:

> "If I had perfect execution, would arbitrage exist — and would it survive real-world constraints?"

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run a single scan
python main.py --once

# 3. Run continuous scanner
python main.py

# 4. View stats from past runs
python main.py --stats
```

## How It Works

Every scan cycle (default 10s):

1. **Fetch** — Pulls active markets from Kalshi (REST, no auth) and Polymarket (Gamma API, no auth)
2. **Normalize** — Converts both into a shared format with YES/NO prices on a 0–1 scale
3. **Match** — Fuzzy-matches event titles across platforms using `rapidfuzz` + date proximity
4. **Enrich** — Fetches real order book data for matched pairs to get true bid/ask
5. **Detect** — Checks if `YES_cost + NO_cost < 1.0` across platforms (two-leg hedge)
6. **Simulate** — Models execution with slippage, fees, delay, and partial fills
7. **Log** — Stores every signal to SQLite (`arbitrage_signals.db`)

## CLI Options

| Flag | Description |
|------|-------------|
| `--once` | Run one scan cycle then exit |
| `--stats` | Print aggregate stats from the database and exit |
| `--show-all` | Display all matched pairs, not just opportunities |
| `--interval N` | Seconds between scans (default: 10) |
| `--threshold X` | Match confidence threshold 0–1 (default: 0.80) |

## Configuration

All tunable parameters live in `config.py`:

- **Polling**: interval, page limits, max pages per platform
- **Matching**: confidence threshold, date tolerance
- **Costs**: fee rates, slippage buffer, blended fee per leg
- **Liquidity**: minimum USD liquidity, minimum order book depth
- **Simulation**: position size, execution delay range

## Project Structure

```
arbitrage-bot/
├── main.py           # Entry point & scan loop
├── config.py         # All tunable parameters
├── data_layer.py     # API fetching & normalization
├── matcher.py        # Fuzzy event matching engine
├── arbitrage.py      # Arbitrage detection & simulation
├── storage.py        # SQLite logging
├── display.py        # Rich terminal output
├── requirements.txt  # Python dependencies
└── README.md         # This file
```

## Output Format

Each detected signal prints:

```
EVENT: Will inflation exceed 3%?
  Kalshi:     YES @ 0.6200  (market: INFL-3PCT-25APR)
  Polymarket: NO  @ 0.3500  (market: 0xabc123...)

STRATEGY: Buy Kalshi YES + Buy Polymarket NO
  Total Cost:          0.9700
  Theoretical Profit:  0.0300
  Fees:                0.0300
  Slippage:            0.0200
  Net Expected Profit: -0.0200

  STATUS:     INVALID (COSTS EXCEED EDGE)
  EDGE:       NO EDGE
  LIQUIDITY:  K=$12000  P=$45000  ✅
  CONFIDENCE: 0.92
```

## Database

All signals are stored in `arbitrage_signals.db` (SQLite). You can query it directly:

```bash
# All valid opportunities
sqlite3 arbitrage_signals.db "SELECT * FROM signals WHERE status LIKE 'VALID%'"

# Opportunities that survived simulation
sqlite3 arbitrage_signals.db "SELECT * FROM signals WHERE sim_survived = 1"

# Scan history
sqlite3 arbitrage_signals.db "SELECT * FROM scan_log ORDER BY timestamp DESC LIMIT 10"
```

## Important Notes

- **No API keys needed** — Both platforms expose public market data endpoints
- **Rate limits** — The bot uses 10s intervals by default; if you get 429s, increase `--interval`
- **False matches** — The fuzzy matcher will produce false pairs early on. Check confidence scores and adjust `--threshold` if needed
- **Fee estimates are conservative** — Real fees vary by platform and trade size. Tune in `config.py`
- **This is a simulator** — It does not place orders, connect wallets, or move money



Notes: 
This will track and analyze specific wallets for you in the terminal 
  python3 tracker.py analyze 0xTHEIR_WALLET_ADDRESS