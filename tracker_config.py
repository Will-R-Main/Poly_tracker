"""
Configuration for the Polymarket Smart Money Tracker.
"""

# ──────────────────────────────────────────────
# POLYMARKET DATA API (public, no auth for reads)
# ──────────────────────────────────────────────
DATA_API_URL = "https://data-api.polymarket.com"
GAMMA_API_URL = "https://gamma-api.polymarket.com"
CLOB_API_URL = "https://clob.polymarket.com"

# ──────────────────────────────────────────────
# LEADERBOARD SCANNING
# ──────────────────────────────────────────────
LEADERBOARD_LIMIT = 100             # how many top traders to pull from leaderboard
LEADERBOARD_PERIODS = ["all", "month", "week"]  # time periods to scan

# ──────────────────────────────────────────────
# SMART MONEY SCORING WEIGHTS (must sum to 1.0)
# ──────────────────────────────────────────────
WEIGHT_EARLY_ENTRY = 0.35           # buying cheap on markets that resolve in their favor
WEIGHT_WIN_RATE = 0.25              # percentage of markets won
WEIGHT_CONVICTION = 0.20            # large bets on few markets (concentration)
WEIGHT_PNL_CONSISTENCY = 0.20       # steady profits, not one lucky hit

# ──────────────────────────────────────────────
# INSIDER DETECTION THRESHOLDS
# ──────────────────────────────────────────────
MIN_RESOLVED_MARKETS = 5            # must have enough history to judge
MIN_WIN_RATE = 0.65                 # 65%+ win rate
MIN_AVG_ENTRY_DISCOUNT = 0.15      # avg entry price must be ≥15% below resolution value
MAX_LOSS_STREAK = 3                 # flag wallets with very few consecutive losses
MIN_PNL_USD = 1000                  # minimum total profit to be interesting
MIN_SMART_SCORE = 0.60              # composite score threshold to be flagged as smart money

# ──────────────────────────────────────────────
# WALLET MONITORING (real-time alerts)
# ──────────────────────────────────────────────
MONITOR_POLL_INTERVAL = 30          # seconds between checking monitored wallets
MAX_MONITORED_WALLETS = 50          # cap on wallets to track simultaneously
ALERT_MIN_TRADE_SIZE_USD = 50       # minimum trade size to trigger an alert

# ──────────────────────────────────────────────
# TRADE HISTORY
# ──────────────────────────────────────────────
TRADES_PER_PAGE = 100               # pagination limit for trade fetches
MAX_TRADE_PAGES = 10                # cap pages to avoid hammering the API
POSITIONS_LIMIT = 500               # max positions to fetch per wallet

# ──────────────────────────────────────────────
# DATABASE
# ──────────────────────────────────────────────
DB_PATH = "smart_money.db"

# ──────────────────────────────────────────────
# TELEGRAM ALERTS
# ──────────────────────────────────────────────
# PERSONAL BOT:
#   1. Message @BotFather on Telegram → /newbot → get token
#   2. Message your bot, then visit:
#      https://api.telegram.org/bot<TOKEN>/getUpdates
#      Look for "chat":{"id": YOUR_CHAT_ID}
#
# GROUP CHAT (to share alerts with others):
#   1. Create a Telegram group
#   2. Add your bot to the group
#   3. Send a message in the group
#   4. Visit https://api.telegram.org/bot<TOKEN>/getUpdates
#   5. Look for "chat":{"id": -XXXXXXXXX} — group IDs are NEGATIVE numbers
#   6. Paste the negative number below as TELEGRAM_CHAT_ID
#
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""

# Telegram filter thresholds — only high-confidence insider signals get sent
TELEGRAM_MIN_TRADE_USD = 1000       # ignore trades smaller than $1000
TELEGRAM_MIN_SMART_SCORE = 0.50     # wallet must score at least this to trigger on size alone

# ──────────────────────────────────────────────
# WATCHLIST
# ──────────────────────────────────────────────
WATCHLIST_FILE = "watchlist.txt"     # file with wallet addresses to track

# ──────────────────────────────────────────────
# DISPLAY
# ──────────────────────────────────────────────
VERBOSE = True
TOP_N_DISPLAY = 20                  # show top N wallets in terminal