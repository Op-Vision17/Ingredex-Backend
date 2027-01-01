"""Pydantic schemas for ingredient analysis API."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AnalyzeRequest(BaseModel):
    """Request body to analyze ingredient text."""

    scan_type: Literal["analysis", "barcode", "ocr"] = Field(
        "analysis",
        description="Origin of the analysis used for history labeling.",
    )
    product_name: str | None = Field(
        None,
        max_length=500,
        description="Optional product name for context.",
    )
    ingredients: str = Field(
        ...,
        min_length=10,
        description="Ingredient list or label text to analyze (minimum 10 characters).",
    )

    @field_validator("product_name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        s = value.strip()
        return s or None

    @field_validator("ingredients")
    @classmethod
    def strip_ingredients(cls, value: str) -> str:
        s = value.strip()
        if len(s) < 10:
            msg = "ingredients must be at least 10 characters after trimming whitespace"
            raise ValueError(msg)
        return s


class IngredientIssue(BaseModel):
    """A flagged ingredient and rationale."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ingredient: str = Field(..., min_length=1, description="Ingredient name or label fragment.")
    risk: str = Field(..., min_length=1, description="Risk category or label for this issue.")
    reason: str = Field(..., min_length=1, description="Plain-language explanation.")
    source_domain: str = ""


class GoodIngredient(BaseModel):
    """A beneficial ingredient note."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ingredient: str = Field(..., min_length=1, description="Ingredient name.")
    benefit: str = Field(..., min_length=1, description="Why this ingredient is considered positive.")
    source_domain: str = ""


class Alternative(BaseModel):
    """Suggested alternative product or ingredient."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, description="Alternative product or substance name.")
    reason: str = Field(..., min_length=1, description="Why this alternative is suggested.")


class UserInsight(BaseModel):
    """Insight personalized for the user's specific health profile."""
    
    model_config = ConfigDict(str_strip_whitespace=True)
    
    impact: str = Field(..., description="Positive, Negative, or Neutral")
    title: str = Field(..., description="Short title like 'Peanut Allergy Warning'")
    description: str = Field(..., description="Detailed explanation of the impact.")


class ScoreRuleApplication(BaseModel):
    """Single deterministic scoring adjustment applied by Python."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ingredient: str = Field(..., min_length=1, description="Ingredient or conflict label.")
    category: str = Field(..., min_length=1, description="Rule category applied.")
    points: int = Field(..., description="Point delta applied to base score.")
    reason: str = Field("", description="Short rationale for this adjustment.")


class ScoreBreakdown(BaseModel):
    """Audit trail showing how Python computed health_score."""

    base_score: int = Field(100, description="Starting base score before rules.")
    applied_rules: list[ScoreRuleApplication] = Field(
        default_factory=list,
        description="Deductions and bonuses applied by Python.",
    )
    unscored_ingredients: list[str] = Field(
        default_factory=list,
        description="Input ingredients omitted from LLM categorization (0 pts).",
    )
    raw_total: int = Field(..., description="Unclamped score total.")
    final_score: int = Field(..., ge=1, le=100, description="Clamped final health score.")
    allergy_risk_override: bool = Field(
        False,
        description="True when a direct allergy match forced risk_level to High.",
    )


class AnalysisResult(BaseModel):
    """Structured output from the analysis pipeline."""

    model_config = ConfigDict(str_strip_whitespace=True)

    health_score: int = Field(
        ...,
        ge=1,
        le=100,
        description="Overall health score from 1 (worst) to 100 (best).",
    )
    risk_level: Literal["Low", "Medium", "High"] = Field(
        ...,
        description="Qualitative risk band.",
    )
    issues: list[IngredientIssue] = Field(
        default_factory=list,
        description="Problematic ingredients or concerns.",
    )
    good_ingredients: list[GoodIngredient] = Field(
        default_factory=list,
        description="Ingredients with positive attributes.",
    )
    alternatives: list[Alternative] = Field(
        default_factory=list,
        description="Suggested alternatives.",
    )
    user_insights: list[UserInsight] = Field(
        default_factory=list,
        description="Personalized insights based on user profile.",
    )
    sources_used: list[str] = []
    summary: str = Field(..., min_length=1, description="Short narrative summary of the analysis.")
    score_breakdown: ScoreBreakdown | None = Field(
        default=None,
        description="Deterministic Python score audit breakdown.",
    )


class AnalyzeResponse(BaseModel):
    """API response wrapping analysis output and optional scan linkage."""

    analysis: AnalysisResult = Field(..., description="Full structured analysis.")
    product_name: str | None = Field(None, description="Resolved or user-provided product name.")
    scan_id: uuid.UUID | None = Field(
        None,
        description="Persisted scan row id, if the analysis was stored.",
    )
