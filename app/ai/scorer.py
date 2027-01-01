"""Deterministic Python scoring engine for Ingredex.

The LLM is responsible for categorizing each ingredient and identifying
semantic health-profile conflicts. This module owns *all* score arithmetic,
deduplication, clamping, risk-tier mapping (75/45), direct-allergy safety-net
checks, and audit breakdown generation.
"""

from __future__ import annotations

import re
from typing import Any

from app.ai.preprocessor import _SYNONYMS
from app.utils.logger import logger

# ==============================================================================
# Authoritative Scoring Constants
# ==============================================================================

BASE_SCORE = 100
MIN_SCORE = 1
MAX_SCORE = 100

LOW_RISK_THRESHOLD = 75     # 75 - 100 -> Low
MEDIUM_RISK_THRESHOLD = 45  # 45 - 74  -> Medium; 1 - 44 -> High

CATEGORY_POINTS: dict[str, int] = {
    "harmful": -25,
    "moderate": -10,
    "mild": -4,
    "neutral": 0,
    "beneficial": 5,
}

# Higher value wins if the LLM emits the same ingredient more than once.
CATEGORY_SEVERITY: dict[str, int] = {
    "harmful": 4,
    "moderate": 3,
    "mild": 2,
    "neutral": 1,
    "beneficial": 0,
}

ALLERGY_PENALTY = -30
CONDITION_PENALTY = -20
DIET_PENALTY = -15
GOAL_SUPPORT_BONUS = 5

# Cap total ingredient-level beneficial bonuses so trace spices cannot mask junk or conflicts.
MAX_BENEFICIAL_BONUS = 10

# Canonical anchor overrides for unambiguous staples to prevent LLM tier drift across runs.
ANCHOR_CATEGORIES: dict[str, str] = {
    # Neutral (0) — benign vitamins / natural antioxidants (prevent false-positive penalties)
    "ascorbic acid": "neutral",
    "riboflavin": "neutral",
    "mixed tocopherols": "neutral",
    "tocopherols": "neutral",
    "beta-carotene": "neutral",
    "beta carotene": "neutral",
    # Mild (-4)
    "salt": "mild",
    "iodised salt": "mild",
    "iodized salt": "mild",
    "sea salt": "mild",
    "rock salt": "mild",
    "black salt": "mild",
    "citric acid": "mild",
    "ins 330": "mild",
    "sodium benzoate": "mild",
    "ins 211": "mild",
    "preservative (ins 211)": "mild",
    "sodium benzoate (ins 211)": "mild",
    "ins 471": "mild",
    "emulsifier (ins 471)": "mild",
    "calcium propionate": "mild",
    # Moderate (-10)
    "sugar": "moderate",
    "refined sugar": "moderate",
    "refined bleached sugar": "moderate",
    "invert sugar syrup": "moderate",
    "palm oil": "moderate",
    "palmolein oil": "moderate",
    "monosodium glutamate": "moderate",
    "refined wheat flour": "moderate",
    "maida": "moderate",
    "sodium nitrite": "moderate",
    "aspartame": "moderate",
    "acesulfame potassium": "moderate",
    "sucralose": "moderate",
    # Harmful (-25)
    "ins 133": "harmful",
    "brilliant blue": "harmful",
    "brilliant blue (ins 133)": "harmful",
    "tartrazine": "harmful",
    "tartrazine (ins 102)": "harmful",
    "tartrazine (yellow 5)": "harmful",
    "red 40": "harmful",
    "allura red 40": "harmful",
    "tbhq": "harmful",
    "tertiary butylhydroquinone": "harmful",
    "bha": "harmful",
    "bht": "harmful",
    "potassium bromate": "harmful",
    "trans fat": "harmful",
    "trans fats": "harmful",
    "hydrogenated oil": "harmful",
    "hydrogenated vegetable oil": "harmful",
    "hydrogenated palm oil": "harmful",
    "high fructose corn syrup": "harmful",
}

VERDICT_MAP: dict[str, tuple[str, str]] = {
    "Low": ("🟢 Great for Daily Snacking", "Positive"),
    "Medium": ("🟡 Only Good for Occasional Eating", "Neutral"),
    "High": ("🔴 Daily Eating Can Be Dangerous", "Negative"),
}

_VERDICT_MARKERS = (
    "great for daily snacking",
    "only good for occasional eating",
    "daily eating can be dangerous",
    "🟢",
    "🟡",
    "🔴",
)

_FALLBACK_VERDICT_DESC: dict[str, str] = {
    "Low": "Based on its ingredients, this product fits well into regular everyday snacking for you.",
    "Medium": "This product has a few ingredients to watch, so enjoy it occasionally rather than every day.",
    "High": "Regular consumption of this product poses significant health risks for you and is best avoided.",
}


# ==============================================================================
# Helpers
# ==============================================================================

