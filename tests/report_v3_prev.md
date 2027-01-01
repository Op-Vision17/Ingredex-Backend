# Ingredex Deterministic Scoring Evaluation Report

* **Generated:** 2027-01-01 17:43:37 +0530
* **Dataset:** `ingredex-backend/tests/eval_dataset.json` (**36 unique requests**)
* **Task Log:** `ingredex-backend/tests/eval_progress.log`
* **Raw Results:** `ingredex-backend/tests/eval_results.json`
* **Total Wall Time:** `123.0s`
* **Scoring Mode:** LLM categorization (`ingredient_classifications` + `profile_conflicts`) → **Python deterministic scoring** (`app/ai/scorer.py`, base `100`, clamp `1–100`, thresholds `75 / 45`, allergy forces `risk_level="High"` without score cap)

---

## Executive Summary

| Metric | Result | Rate |
| :--- | :---: | :---: |
| **Strict Overall Pass** | 28/36 | 77.8% |
| **Pydantic Schema Valid (`AnalysisResult`)** | 36/36 | 100.0% |
| **Deterministic Math Verified (Python Audit)** | 36/36 | 100.0% |
| **Risk Tier Match** | 33/36 | 91.7% |
| **Score Within Expected Range** | 28/36 | 77.8% |
| **Allergy Override (`risk_level="High"`)** | 5/5 | 100.0% |
| **Allergy Flag (`allergy_risk_override=True`)** | 5/5 | 100.0% |
| **Consistency Pairs: Identical Cache Key** | 4/4 | 100.0% |
| **Consistency Pairs: Identical Risk Tier** | 4/4 | 100.0% |
| **Consistency Pairs: Exact Score Match** | 4/4 | 100.0% |
| **LLM Fallback Errors** | 0/36 | 0.0% |
| **Numeric Score Leak (`X/100`) in Text** | 0/36 | None |
| **Total Unscored Ingredients (Omitted by LLM)** | 0 | across 0 cases |

### Latency Stats

| Min | Median | Average | P95 | Max |
| :---: | :---: | :---: | :---: | :---: |
| `1.82s` | `2.75s` | `3.42s` | `6.09s` | `17.50s` |

---

## Consistency Pairs (Analysis Cache Bypassed)

| Pair ID | Cases | Health Score (A vs B) | Risk Tier (A vs B) | Same `v3:` Cache Key | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `pair_order_1` | `eval_001` vs `eval_002` | `56` vs `56` (diff `0`) | `Medium` vs `Medium` | `Yes` | **PASS** |
| `pair_synonym_1` | `eval_003` vs `eval_004` | `22` vs `22` (diff `0`) | `High` vs `High` | `Yes` | **PASS** |
| `pair_format_1` | `eval_005` vs `eval_006` | `100` vs `100` (diff `0`) | `Low` vs `Low` | `Yes` | **PASS** |
| `pair_dedupe_1` | `eval_007` vs `eval_008` | `66` vs `66` (diff `0`) | `Medium` vs `Medium` | `Yes` | **PASS** |

---

## Results by Category Group

| Group | Cases | Strict Pass | Risk Match | Score In Range | Math Verified |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `consistency_pairs` | 8 | 6/8 | 6/8 | 6/8 | 8/8 |
| `wholesome` | 4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `moderate_indian` | 4 | 2/4 | 4/4 | 2/4 | 4/4 |
| `moderate_international` | 2 | 1/2 | 1/2 | 1/2 | 2/2 |
| `high_risk_additives` | 5 | 5/5 | 5/5 | 5/5 | 5/5 |
| `allergy_override` | 5 | 4/5 | 5/5 | 4/5 | 5/5 |
| `profile_conflicts` | 5 | 4/5 | 5/5 | 4/5 | 5/5 |
| `edge_cases` | 3 | 2/3 | 3/3 | 2/3 | 3/3 |

---

## Unscored Ingredients Audit (`0` pts)

No ingredients were omitted by the LLM across all 36 requests.

---

