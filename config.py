"""
Configuration for the Arbitrage Simulator Bot.
Adjust these values to tune detection sensitivity, fee assumptions, and polling behavior.
"""

# ──────────────────────────────────────────────
# API ENDPOINTS (public, no auth required for reads)
# ──────────────────────────────────────────────
KALSHI_BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"
POLYMARKET_GAMMA_URL = "https://gamma-api.polymarket.com"
POLYMARKET_CLOB_URL = "https://clob.polymarket.com"

# ──────────────────────────────────────────────
# POLLING
# ──────────────────────────────────────────────
POLL_INTERVAL_SECONDS = 10          # seconds between full scan cycles
KALSHI_PAGE_LIMIT = 200             # max markets per Kalshi API page
POLYMARKET_PAGE_LIMIT = 100         # max markets per Polymarket Gamma page
MAX_PAGES_PER_PLATFORM = 5         # cap pages to avoid hammering APIs

# ──────────────────────────────────────────────
# EVENT MATCHING
# ──────────────────────────────────────────────
MATCH_CONFIDENCE_THRESHOLD = 0.80   # minimum fuzzy-match score (0-1) to accept a pair
DATE_TOLERANCE_DAYS = 3             # max days apart for end-dates to still count as "same event"

# ──────────────────────────────────────────────
# ARBITRAGE DETECTION
# ──────────────────────────────────────────────
MIN_NET_PROFIT = 0.005              # minimum net profit (0.5%) after fees/slippage to flag
MIN_THEORETICAL_PROFIT = 0.01      # minimum raw profit before costs

# ──────────────────────────────────────────────
# COST ASSUMPTIONS
# ──────────────────────────────────────────────
KALSHI_FEE_RATE = 0.07              # Kalshi charges ~7% of profit on winning side (simplified to % of cost)
POLYMARKET_FEE_RATE = 0.02          # Polymarket taker fee ~2%
SLIPPAGE_BUFFER = 0.01              # assume 1% slippage per leg
FEE_PER_LEG = 0.015                 # blended estimated fee per leg (conservative)

# ──────────────────────────────────────────────
# LIQUIDITY
# ──────────────────────────────────────────────
MIN_LIQUIDITY_USD = 500             # skip markets with less than this in liquidity
MIN_ORDERBOOK_DEPTH = 3             # minimum number of levels in order book

# ──────────────────────────────────────────────
# SIMULATION
# ──────────────────────────────────────────────
SIMULATED_POSITION_SIZE = 100       # USD notional per simulated leg
EXECUTION_DELAY_RANGE = (1, 3)      # random delay in seconds (min, max) to simulate latency

# ──────────────────────────────────────────────
# DATABASE
# ──────────────────────────────────────────────
DB_PATH = "arbitrage_signals.db"

# ──────────────────────────────────────────────
# DISPLAY
# ──────────────────────────────────────────────
SHOW_ALL_MATCHES = False            # if True, show matched pairs even without arb
VERBOSE = True                      # extra logging
