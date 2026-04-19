"""
Market Category Filter.

Determines which Polymarket markets are worth tracking for insider trading.
Focuses on government, financial, and major crypto markets where insider
knowledge is plausible. Excludes sports, entertainment, weather, pop culture.
"""

import re

# ─────────────────────────────────────────────
# ALLOWED CATEGORIES (case-insensitive)
# ─────────────────────────────────────────────
ALLOWED_CATEGORIES = {
    "politics", "political", "government", "elections",
    "economics", "economy", "finance", "financial",
    "crypto", "cryptocurrency",
    "geopolitics", "world", "global", "international",
    "science", "technology", "tech",
    "legal", "law", "regulation",
}

# ─────────────────────────────────────────────
# BLOCKED CATEGORIES
# ─────────────────────────────────────────────
BLOCKED_CATEGORIES = {
    "sports", "sport", "football", "basketball", "baseball",
    "hockey", "soccer", "tennis", "golf", "mma", "boxing",
    "racing", "nascar", "cricket", "rugby",
    "entertainment", "pop culture", "culture",
    "music", "movies", "tv", "television",
    "weather", "climate",
}

# ─────────────────────────────────────────────
# TITLE KEYWORDS — BLOCK LIST (sports & entertainment)
# ─────────────────────────────────────────────
BLOCKED_TITLE_KEYWORDS = [
    # Sports leagues & events
    r"\bnfl\b", r"\bnba\b", r"\bmlb\b", r"\bnhl\b", r"\bmls\b",
    r"\bwnba\b", r"\bncaa\b", r"\bepl\b", r"\bpremier league\b",
    r"\bla liga\b", r"\bserie a\b", r"\bbundesliga\b", r"\bligue 1\b",
    r"\bchampions league\b", r"\bworld cup\b", r"\bolympic\b",
    r"\bsuper bowl\b", r"\bplayoff\b", r"\bplayoffs\b",
    r"\bufc\b", r"\bf1\b", r"\bformula 1\b", r"\bnascar\b",
    r"\bwimbledon\b", r"\bus open\b", r"\bmasters\b", r"\bpga\b",
    r"\bipl\b", r"\bcricket\b", r"\brugby\b",
    # Sports terms
    r"\bgoals?\b.*\bscor", r"\btouchdown\b", r"\bhome run\b",
    r"\bquarterback\b", r"\bmvp\b", r"\ball.star\b",
    r"\bwin.*game\b", r"\bbeat\b.*\bvs\b", r"\bmatch\b.*\bvs\b",
    # Team names (major)
    r"\blakers\b", r"\bceltics\b", r"\bwarriors\b", r"\byankees\b",
    r"\bdodgers\b", r"\bcowboys\b", r"\beagles\b", r"\bchiefs\b",
    r"\bpackers\b", r"\bsteelers\b", r"\bpatriots\b",
    r"\bman city\b", r"\bmanchester\b.*\bunited\b", r"\barsenal\b",
    r"\bliverpool\b.*\bfc\b", r"\bchelsea\b.*\bfc\b",
    r"\breal madrid\b", r"\bbarcelona\b.*\bfc\b",
    # Entertainment
    r"\boscar\b", r"\bemmy\b", r"\bgrammy\b", r"\bgolden globe\b",
    r"\bbox office\b", r"\bmovie\b", r"\bfilm\b",
    r"\balbum\b", r"\bsong\b", r"\bconcert\b", r"\btour\b",
    r"\breality tv\b", r"\bbachelor\b", r"\bsurvivor\b",
    r"\btaylor swift\b", r"\bkanye\b", r"\bdrake\b",
    r"\bmarvel\b", r"\bdisney\b", r"\bnetflix\b",
    # Weather
    r"\btemperature\b", r"\bhurricane\b", r"\bweather\b",
    r"\brainfall\b", r"\bsnow\b.*\binches\b", r"\bheatwave\b",
    # Pop culture / celebrity
    r"\bdating\b", r"\bmarry\b", r"\bwedding\b", r"\bdivorce\b",
    r"\bpregnant\b", r"\bbaby\b.*\bcelebr",
    r"\binfluencer\b", r"\btiktok\b.*\bfollower\b",
]

