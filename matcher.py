"""
Event Matching Engine.
Matches equivalent events across Kalshi and Polymarket using fuzzy string matching
and date proximity filtering.
"""

import re
from datetime import datetime, timezone
from typing import Optional
from rapidfuzz import fuzz
import config


def _clean_title(title: str) -> str:
    """Normalize a market title for comparison."""
    if not title:
        return ""
    t = title.lower().strip()
    # Remove common filler words and punctuation
    t = re.sub(r"[''\"?!.,;:()\[\]{}]", "", t)
    t = re.sub(r"\bwill\b", "", t)
    t = re.sub(r"\bthe\b", "", t)
    t = re.sub(r"\bbe\b", "", t)
    t = re.sub(r"\bby\b", "", t)
    t = re.sub(r"\bon\b", "", t)
    t = re.sub(r"\bin\b", "", t)
    t = re.sub(r"\bto\b", "", t)
    t = re.sub(r"\ba\b", "", t)
    t = re.sub(r"\ban\b", "", t)
    t = re.sub(r"\bof\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _parse_date(date_str: str) -> Optional[datetime]:
    """Try to parse various date formats into a datetime."""
    if not date_str:
        return None
    for fmt in [
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%d",
    ]:
        try:
            dt = datetime.strptime(date_str, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _date_proximity_score(date_a: str, date_b: str) -> float:
    """
    Return a score 0-1 based on how close two dates are.
    1.0 = same day, 0.0 = beyond tolerance.
    """
    dt_a = _parse_date(date_a)
    dt_b = _parse_date(date_b)

    if dt_a is None or dt_b is None:
        return 0.5  # can't compare, give neutral score

    delta_days = abs((dt_a - dt_b).days)
    if delta_days > config.DATE_TOLERANCE_DAYS:
        return 0.0
    return 1.0 - (delta_days / (config.DATE_TOLERANCE_DAYS + 1))


def compute_match_score(kalshi_market: dict, poly_market: dict) -> float:
    """
    Compute a confidence score (0-1) for whether two markets represent the same event.

    Uses:
    - Title fuzzy similarity (weighted 60%)
    - Category similarity (weighted 10%)
    - Date proximity (weighted 30%)
    """
    # Title similarity
    k_title = _clean_title(kalshi_market.get("title", ""))
    p_title = _clean_title(poly_market.get("title", ""))

    if not k_title or not p_title:
        return 0.0

    # Use multiple fuzzy algorithms and take the best
    ratio = fuzz.ratio(k_title, p_title) / 100.0
    partial = fuzz.partial_ratio(k_title, p_title) / 100.0
    token_sort = fuzz.token_sort_ratio(k_title, p_title) / 100.0
    token_set = fuzz.token_set_ratio(k_title, p_title) / 100.0

    title_score = max(ratio, partial, token_sort, token_set)

    # Category similarity
    k_cat = (kalshi_market.get("category") or "").lower()
    p_cat = (poly_market.get("category") or "").lower()
    if k_cat and p_cat:
        cat_score = fuzz.ratio(k_cat, p_cat) / 100.0
    else:
        cat_score = 0.5  # neutral if missing

    # Date proximity
    date_score = _date_proximity_score(
        kalshi_market.get("end_date", ""),
        poly_market.get("end_date", ""),
    )

    # Weighted combination
    confidence = (title_score * 0.60) + (cat_score * 0.10) + (date_score * 0.30)
    return round(confidence, 4)


def find_matches(
    kalshi_markets: list[dict],
    poly_markets: list[dict],
) -> list[dict]:
    """
    Find matched event pairs across platforms.

    Returns list of dicts:
    {
        "kalshi": <normalized market>,
        "polymarket": <normalized market>,
        "confidence": float,
        "match_reason": str,
    }
    """
    matches = []
    used_poly_ids = set()

    # Pre-clean polymarket titles for speed
    poly_cleaned = [(m, _clean_title(m.get("title", ""))) for m in poly_markets]

    for k_market in kalshi_markets:
        k_title = _clean_title(k_market.get("title", ""))
        if not k_title:
            continue

        best_match = None
        best_score = 0.0

        for p_market, p_title in poly_cleaned:
            p_id = p_market.get("market_id", "")
            if p_id in used_poly_ids:
                continue
            if not p_title:
                continue

            # Quick pre-filter: token_set_ratio is fast and good for subset matching
            quick_score = fuzz.token_set_ratio(k_title, p_title) / 100.0
            if quick_score < 0.5:
                continue

            score = compute_match_score(k_market, p_market)
            if score > best_score:
                best_score = score
                best_match = p_market

        if best_match and best_score >= config.MATCH_CONFIDENCE_THRESHOLD:
            used_poly_ids.add(best_match.get("market_id", ""))
            matches.append({
                "kalshi": k_market,
                "polymarket": best_match,
                "confidence": best_score,
                "match_reason": f"fuzzy title match ({best_score:.2f})",
            })

    return matches