def _canonical_token(text: str) -> str:
    """Normalize an ingredient or conflict string for deduplication/matching."""
    cleaned = re.sub(r"\s+", " ", str(text).strip().lower())
    return _SYNONYMS.get(cleaned, cleaned)


def _normalize_category(raw: Any) -> str:
    """Strictly accept the 5 canonical tier labels; unknown values map to neutral."""
    cat = str(raw or "").strip().lower()
    if cat in CATEGORY_POINTS:
        return cat
    logger.warning("Unknown ingredient category {!r}; defaulting to 'neutral' (0 pts)", raw)
    return "neutral"


def _stem_simple_plural(term: str) -> str:
    """Strip a simple trailing 's' on longer single words (e.g. 'peanuts' -> 'peanut')."""
    if " " not in term and len(term) > 3 and term.endswith("s") and not term.endswith("ss"):
        return term[:-1]
    return term


def _find_direct_allergy_matches(
    ingredients: list[str],
    health_profile: dict[str, Any] | None,
) -> list[tuple[str, str]]:
    """Safety-net literal allergy matcher returning (ingredient, allergy) pairs."""
    if not health_profile:
        return []
    raw_allergies = health_profile.get("allergies") or []
    if not isinstance(raw_allergies, list):
        return []

    matches: list[tuple[str, str]] = []
    for raw_allergy in raw_allergies:
        allergy_norm = _canonical_token(raw_allergy)
        if not allergy_norm or len(allergy_norm) < 2:
            continue
        stem = _stem_simple_plural(allergy_norm)
        pattern = re.compile(rf"\b{re.escape(stem)}s?\b", re.IGNORECASE)
        for ing in ingredients:
            ing_norm = _canonical_token(ing)
            if pattern.search(ing_norm):
                matches.append((ing_norm, allergy_norm))
    return matches


