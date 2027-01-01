"""
Centralized Prompt Repository for Ingredex.

Contains all LLM prompts, agent backstories, task descriptions, scoring rules,
citation requirements, format schemas, OCR prompts, and web search templates.
"""

from __future__ import annotations

# ==============================================================================
# Agent Roles, Goals, & Backstories
# ==============================================================================

# ==============================================================================
# Agent Roles, Goals, & Backstories
# ==============================================================================

ANALYZER_ROLE = "Senior Food Toxicologist"
ANALYZER_GOAL = "Categorize every ingredient by health risk tier and identify personalized health-profile conflicts."
ANALYZER_BACKSTORY = """You are an expert food toxicologist. You classify each ingredient into harmful, moderate, mild, beneficial, or neutral based on safety standards (FDA, EFSA, FSSAI) and flag user health-profile conflicts. The backend calculates the final numeric score deterministically from your classifications."""

FORMATTER_ROLE = "Health Data Formatter"
FORMATTER_GOAL = "Format toxicologist findings into schema-compliant JSON."
FORMATTER_BACKSTORY = """You format toxicological evaluations into valid JSON with no markdown wrapping or conversational filler."""


# ==============================================================================
# Task Prompt Construction Helpers
# ==============================================================================

def build_health_context_prompt(health_profile: dict | None = None) -> str:
    """Build personalized user context for conflict detection."""
    if not health_profile:
        return "USER HEALTH PROFILE: None. Evaluate for general safety and leave all profile_conflicts arrays empty."

    allergies = health_profile.get("allergies", [])
    medical_conditions = health_profile.get("medical_conditions", [])
    diet_recommendations = health_profile.get("diet_recommendations", "None")

    return f"""USER PROFILE:
- Allergies: {', '.join(allergies) if allergies else 'None'}
- Conditions: {', '.join(medical_conditions) if medical_conditions else 'None'}
- Goals/Diet: {diet_recommendations}

Flag any direct/derivative allergy matches, medical condition conflicts, diet violations, or goal-supporting ingredients accurately in profile_conflicts. Do NOT calculate numeric penalties; the backend applies deterministic points."""


def build_analyze_task_prompt(
    product_name: str,
    ingredients_str: str,
    health_context: str,
    web_context: str = "",
) -> str:
    """Build the analysis task prompt where LLM categorizes ingredients and Python scores."""
    web_snippet = f"\nSCIENTIFIC EVIDENCE:\n{web_context}" if web_context else ""

    return f"""You are a caring nutritional expert and food safety advisor.

Analyze the food product "{product_name or 'Scanned Product'}" for everyday consumers.

INGREDIENTS LIST:
{ingredients_str}

{health_context}
{web_snippet}

INGREDIENT CATEGORIZATION RULES (classify EVERY ingredient in the list into EXACTLY ONE category):
1. "harmful": Toxic additives & harmful chemicals (e.g. INS 133 / Brilliant Blue, Tartrazine / Yellow 5, Red 40, TBHQ, BHA, BHT, Potassium Bromate, Trans Fats, Hydrogenated Oils, High Fructose Corn Syrup). Do NOT classify plain sugar/refined sugar as harmful.
2. "moderate": Moderate concerns & refined oils/sugars (e.g. Palm / Palmolein Oil, Refined Palmolein, Refined Wheat Flour / Maida, Refined Bleached Sugar, Sugar, Artificial Sweeteners, MSG, Sodium Nitrite, High Saturated Fat).
3. "mild": Mild processing agents & added salts/artificial flavors (e.g. Preservative INS 211, Emulsifier INS 471, Salt / Iodised Salt / Iodized Salt / Sea Salt / Rock Salt, Acidity Regulators, Citric Acid, Artificial/Nature-Identical Flavors). Do NOT classify plain salts as moderate.
4. "beneficial": Substantial wholesome whole foods only (e.g. Whole Pulses/Lentils, Oats, Nuts, Seeds, Unsweetened Cocoa Solids/Powder). Do NOT mark trace spices or seasonings as beneficial.
5. "neutral": Benign everyday base ingredients, vitamins/antioxidants, natural flavours, and trace spices/seasonings (e.g. Water, Potato, Rice Flour, Vinegar, Natural Flavours, Ascorbic Acid, Riboflavin, Tocopherols, Beta-Carotene, Spices, Garlic/Onion/Tomato/Chilli Powder, Asafoetida, Turmeric, Cumin, Coriander, Cardamom, Clove, Cinnamon, Nutmeg).

PROFILE CONFLICT RULES:
- allergy_matches: include ingredients matching the user's allergies (including derivatives like whey for milk allergy).
- condition_conflicts: output at most ONE concise conflict entry per listed medical condition (do NOT split one condition like Diabetes into two separate entries).
- diet_violations: ONLY list ingredients PRESENT in the product that actively violate a restriction (e.g. sugar for low-sugar diet, milk for vegan diet). NEVER log the absence of a recommended food (e.g. NEVER write "lacks dal/pulses/protein/fiber").
- goal_supports: list ingredients present that support the user's positive goals.
- Do NOT include allergen footer lines like "CONTAINS SOY, MILK, WHEAT" inside ingredient_classifications.

IMPORTANT:
- Do NOT calculate a numeric health score or invent a risk tier; the backend computes health_score and risk_level deterministically from your ingredient_classifications and profile_conflicts.
- Do NOT mention numeric scores (like "65/100") inside summary or user_insights descriptions.
- Use scientific evidence (including any negations like "no evidence of toxicity") accurately so you do not misclassify safe ingredients as harmful.

COMMUNICATION RULES:
1. SIMPLE & JARGON-FREE: Write in plain, everyday conversational English. Avoid technical chemistry or medical jargon.
2. SPEAK DIRECTLY TO USER: Always use "you" and "your".
3. SUGGEST 2 HEALTHIER SNACKS: Recommend 2 clean, wholesome alternatives with a simple 1-sentence explanation."""


