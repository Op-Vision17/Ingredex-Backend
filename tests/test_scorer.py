"""Unit tests for deterministic Python scoring and LLM override behavior."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.crew import run_analysis
from app.ai.preprocessor import compute_analysis_cache_key
from app.ai.scorer import apply_deterministic_scoring, calculate_deterministic_score
from app.schemas.analysis import AnalysisResult


def test_wholesome_product_caps_beneficial_bonus_at_10() -> None:
    result = calculate_deterministic_score(
        ingredients=["oats", "almonds", "walnuts", "flax seeds"],
        ingredient_classifications=[
            {"ingredient": "oats", "category": "beneficial", "reason": "Whole grain"},
            {"ingredient": "almonds", "category": "beneficial", "reason": "Healthy fats"},
            {"ingredient": "walnuts", "category": "beneficial", "reason": "Omega-3"},
            {"ingredient": "flax seeds", "category": "beneficial", "reason": "Fiber"},
        ],
    )
    # 4 beneficial items capped at MAX_BENEFICIAL_BONUS=10 -> 100 + 10 = 110 -> clamped 100
    assert result["score_breakdown"]["raw_total"] == 110
    assert result["health_score"] == 100
    assert result["risk_level"] == "Low"
    assert result["verdict_impact"] == "Positive"


def test_mixed_ingredients_exact_arithmetic_and_unscored_audit() -> None:
    result = calculate_deterministic_score(
        ingredients=["oats", "sugar", "ins 133", "guar gum"],
        ingredient_classifications=[
            {"ingredient": "oats", "category": "beneficial", "reason": "Fiber"},
            {"ingredient": "sugar", "category": "moderate", "reason": "Added sugar"},
            {"ingredient": "ins 133", "category": "harmful", "reason": "Synthetic dye"},
        ],
    )
    # 100 + 5 - 10 - 25 = 70 -> Medium (75/45 thresholds)
    assert result["health_score"] == 70
    assert result["risk_level"] == "Medium"
    assert result["score_breakdown"]["unscored_ingredients"] == ["guar gum"]


def test_thresholds_75_and_45_boundaries() -> None:
    # 75 -> Low
    r75 = calculate_deterministic_score(
        ingredients=["ins 133"],
        ingredient_classifications=[{"ingredient": "ins 133", "category": "harmful"}],
    )
    assert r75["health_score"] == 75
    assert r75["risk_level"] == "Low"

    # 74 -> Medium (100 - 25 - 4 + 5 = 76; let's hit 74: -10 -10 -4 -4 +2? no, 100 -25 -4 -4 +5 = 72; 100 -10 -10 -4 -4 +5 -? wait: -10 -10 -4 -4 + 5 = -23 -> 77; -25 +5 -4 -4 +? Simpler: 3*harmful = 25; use 4*mild + 1*moderate = -26 -> 74!)
    r74 = calculate_deterministic_score(
        ingredients=["a", "b", "c", "d", "e"],
        ingredient_classifications=[
            {"ingredient": "a", "category": "moderate"},
            {"ingredient": "b", "category": "mild"},
            {"ingredient": "c", "category": "mild"},
            {"ingredient": "d", "category": "mild"},
            {"ingredient": "e", "category": "mild"},
        ],
    )
    assert r74["health_score"] == 74
    assert r74["risk_level"] == "Medium"

    # 45 -> Medium (100 - 25 - 25 - 10 + 5 = 45)
    r45 = calculate_deterministic_score(
        ingredients=["a", "b", "c", "d"],
        ingredient_classifications=[
            {"ingredient": "a", "category": "harmful"},
            {"ingredient": "b", "category": "harmful"},
            {"ingredient": "c", "category": "moderate"},
            {"ingredient": "d", "category": "beneficial"},
        ],
    )
    assert r45["health_score"] == 45
    assert r45["risk_level"] == "Medium"

    # 44 -> High (100 - 25 - 25 - 4 - 4 + 5? = 47; 100 - 10 - 10 - 10 - 10 - 4 - 4 - 4 - 4 = 44)
    r44 = calculate_deterministic_score(
        ingredients=["a", "b", "c", "d", "e", "f", "g", "h"],
        ingredient_classifications=[
            {"ingredient": "a", "category": "moderate"},
            {"ingredient": "b", "category": "moderate"},
            {"ingredient": "c", "category": "moderate"},
            {"ingredient": "d", "category": "moderate"},
            {"ingredient": "e", "category": "mild"},
            {"ingredient": "f", "category": "mild"},
            {"ingredient": "g", "category": "mild"},
            {"ingredient": "h", "category": "mild"},
        ],
    )
    assert r44["health_score"] == 44
    assert r44["risk_level"] == "High"


def test_direct_allergy_forces_high_risk_without_capping_score() -> None:
    result = calculate_deterministic_score(
        ingredients=["roasted peanuts", "oats"],
        ingredient_classifications=[
            {"ingredient": "roasted peanuts", "category": "beneficial"},
            {"ingredient": "oats", "category": "beneficial"},
        ],
        profile_conflicts={"allergy_matches": []},  # Even if LLM misses it, Python catches it
        health_profile={"allergies": ["peanut"]},
    )
    # 100 + 5 + 5 - 30 = 80 (not capped), but risk_level forced to High
    assert result["health_score"] == 80
    assert result["risk_level"] == "High"
    assert result["score_breakdown"]["allergy_risk_override"] is True


def test_allergy_match_not_double_counted_between_llm_and_python() -> None:
    result = calculate_deterministic_score(
        ingredients=["roasted peanuts"],
        ingredient_classifications=[{"ingredient": "roasted peanuts", "category": "neutral"}],
        profile_conflicts={"allergy_matches": ["peanut"]},
        health_profile={"allergies": ["peanut"]},
    )
    # Only one -30 deduction
    assert result["health_score"] == 70
    assert result["risk_level"] == "High"


def test_duplicate_ingredient_keeps_highest_severity_and_synonym_dedup() -> None:
    result = calculate_deterministic_score(
        ingredients=["monosodium glutamate"],
        ingredient_classifications=[
            {"ingredient": "MSG", "category": "mild"},
            {"ingredient": "e621", "category": "moderate"},
            {"ingredient": "monosodium glutamate", "category": "beneficial"},
        ],
    )
    # MSG == e621 == monosodium glutamate; highest severity is moderate (-10)
    assert result["health_score"] == 90
    assert len(result["score_breakdown"]["applied_rules"]) == 1


def test_heavy_penalties_clamp_to_minimum_1() -> None:
    result = calculate_deterministic_score(
        ingredients=["a", "b", "c", "d", "e"],
        ingredient_classifications=[
            {"ingredient": "a", "category": "harmful"},
            {"ingredient": "b", "category": "harmful"},
            {"ingredient": "c", "category": "harmful"},
            {"ingredient": "d", "category": "harmful"},
            {"ingredient": "e", "category": "harmful"},
        ],
    )
    assert result["score_breakdown"]["raw_total"] == -25
    assert result["health_score"] == 1
    assert result["risk_level"] == "High"


def test_profile_condition_diet_and_goal_rules() -> None:
    result = calculate_deterministic_score(
        ingredients=["salt", "milk", "oats"],
        ingredient_classifications=[
            {"ingredient": "salt", "category": "mild"},
            {"ingredient": "milk", "category": "neutral"},
            {"ingredient": "oats", "category": "beneficial"},
        ],
        profile_conflicts={
            "allergy_matches": [],
            "condition_conflicts": ["High salt for hypertension"],
            "diet_violations": ["Milk violates vegan diet"],
            "goal_supports": ["Oats support high-fiber goal"],
        },
        health_profile={
            "allergies": [],
            "medical_conditions": ["Hypertension"],
            "diet_recommendations": "Vegan, high-fiber",
        },
    )
    # 100 - 4 (salt) + 5 (oats) - 20 (condition) - 15 (diet) + 5 (goal) = 71
    assert result["health_score"] == 71
    assert result["risk_level"] == "Medium"


def test_order_invariance() -> None:
    items = [
        {"ingredient": "oats", "category": "beneficial"},
        {"ingredient": "sugar", "category": "moderate"},
        {"ingredient": "ins 133", "category": "harmful"},
        {"ingredient": "salt", "category": "mild"},
    ]
    r1 = calculate_deterministic_score(["oats", "sugar", "ins 133", "salt"], items)
    r2 = calculate_deterministic_score(
        ["salt", "ins 133", "oats", "sugar"],
        list(reversed(items)),
    )
    assert r1["health_score"] == r2["health_score"]
    assert r1["risk_level"] == r2["risk_level"]


def test_llm_hallucinated_score_is_overridden_and_schema_valid() -> None:
    fake_llm_payload = {
        "health_score": 99,  # Should be ignored!
        "risk_level": "Low",  # Should be ignored!
        "ingredient_classifications": [
            {"ingredient": "ins 133", "category": "harmful", "reason": "Synthetic dye"},
            {"ingredient": "palm oil", "category": "moderate", "reason": "High saturated fat"},
        ],
        "profile_conflicts": {
            "allergy_matches": [],
            "condition_conflicts": [],
            "diet_violations": [],
            "goal_supports": [],
        },
        "issues": [
            {"ingredient": "ins 133", "risk": "High", "reason": "Synthetic food dye", "source_domain": "fda.gov"}
        ],
        "good_ingredients": [],
        "alternatives": [{"name": "Roasted makhana", "reason": "Cleaner snack"}],
        "user_insights": [
            {"impact": "Positive", "title": "🟢 Great for Daily Snacking", "description": "Wrong verdict from LLM"}
        ],
        "summary": "This product contains a synthetic dye and refined palm oil.",
        "sources_used": ["fda.gov"],
    }
    scored = apply_deterministic_scoring(fake_llm_payload, ["ins 133", "palm oil"])
    validated = AnalysisResult.model_validate(scored)

    # 100 - 25 - 10 = 65 -> Medium
    assert validated.health_score == 65
    assert validated.risk_level == "Medium"
    assert validated.user_insights[0].title == "🟡 Only Good for Occasional Eating"
    assert validated.user_insights[0].impact == "Neutral"
    assert "ingredient_classifications" not in scored
    assert "profile_conflicts" not in scored


def test_run_analysis_uses_deterministic_scorer_end_to_end() -> None:
    fake_json = json.dumps(
        {
            "health_score": 100,
            "risk_level": "Low",
            "ingredient_classifications": [
                {"ingredient": "palm oil", "category": "moderate", "reason": "Saturated fat"},
                {"ingredient": "sugar", "category": "moderate", "reason": "Added sugar"},
            ],
            "profile_conflicts": {
                "allergy_matches": [],
                "condition_conflicts": [],
                "diet_violations": [],
                "goal_supports": [],
            },
            "issues": [],
            "good_ingredients": [],
            "alternatives": [],
            "user_insights": [],
            "summary": "Contains refined oil and added sugar.",
            "sources_used": ["ingredex"],
        }
    )
    fake_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=fake_json))]
    )

    with patch("app.ai.crew.litellm.completion", return_value=fake_resp), patch(
        "app.ai.crew.settings"
    ) as mock_settings:
        mock_settings.gemini_api_key = "fake-key"
        mock_settings.groq_api_key = ""
        out = run_analysis(
            product_name="Test Cookie",
            ingredients=["palm oil", "sugar"],
            health_profile={"allergies": ["peanut"]},
            web_context="evidence",
            sources=[{"domain": "fda.gov"}],
        )

    assert out["health_score"] == 80
    assert out["risk_level"] == "Low"
    assert out["score_breakdown"]["raw_total"] == 80


def test_anchor_overrides_llm_drift_on_salt_and_sugar() -> None:
    result = calculate_deterministic_score(
        ingredients=["salt", "refined sugar"],
        ingredient_classifications=[
            {"ingredient": "salt", "category": "moderate", "reason": "LLM drifted"},
            {"ingredient": "refined sugar", "category": "harmful", "reason": "LLM drifted"},
        ],
    )
    # Anchors enforce: salt=mild (-4), refined sugar=moderate (-10) -> 86 Low
    assert result["health_score"] == 86
    assert result["risk_level"] == "Low"


def test_benign_vitamins_anchored_neutral() -> None:
    result = calculate_deterministic_score(
        ingredients=["whole oats", "ascorbic acid", "riboflavin", "mixed tocopherols", "beta-carotene"],
        ingredient_classifications=[
            {"ingredient": "whole oats", "category": "beneficial"},
            {"ingredient": "ascorbic acid", "category": "mild"},
            {"ingredient": "riboflavin", "category": "mild"},
            {"ingredient": "mixed tocopherols", "category": "mild"},
            {"ingredient": "beta-carotene", "category": "mild"},
        ],
    )
    # Vitamins stay neutral (0 pts) instead of -4 each
    assert result["score_breakdown"]["raw_total"] == 105
    assert result["health_score"] == 100
    assert result["risk_level"] == "Low"


def test_cache_key_versioned() -> None:
    key = compute_analysis_cache_key(["sugar", "oats"], None)
    assert key.startswith("v3:")