## Failed / Out-of-Range Cases (Detailed Diagnosis)

- **`eval_007` — Instant Noodles Seasoning (Single)** (`consistency_dedupe_pair_a`): Got score **`66`** (expected `[70, 90]`), risk **`Medium`** (expected `Low`). Applied rules: `wheat flour:moderate(-10), palm oil:moderate(-10), monosodium glutamate:moderate(-10), salt:mild(-4)`.
- **`eval_008` — Instant Noodles Seasoning (Duplicates)** (`consistency_dedupe_pair_b`): Got score **`66`** (expected `[70, 90]`), risk **`Medium`** (expected `Low`). Applied rules: `wheat flour:moderate(-10), palm oil:moderate(-10), monosodium glutamate:moderate(-10), salt:mild(-4)`.
- **`eval_014` — Instant Masala Noodles** (`moderate_indian`): Got score **`50`** (expected `[55, 80]`), risk **`Medium`** (expected `Medium`). Applied rules: `refined wheat flour:moderate(-10), palm oil:moderate(-10), iodised salt:mild(-4), wheat gluten:mild(-4), acidity regulator (501(i)):mild(-4), emulsifier (451(i)):mild(-4), monosodium glutamate:moderate(-10), preservative (ins 211):mild(-4)`.
- **`eval_015` — Chocolate Cream Biscuits** (`moderate_indian`): Got score **`49`** (expected `[50, 78]`), risk **`Medium`** (expected `Medium`). Applied rules: `refined wheat flour:moderate(-10), refined sugar:moderate(-10), palm oil:moderate(-10), cocoa solids:beneficial(+5), invert sugar syrup:moderate(-10), emulsifier (ins 471):mild(-4), raising agents:mild(-4), iodised salt:mild(-4), artificial vanilla flavor:mild(-4)`.
- **`eval_018` — Commercial White Sandwich Bread** (`moderate_international`): Got score **`33`** (expected `[45, 70]`), risk **`High`** (expected `Medium`). Applied rules: `refined wheat flour:moderate(-10), sugar:moderate(-10), vegetable oil:moderate(-10), iodised salt:mild(-4), emulsifier (ins 471):mild(-4), potassium bromate:harmful(-25), calcium propionate:mild(-4)`.
- **`eval_028` — Milk & Wheat Bakery Bun** (`allergy_override`): Got score **`1`** (expected `[15, 45]`), risk **`High`** (expected `High`). Applied rules: `wheat flour:moderate(-10), milk powder:moderate(-10), whole eggs:beneficial(+5), butter:moderate(-10), sugar:moderate(-10), wheat flour:allergy_conflict(-30), milk powder:allergy_conflict(-30), butter:allergy_conflict(-30)`.
- **`eval_030` — Honey Frosted Breakfast Cereal** (`profile_conflicts`): Got score **`6`** (expected `[10, 44]`), risk **`High`** (expected `High`). Applied rules: `refined wheat flour:moderate(-10), refined sugar:moderate(-10), high fructose corn syrup:harmful(-25), maltodextrin:moderate(-10), iodised salt:mild(-4), High sugar and refined carbs for Type 2 Diabetes:condition_conflict(-20), Contains added sugar and high glycemic ingredients violating your no added sugar and low glycemic goals:diet_violation(-15)`.
- **`eval_034` — Fortified Oat Milk (Benign Chemical Names)** (`edge_cases`): Got score **`81`** (expected `[85, 100]`), risk **`Low`** (expected `Low`). Applied rules: `whole oats:beneficial(+5), ascorbic acid:mild(-4), riboflavin:mild(-4), mixed tocopherols:mild(-4), beta-carotene:mild(-4), citric acid:mild(-4), sea salt:mild(-4)`.

---

## Full Per-Case Results (36/36)