def build_format_task_prompt(sources: list[dict] | None = None) -> str:
    """Build the output formatting task prompt for the JSON report formatter agent."""
    domains = []
    if sources:
        for s in sources:
            d = s.get("domain", "").strip().lower()
            if d:
                if d.startswith("www."):
                    d = d[4:]
                if d not in domains:
                    domains.append(d)

    if not domains:
        domains = ["ingredex"]

    available_sources_str = ", ".join(f'"{d}"' for d in domains)

    return f"""Format the nutritional analysis into pure, valid JSON matching this exact structure:
{{
  "ingredient_classifications": [
    {{
      "ingredient": "<exact ingredient name from the input list>",
      "category": "<harmful | moderate | mild | beneficial | neutral>",
      "reason": "<brief 1-sentence reason for this tier>"
    }}
  ],
  "profile_conflicts": {{
    "allergy_matches": ["<exact matching ingredient name, or empty list>"],
    "condition_conflicts": ["<concise conflict label, e.g. High salt for hypertension>"],
    "diet_violations": ["<concise diet violation label>"],
    "goal_supports": ["<concise goal support label>"]
  }},
  "issues": [
    {{
      "ingredient": "<exact ingredient name>",
      "risk": "<Medium | High>",
      "reason": "<simple, jargon-free 1-sentence explanation of why it is bad>",
      "source_domain": "<e.g. who.int, fssai.gov.in, or ingredex>"
    }}
  ],
  "good_ingredients": [
    {{
      "ingredient": "<exact ingredient name>",
      "benefit": "<simple 1-sentence explanation of what good nutrient it gives you>",
      "source_domain": "<e.g. fssai.gov.in or ingredex>"
    }}
  ],
  "alternatives": [
    {{
      "name": "<clean healthier snack name>",
      "reason": "<simple 1-sentence reason why it is healthier>"
    }}
  ],
  "user_insights": [
    {{
      "impact": "<Positive | Neutral | Negative>",
      "title": "<concise title for overall or allergy/condition insight>",
      "description": "<clear advice using you/your without mentioning numeric scores>"
    }}
  ],
  "summary": "<2 simple sentences giving the bottom line and practical advice for you, without mentioning numeric scores.>",
  "sources_used": [{available_sources_str}]
}}
Include EVERY ingredient from the ingredients list inside ingredient_classifications. Do NOT wrap with markdown fences. Return pure JSON text only."""



# ==============================================================================
# Service Prompts (OCR & Web Search)
# ==============================================================================

OCR_EXTRACTION_PROMPT = """Transcribe ONLY the verbatim food ingredients list text visible in this packaging image.
Read carefully even if the text is small, slightly tilted, rotated, curved, or zoomed in without the 'Ingredients:' heading.
Do not explain, do not reason, do not add introductory text.
Return 'NO_INGREDIENTS_FOUND' ONLY if there is genuinely no readable food ingredient text anywhere in the image."""

WEB_SEARCH_QUERY_TEMPLATE = "{ingredients} food safety toxicology health effects risks benefits"