def _dedupe_strings(items: Any) -> list[str]:
    """Return unique trimmed non-empty strings, preserving order (case-insensitive)."""
    if not isinstance(items, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        s = str(item).strip()
        if not s:
            continue
        key = _canonical_token(s)
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _map_risk_level(score: int, allergy_triggered: bool) -> str:
    """Map score via 75/45 thresholds; direct allergy conflict forces High risk."""
    if allergy_triggered:
        return "High"
    if score >= LOW_RISK_THRESHOLD:
        return "Low"
    if score >= MEDIUM_RISK_THRESHOLD:
        return "Medium"
    return "High"


# ==============================================================================
# Core Calculation
# ==============================================================================

def calculate_deterministic_score(
    ingredients: list[str],
    ingredient_classifications: list[dict[str, Any]] | None = None,
    profile_conflicts: dict[str, Any] | None = None,
    health_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute health_score, risk_level, verdict metadata, and audit breakdown."""
    applied_rules: list[dict[str, Any]] = []

    # 1. Deduplicate LLM ingredient classifications (keep highest severity per ingredient)
    classified: dict[str, dict[str, Any]] = {}
    for entry in ingredient_classifications or []:
        if not isinstance(entry, dict):
            continue
        raw_name = str(entry.get("ingredient", "")).strip()
        if not raw_name:
            continue
        key = _canonical_token(raw_name)
        category = ANCHOR_CATEGORIES.get(key) or _normalize_category(entry.get("category"))
        reason = str(entry.get("reason", "")).strip()

        existing = classified.get(key)
        if existing is None or CATEGORY_SEVERITY[category] > CATEGORY_SEVERITY[existing["category"]]:
            classified[key] = {
                "ingredient": raw_name,
                "category": category,
                "reason": reason,
            }

    beneficial_bonus_used = 0
    for key, info in classified.items():
        pts = CATEGORY_POINTS[info["category"]]
        if info["category"] == "beneficial":
            remaining = MAX_BENEFICIAL_BONUS - beneficial_bonus_used
            if remaining <= 0:
                continue
            pts = min(pts, remaining)
            beneficial_bonus_used += pts
        if pts != 0:
            applied_rules.append(
                {
                    "ingredient": info["ingredient"],
                    "category": info["category"],
                    "points": pts,
                    "reason": info["reason"],
                }
            )

    # 2. Identify any input ingredients omitted by the LLM (0 pts, audited)
    classified_keys = set(classified.keys())
    unscored_ingredients: list[str] = []
    for ing in ingredients:
        norm = _canonical_token(ing)
        if norm not in classified_keys:
            matched_partial = any(
                (norm in ck or ck in norm) for ck in classified_keys if ck and norm
            )
            if not matched_partial:
                unscored_ingredients.append(ing)

    # 3. Profile conflicts (LLM semantic matches + Python literal allergy safety net)
    conflicts = profile_conflicts if isinstance(profile_conflicts, dict) else {}

    allergy_matches = _dedupe_strings(conflicts.get("allergy_matches"))
    allergy_norm_keys = [_canonical_token(a) for a in allergy_matches]
    for ing_norm, allergy_norm in _find_direct_allergy_matches(ingredients, health_profile):
        already_covered = any(
            (ing_norm in k or k in ing_norm or allergy_norm in k or k in allergy_norm)
            for k in allergy_norm_keys
        )
        if not already_covered:
            allergy_matches.append(ing_norm)
            allergy_norm_keys.append(ing_norm)

    condition_conflicts = _dedupe_strings(conflicts.get("condition_conflicts"))
    diet_violations = _dedupe_strings(conflicts.get("diet_violations"))
    goal_supports = _dedupe_strings(conflicts.get("goal_supports"))

    for item in allergy_matches:
        applied_rules.append(
            {
                "ingredient": item,
                "category": "allergy_conflict",
                "points": ALLERGY_PENALTY,
                "reason": "Direct allergy conflict with your profile.",
            }
        )
    for item in condition_conflicts:
        applied_rules.append(
            {
                "ingredient": item,
                "category": "condition_conflict",
                "points": CONDITION_PENALTY,
                "reason": "Conflicts with a medical condition in your profile.",
            }
        )
    for item in diet_violations:
        applied_rules.append(
            {
                "ingredient": item,
                "category": "diet_violation",
                "points": DIET_PENALTY,
                "reason": "Violates your dietary goals or restrictions.",
            }
        )
    for item in goal_supports:
        applied_rules.append(
            {
                "ingredient": item,
                "category": "goal_support",
                "points": GOAL_SUPPORT_BONUS,
                "reason": "Supports your dietary goals.",
            }
        )

    # 4. Deterministic arithmetic & risk-tier mapping (no score cap on allergy)
    raw_total = BASE_SCORE + sum(r["points"] for r in applied_rules)
    final_score = max(MIN_SCORE, min(MAX_SCORE, raw_total))
    allergy_triggered = len(allergy_matches) > 0
    risk_level = _map_risk_level(final_score, allergy_triggered=allergy_triggered)
    verdict_title, verdict_impact = VERDICT_MAP[risk_level]

    return {
        "health_score": final_score,
        "risk_level": risk_level,
        "verdict_title": verdict_title,
        "verdict_impact": verdict_impact,
        "allergy_triggered": allergy_triggered,
        "score_breakdown": {
            "base_score": BASE_SCORE,
            "applied_rules": applied_rules,
            "unscored_ingredients": unscored_ingredients,
            "raw_total": raw_total,
            "final_score": final_score,
            "allergy_risk_override": allergy_triggered,
        },
    }


def _sync_verdict_insight(
    insights: Any,
    risk_level: str,
    verdict_title: str,
    verdict_impact: str,
    allergy_triggered: bool,
) -> list[dict[str, str]]:
    """Ensure user_insights[0] matches the Python-determined risk tier."""
    cleaned: list[dict[str, str]] = [
        dict(item) for item in (insights or []) if isinstance(item, dict)
    ]

    if cleaned:
        first_title = str(cleaned[0].get("title", "")).lower()
        if any(marker in first_title for marker in _VERDICT_MARKERS):
            cleaned[0]["title"] = verdict_title
            cleaned[0]["impact"] = verdict_impact
            if not str(cleaned[0].get("description", "")).strip():
                cleaned[0]["description"] = _FALLBACK_VERDICT_DESC[risk_level]
            return cleaned

    desc = (
        "This product contains an ingredient matching your allergy profile and should be avoided."
        if allergy_triggered
        else _FALLBACK_VERDICT_DESC[risk_level]
    )
    cleaned.insert(
        0,
        {
            "impact": verdict_impact,
            "title": verdict_title,
            "description": desc,
        },
    )
    return cleaned


def apply_deterministic_scoring(
    parsed: dict[str, Any],
    ingredients: list[str],
    health_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Override LLM output with Python-calculated score, risk level, and breakdown."""
    result = calculate_deterministic_score(
        ingredients=ingredients,
        ingredient_classifications=parsed.get("ingredient_classifications"),
        profile_conflicts=parsed.get("profile_conflicts"),
        health_profile=health_profile,
    )

    updated = dict(parsed)
    updated["health_score"] = result["health_score"]
    updated["risk_level"] = result["risk_level"]
    updated["score_breakdown"] = result["score_breakdown"]
    updated["user_insights"] = _sync_verdict_insight(
        updated.get("user_insights"),
        risk_level=result["risk_level"],
        verdict_title=result["verdict_title"],
        verdict_impact=result["verdict_impact"],
        allergy_triggered=result["allergy_triggered"],
    )

    # Remove internal LLM-only helper keys before Pydantic validation/persistence.
    updated.pop("ingredient_classifications", None)
    updated.pop("profile_conflicts", None)
    return updated
