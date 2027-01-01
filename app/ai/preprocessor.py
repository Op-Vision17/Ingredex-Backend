"""Ingredient list normalization and cache-key hashing."""

from __future__ import annotations

import hashlib
import re

# Common label shorthand → canonical name for consistent analysis and caching.
_SYNONYMS: dict[str, str] = {
    "msg": "monosodium glutamate",
    "e621": "monosodium glutamate",
    "e330": "citric acid",
    "hfcs": "high fructose corn syrup",
    "tbhq": "tertiary butylhydroquinone",
}

_ALLERGEN_FOOTER_RE = re.compile(
    r"(?:^|[\.\n\r;])\s*(?:allergen(?:s|\s+info(?:rmation)?|\s+advice)?\s*[:\-]?\s*)?(?:may\s+contain|contains)\s*[:\-]?\s*([^\.\n\r]+)",
    flags=re.IGNORECASE,
)

_FOOTNOTE_RE = re.compile(
    r"\*\s*used\s+as\s+[^\.]+(?:\.|$)",
    flags=re.IGNORECASE,
)

_PERCENT_PAREN_RE = re.compile(r"\(\s*\d+(?:\.\d+)?\s*%\s*\)")
_LEADING_GROUP_RE = re.compile(
    r"^(?:seasoning|flavouring|flavoring|spices?\s+mix|coating|batter|filling|masala)\s*\(\s*",
    flags=re.IGNORECASE,
)


def extract_allergen_declarations(raw: str) -> list[str]:
    """Extract allergen declaration text from trailing 'CONTAINS ...' / 'MAY CONTAIN ...' footers."""
    declarations: list[str] = []
    seen: set[str] = set()
    for match in _ALLERGEN_FOOTER_RE.finditer(raw or ""):
        clause = match.group(1).strip(" .;:()")
        if not clause:
            continue
        for part in re.split(r"[,;/]+|\band\b", clause, flags=re.IGNORECASE):
            cleaned = re.sub(r"\s+", " ", part).strip(" .;:()*").lower()
            if cleaned and len(cleaned) >= 2 and cleaned not in seen:
                seen.add(cleaned)
                declarations.append(cleaned)
    return declarations


def _strip_footer_declarations(raw: str) -> str:
    """Remove footnote disclaimers and trailing allergen declarations before splitting ingredients."""
    s = _FOOTNOTE_RE.sub(" ", raw)
    # Remove trailing 'CONTAINS ...' / 'MAY CONTAIN ...' clauses from the ingredient list body.
    s = _ALLERGEN_FOOTER_RE.sub(" ", s)
    return s.strip()


def _split_ingredients(raw: str) -> list[str]:
    """Split on comma, semicolon, or newline."""
    parts = re.split(r"[,;\n\r]+", raw)
    return [p for p in parts if p.strip()]


def _strip_parenthetical_content(token: str) -> str:
    """
    Remove percentage notes like '(60.0%)' and non-numeric parenthetical notes,
    while preserving INS/E-number codes like 'color (150c)'.
    """
    s = _PERCENT_PAREN_RE.sub("", token)

    def repl(match):
        inner = match.group(0)
        if any(char.isdigit() for char in inner):
            return inner
        return ""

    s = re.sub(r"\([^)]*\)", repl, s)
    return s.strip()


_CONVERSATIONAL_KEYWORDS = {
    "user", "analyze", "image", "locate", "transcribe", "readable", "label",
    "bottle", "looking", "crop", "zoom", "blurry", "sample", "dense", "actually",
    "wait", "think", "extract", "contains:", "ingredients:", "ingredient list",
}


def _is_invalid_ingredient_token(t: str) -> bool:
    """Check if token is conversational text, markdown noise, or meta commentary."""
    if not t or len(t) < 2 or len(t) > 90:
        return True
    if t.startswith("<") or t.endswith(">"):
        return True
    if re.match(r"^(?:step|\d+\.|\*|\-)\s*", t):
        return True
    # If token contains multiple conversational keywords or looks like a full English sentence
    words = set(re.findall(r"\b[a-z]{3,}\b", t.lower()))
    if len(words.intersection(_CONVERSATIONAL_KEYWORDS)) >= 2:
        return True
    if t.lower().startswith("the user") or t.lower().startswith("i need") or t.lower().startswith("let's"):
        return True
    return False


def normalize_ingredients(raw: str) -> list[str]:
    """
    Split, clean, lowercase, dedupe, and map synonyms to canonical names.
    Safely strips OCR reasoning debris, footnotes, percentage tags, and trailing
    allergen footer declarations (extract those separately via extract_allergen_declarations).

    Returns a stable ordered list (first-seen order preserved).
    """
    # Strip leading common prefixes and trailing allergen/footnote footers.
    cleaned_raw = re.sub(r"^(?:ingredients?|contains?|composition?)\s*[:\-]\s*", "", raw.strip(), flags=re.IGNORECASE)
    cleaned_raw = _strip_footer_declarations(cleaned_raw)

    seen: set[str] = set()
    out: list[str] = []
    for part in _split_ingredients(cleaned_raw):
        # Strip markdown bolding / bullets / leading asterisks
        t = re.sub(r"^[\*\-\d\.\s]+", "", part).strip()
        t = t.replace("**", "").replace("__", "").strip()
        t = _strip_parenthetical_content(t)
        # Unwrap broken group prefixes caused by splitting inside parentheses (e.g. 'seasoning (iodized salt')
        t = _LEADING_GROUP_RE.sub("", t).strip()
        # Drop unmatched parentheses/brackets left after splitting compound lists (e.g. '{', '}', '[', ']')
        for open_ch, close_ch in (("(", ")"), ("[", "]"), ("{", "}")):
            if open_ch in t and close_ch not in t:
                t = t.replace(open_ch, " ")
            elif close_ch in t and open_ch not in t:
                t = t.replace(close_ch, " ")
        # Strip outer wrapper prefixes like 'emulsifier(s) ' or 'choco crème ' left before compound brackets
        t = re.sub(r"^(?:emulsifiers?|raising\s+agents?|colours?|colors?)\s+", "", t, flags=re.IGNORECASE).strip()
        # Handle inline 'X AND Y' trailing connectors like 'garlic powder and flavour enhancer (ins 508)'
        t = re.sub(r"^and\s+", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(r"\s+", " ", t).strip(" .,;:()[]{}").lower()
        if _is_invalid_ingredient_token(t):
            continue
        t = _SYNONYMS.get(t, t)
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out[:35]



def ingredients_to_string(ingredients: list[str]) -> str:
    """Join normalized ingredients for LLM prompts."""
    return ", ".join(ingredients)


def compute_ingredients_hash(ingredients: list[str]) -> str:
    """
    Deterministic cache key: sort, join, MD5.

    Same logical set of ingredients → same hash regardless of input order.
    """
    canonical = sorted(ingredients)
    joined = ",".join(canonical)
    return hashlib.md5(joined.encode("utf-8")).hexdigest()


def compute_analysis_cache_key(ingredients: list[str], health_profile: dict | None = None) -> str:
    """
    Compute a versioned cache key that combines ingredient hash with health profile hash.

    This prevents cross-user personalization cache poisoning and isolates entries
    when the deterministic scoring version changes.
    """
    import json
    ing_hash = compute_ingredients_hash(ingredients)
    if not health_profile:
        return f"v4:{ing_hash}:default"
    profile_str = json.dumps(health_profile, sort_keys=True)
    profile_hash = hashlib.md5(profile_str.encode("utf-8")).hexdigest()
    return f"v4:{ing_hash}:{profile_hash}"