# ─────────────────────────────────────────────
# TITLE KEYWORDS — ALLOW LIST (high insider-risk topics)
# ─────────────────────────────────────────────
HIGH_VALUE_KEYWORDS = [
    # Government / geopolitical
    r"\bpresident\b", r"\bcongress\b", r"\bsenate\b", r"\bhouse\b.*\brep",
    r"\bexecutive order\b", r"\blegislation\b", r"\bbill\b.*\bpass",
    r"\bveto\b", r"\bimpeach\b", r"\bresign\b", r"\bappoint\b",
    r"\belection\b", r"\bvote\b", r"\bprimary\b", r"\bnomina\b",
    r"\bsanction\b", r"\btariff\b", r"\btrade war\b", r"\btrade deal\b",
    r"\bceasefire\b", r"\bstrike\b.*\bmilitary\b", r"\binvasion\b",
    r"\bwar\b", r"\bnato\b", r"\bun\b.*\bresolution\b",
    r"\biran\b", r"\brussia\b", r"\bukraine\b", r"\bchina\b", r"\btaiwan\b",
    r"\bnorth korea\b", r"\bisrael\b", r"\bpalestine\b", r"\bgaza\b",
    r"\bcoup\b", r"\bregime\b", r"\bdictator\b",
    r"\bgovernment shutdown\b", r"\bdebt ceiling\b",
    r"\bscotus\b", r"\bsupreme court\b",
    # Financial / economic
    r"\bfed\b", r"\bfederal reserve\b", r"\binterest rate\b",
    r"\brate cut\b", r"\brate hike\b", r"\bfomc\b",
    r"\bcpi\b", r"\binflation\b", r"\bgdp\b", r"\bunemployment\b",
    r"\brecession\b", r"\bdefault\b", r"\bbailout\b",
    r"\bsec\b.*\bapprov\b", r"\bsec\b.*\bcharg\b", r"\bsec\b.*\brule\b",
    r"\bipo\b", r"\bmerger\b", r"\bacquisition\b",
    r"\bearnings\b", r"\brevenue\b",
    r"\bbank\b.*\bfail\b", r"\bbank\b.*\bcollaps\b",
    # Crypto — ONLY major / regulatory
    r"\bbitcoin\b", r"\bbtc\b", r"\bethereum\b", r"\beth\b",
    r"\betf\b.*\bapprov\b", r"\betf\b.*\breject\b",
    r"\bcrypto\b.*\bregulat\b", r"\bcrypto\b.*\bban\b",
    r"\bcrypto\b.*\bexecutive order\b",
    r"\bstablecoin\b.*\blegislat\b",
    r"\bbinance\b.*\bcharg\b", r"\bcoinbase\b.*\bsec\b",
    # Regulatory
    r"\bantitrust\b", r"\bregulat\b", r"\blegislat\b",
    r"\bfda\b.*\bapprov\b", r"\bdrug\b.*\bapprov\b",
]

# Compile for speed
_blocked_patterns = [re.compile(p, re.IGNORECASE) for p in BLOCKED_TITLE_KEYWORDS]
_highvalue_patterns = [re.compile(p, re.IGNORECASE) for p in HIGH_VALUE_KEYWORDS]

# ─────────────────────────────────────────────
# MINOR CRYPTO — BLOCK these tokens/projects
# ─────────────────────────────────────────────
BLOCKED_CRYPTO_KEYWORDS = [
    r"\bsolana\b", r"\bsol\b.*\bprice\b", r"\bdoge\b", r"\bshib\b",
    r"\bpepe\b", r"\bmeme\b.*\bcoin\b", r"\bnft\b",
    r"\bdefi\b", r"\byield\b.*\bfarm\b", r"\bairdrop\b",
    r"\bava[lx]\b", r"\bpolkadot\b", r"\bcardano\b", r"\bada\b.*\bprice\b",
    r"\bxrp\b.*\bprice\b", r"\blink\b.*\bprice\b",
    r"\bmatic\b.*\bprice\b", r"\barbitrum\b", r"\boptimism\b",
]
_blocked_crypto = [re.compile(p, re.IGNORECASE) for p in BLOCKED_CRYPTO_KEYWORDS]


def is_trackable_market(title: str, category: str = "") -> dict:
    """
    Determine if a market is worth tracking for insider trading.

    Returns:
        {
            "allowed": bool,
            "reason": str,
            "priority": "HIGH" | "MEDIUM" | "LOW" | "BLOCKED",
            "matched_keywords": list[str],
        }
    """
    if not title:
        return {"allowed": False, "reason": "no title", "priority": "BLOCKED", "matched_keywords": []}

    title_lower = title.lower()
    cat_lower = (category or "").lower()

    # Step 1: Check blocked categories
    for blocked in BLOCKED_CATEGORIES:
        if blocked in cat_lower:
            return {"allowed": False, "reason": f"blocked category: {blocked}", "priority": "BLOCKED", "matched_keywords": []}

    # Step 2: Check blocked title keywords (sports, entertainment, etc.)
    for pattern in _blocked_patterns:
        if pattern.search(title_lower):
            return {"allowed": False, "reason": f"blocked keyword: {pattern.pattern}", "priority": "BLOCKED", "matched_keywords": []}

    # Step 3: Check blocked minor crypto
    for pattern in _blocked_crypto:
        if pattern.search(title_lower):
            return {"allowed": False, "reason": f"blocked minor crypto: {pattern.pattern}", "priority": "BLOCKED", "matched_keywords": []}

    # Step 4: Check high-value keywords
    matched = []
    for pattern in _highvalue_patterns:
        if pattern.search(title_lower):
            matched.append(pattern.pattern)

    if matched:
        priority = "HIGH" if len(matched) >= 2 else "MEDIUM"
        return {"allowed": True, "reason": "high-value market", "priority": priority, "matched_keywords": matched}

    # Step 5: Check allowed categories
    for allowed in ALLOWED_CATEGORIES:
        if allowed in cat_lower:
            return {"allowed": True, "reason": f"allowed category: {allowed}", "priority": "MEDIUM", "matched_keywords": []}

    # Step 6: Default — allow but low priority (might be miscategorized)
    return {"allowed": True, "reason": "uncategorized (allowed by default)", "priority": "LOW", "matched_keywords": []}


def filter_markets(markets: list[dict]) -> list[dict]:
    """Filter a list of market dicts, keeping only trackable ones."""
    return [m for m in markets if is_trackable_market(m.get("title", ""), m.get("category", "")).get("allowed")]