| ID | Group | Product | Score (Raw) | Exp Range | Risk (Exp) | Unscored | Latency | Status | Notes |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `eval_001` | `consistency_order_pair_a` | Masala Oats Cookie (Order A) | `56` (`raw 56`) | `[55,68]` | `Medium` (exp `Medium`) | `0` | `17.50s` | **PASS** | ok |
| `eval_002` | `consistency_order_pair_b` | Masala Oats Cookie (Order B - Shuffled) | `56` (`raw 56`) | `[55,68]` | `Medium` (exp `Medium`) | `0` | `2.77s` | **PASS** | ok |
| `eval_003` | `consistency_synonym_pair_a` | Savory Crackers (Shorthand) | `22` (`raw 22`) | `[20,50]` | `High` (exp `High`) | `0` | `2.28s` | **PASS** | ok |
| `eval_004` | `consistency_synonym_pair_b` | Savory Crackers (Canonical) | `22` (`raw 22`) | `[20,50]` | `High` (exp `High`) | `0` | `3.05s` | **PASS** | ok |
| `eval_005` | `consistency_format_pair_a` | Spiced Almond Mix (Clean) | `100` (`raw 106`) | `[90,100]` | `Low` (exp `Low`) | `0` | `1.96s` | **PASS** | ok |
| `eval_006` | `consistency_format_pair_b` | Spiced Almond Mix (Noisy OCR) | `100` (`raw 106`) | `[90,100]` | `Low` (exp `Low`) | `0` | `2.13s` | **PASS** | ok |
| `eval_007` | `consistency_dedupe_pair_a` | Instant Noodles Seasoning (Single) | `66` (`raw 66`) | `[70,90]` | `Medium` (exp `Low`) | `0` | `2.08s` | **FAIL** | risk!=exp(Low); score∉[70,90] |
| `eval_008` | `consistency_dedupe_pair_b` | Instant Noodles Seasoning (Duplicates) | `66` (`raw 66`) | `[70,90]` | `Medium` (exp `Low`) | `0` | `2.51s` | **FAIL** | risk!=exp(Low); score∉[70,90] |
| `eval_009` | `wholesome` | Plain Rolled Oats | `100` (`raw 110`) | `[95,100]` | `Low` (exp `Low`) | `0` | `2.18s` | **PASS** | ok |
| `eval_010` | `wholesome` | Classic Roasted Makhana | `91` (`raw 91`) | `[85,100]` | `Low` (exp `Low`) | `0` | `2.77s` | **PASS** | ok |
| `eval_011` | `wholesome` | Natural Unsweetened Peanut Butter | `100` (`raw 101`) | `[90,100]` | `Low` (exp `Low`) | `0` | `1.82s` | **PASS** | ok |
| `eval_012` | `wholesome` | Mixed Lentil & Seed Chikki | `100` (`raw 110`) | `[95,100]` | `Low` (exp `Low`) | `0` | `2.14s` | **PASS** | ok |
| `eval_013` | `moderate_indian` | Classic Salted Potato Chips | `91` (`raw 91`) | `[75,92]` | `Low` (exp `Low`) | `0` | `2.28s` | **PASS** | ok |
| `eval_014` | `moderate_indian` | Instant Masala Noodles | `50` (`raw 50`) | `[55,80]` | `Medium` (exp `Medium`) | `0` | `3.30s` | **FAIL** | score∉[55,80] |
| `eval_015` | `moderate_indian` | Chocolate Cream Biscuits | `49` (`raw 49`) | `[50,78]` | `Medium` (exp `Medium`) | `0` | `2.81s` | **FAIL** | score∉[50,78] |
| `eval_016` | `moderate_indian` | Packaged Mango Fruit Drink | `37` (`raw 37`) | `[25,50]` | `High` (exp `High`) | `0` | `2.39s` | **PASS** | ok |
| `eval_017` | `moderate_international` | Zero Sugar Cola | `54` (`raw 54`) | `[50,82]` | `Medium` (exp `Medium`) | `0` | `2.62s` | **PASS** | ok |
| `eval_018` | `moderate_international` | Commercial White Sandwich Bread | `33` (`raw 33`) | `[45,70]` | `High` (exp `Medium`) | `0` | `2.74s` | **FAIL** | risk!=exp(Medium); score∉[45,70] |
| `eval_019` | `high_risk_additives` | Neon Sour Gummy Candy | `1` (`raw -64`) | `[1,15]` | `High` (exp `High`) | `0` | `2.74s` | **PASS** | ok |
| `eval_020` | `high_risk_additives` | Synthetic Orange Fizzy Soda | `28` (`raw 28`) | `[25,50]` | `High` (exp `High`) | `0` | `2.44s` | **PASS** | ok |
| `eval_021` | `high_risk_additives` | Processed Smoked Chicken Sausage | `1` (`raw 1`) | `[1,35]` | `High` (exp `High`) | `0` | `3.02s` | **PASS** | ok |
| `eval_022` | `high_risk_additives` | Ultra-Processed Shortening Pastry | `1` (`raw -120`) | `[1,5]` | `High` (exp `High`) | `0` | `2.75s` | **PASS** | ok |
| `eval_023` | `high_risk_additives` | Instant Blue Rasam Soup Mix | `1` (`raw -23`) | `[1,15]` | `High` (exp `High`) | `0` | `2.82s` | **PASS** | ok |
| `eval_024` | `allergy_override` | Oats & Roasted Peanut Bar | `80` (`raw 80`) | `[70,88]` | `High` (exp `High`) | `0` | `2.21s` | **PASS** | ok |
| `eval_025` | `allergy_override` | Whey Protein Isolate Shake | `62` (`raw 62`) | `[60,80]` | `High` (exp `High`) | `0` | `1.99s` | **PASS** | ok |
| `eval_026` | `allergy_override` | Whole Grain Digestive Cookie | `62` (`raw 62`) | `[60,85]` | `High` (exp `High`) | `0` | `2.10s` | **PASS** | ok |
| `eval_027` | `allergy_override` | Crunchy Almond Granola | `70` (`raw 70`) | `[65,90]` | `High` (exp `High`) | `0` | `2.84s` | **PASS** | ok |
| `eval_028` | `allergy_override` | Milk & Wheat Bakery Bun | `1` (`raw -25`) | `[15,45]` | `High` (exp `High`) | `0` | `2.30s` | **FAIL** | score∉[15,45] |
| `eval_029` | `profile_conflicts` | Salted Sev Bhujia | `56` (`raw 56`) | `[45,78]` | `Medium` (exp `Medium`) | `0` | `6.18s` | **PASS** | ok |
| `eval_030` | `profile_conflicts` | Honey Frosted Breakfast Cereal | `6` (`raw 6`) | `[10,44]` | `High` (exp `High`) | `0` | `4.86s` | **FAIL** | score∉[10,44] |
| `eval_031` | `profile_conflicts` | Crispy Fried Murukku | `16` (`raw 16`) | `[15,44]` | `High` (exp `High`) | `0` | `4.80s` | **PASS** | ok |
| `eval_032` | `profile_conflicts` | Creamy Milk Chocolate Bar | `51` (`raw 51`) | `[45,78]` | `Medium` (exp `Medium`) | `0` | `5.26s` | **PASS** | ok |
| `eval_033` | `profile_conflicts` | Savory Sprouted Dal Oats Bowl | `100` (`raw 115`) | `[95,100]` | `Low` (exp `Low`) | `0` | `2.77s` | **PASS** | ok |
| `eval_034` | `edge_cases` | Fortified Oat Milk (Benign Chemical Names) | `81` (`raw 81`) | `[85,100]` | `Low` (exp `Low`) | `0` | `4.92s` | **FAIL** | score∉[85,100] |
| `eval_035` | `edge_cases` | Long Packaged Masala Mixture (20+ Ingredients) | `80` (`raw 80`) | `[70,100]` | `Low` (exp `Low`) | `0` | `6.09s` | **PASS** | ok |
| `eval_036` | `edge_cases` | Minimal Oat Porridge | `100` (`raw 101`) | `[95,100]` | `Low` (exp `Low`) | `0` | `3.56s` | **PASS** | ok |
