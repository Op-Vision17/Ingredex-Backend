# Ingredex Deterministic Scoring Evaluation Report

* **Generated:** 2027-01-01 17:33:05 +0530
* **Dataset:** `ingredex-backend/tests/eval_dataset.json` (**36 unique requests**)
* **Task Log:** `ingredex-backend/tests/eval_progress.log`
* **Raw Results:** `ingredex-backend/tests/eval_results.json`
* **Total Wall Time:** `261.2s`
* **Scoring Mode:** LLM categorization (`ingredient_classifications` + `profile_conflicts`) → **Python deterministic scoring** (`app/ai/scorer.py`, base `100`, clamp `1–100`, thresholds `75 / 45`, allergy forces `risk_level="High"` without score cap)

---

## Executive Summary

| Metric | Result | Rate |
| :--- | :---: | :---: |
| **Strict Overall Pass** | 25/36 | 69.4% |
| **Pydantic Schema Valid (`AnalysisResult`)** | 35/36 | 97.2% |
| **Deterministic Math Verified (Python Audit)** | 35/36 | 97.2% |
| **Risk Tier Match** | 30/36 | 83.3% |
| **Score Within Expected Range** | 29/36 | 80.6% |
| **Allergy Override (`risk_level="High"`)** | 4/5 | 80.0% |
| **Allergy Flag (`allergy_risk_override=True`)** | 4/5 | 80.0% |
| **Consistency Pairs: Identical Cache Key** | 4/4 | 100.0% |
| **Consistency Pairs: Identical Risk Tier** | 4/4 | 100.0% |
| **Consistency Pairs: Exact Score Match** | 3/4 | 75.0% |
| **LLM Fallback Errors** | 0/36 | 0.0% |
| **Numeric Score Leak (`X/100`) in Text** | 0/36 | None |
| **Total Unscored Ingredients (Omitted by LLM)** | 0 | across 0 cases |

### Latency Stats

| Min | Median | Average | P95 | Max |
| :---: | :---: | :---: | :---: | :---: |
| `2.15s` | `4.47s` | `7.26s` | `20.60s` | `45.98s` |

---

## Consistency Pairs (Analysis Cache Bypassed)

| Pair ID | Cases | Health Score (A vs B) | Risk Tier (A vs B) | Same `v2:` Cache Key | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `pair_order_1` | `eval_001` vs `eval_002` | `56` vs `56` (diff `0`) | `Medium` vs `Medium` | `Yes` | **PASS** |
| `pair_synonym_1` | `eval_003` vs `eval_004` | `32` vs `26` (diff `6`) | `High` vs `High` | `Yes` | **WARN** |
| `pair_format_1` | `eval_005` vs `eval_006` | `100` vs `100` (diff `0`) | `Low` vs `Low` | `Yes` | **PASS** |
| `pair_dedupe_1` | `eval_007` vs `eval_008` | `70` vs `70` (diff `0`) | `Medium` vs `Medium` | `Yes` | **PASS** |

---

## Results by Category Group

| Group | Cases | Strict Pass | Risk Match | Score In Range | Math Verified |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `consistency_pairs` | 8 | 6/8 | 6/8 | 8/8 | 8/8 |
| `wholesome` | 4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `moderate_indian` | 4 | 2/4 | 3/4 | 3/4 | 4/4 |
| `moderate_international` | 2 | 1/2 | 1/2 | 1/2 | 2/2 |
| `high_risk_additives` | 5 | 4/5 | 5/5 | 4/5 | 5/5 |
| `allergy_override` | 5 | 2/5 | 4/5 | 2/5 | 4/5 |
| `profile_conflicts` | 5 | 3/5 | 4/5 | 4/5 | 5/5 |
| `edge_cases` | 3 | 3/3 | 3/3 | 3/3 | 3/3 |

---

## Unscored Ingredients Audit (`0` pts)

No ingredients were omitted by the LLM across all 36 requests.

---

## Failed / Out-of-Range Cases (Detailed Diagnosis)

- **`eval_007` — Instant Noodles Seasoning (Single)** (`consistency_dedupe_pair_a`): Got score **`70`** (expected `[70, 90]`), risk **`Medium`** (expected `Low`). Applied rules: `palm oil:moderate(-10), monosodium glutamate:moderate(-10), salt:moderate(-10)`.
- **`eval_008` — Instant Noodles Seasoning (Duplicates)** (`consistency_dedupe_pair_b`): Got score **`70`** (expected `[70, 90]`), risk **`Medium`** (expected `Low`). Applied rules: `palm oil:moderate(-10), monosodium glutamate:moderate(-10), salt:moderate(-10)`.
- **`eval_014` — Instant Masala Noodles** (`moderate_indian`): Got score **`79`** (expected `[55, 80]`), risk **`Low`** (expected `Medium`). Applied rules: `palm oil:moderate(-10), iodised salt:mild(-4), acidity regulator (501(i)):mild(-4), emulsifier (451(i)):mild(-4), monosodium glutamate:moderate(-10), preservative (ins 211):mild(-4), spices:beneficial(+5), garlic powder:beneficial(+5), turmeric:beneficial(+5)`.
- **`eval_015` — Chocolate Cream Biscuits** (`moderate_indian`): Got score **`48`** (expected `[50, 78]`), risk **`Medium`** (expected `Medium`). Applied rules: `refined wheat flour:moderate(-10), refined sugar:moderate(-10), palm oil:moderate(-10), cocoa solids:mild(-4), invert sugar syrup:moderate(-10), emulsifier (ins 471):mild(-4), iodised salt:mild(-4)`.
- **`eval_018` — Commercial White Sandwich Bread** (`moderate_international`): Got score **`33`** (expected `[45, 70]`), risk **`High`** (expected `Medium`). Applied rules: `refined wheat flour:moderate(-10), sugar:moderate(-10), vegetable oil:moderate(-10), iodised salt:mild(-4), emulsifier (ins 471):mild(-4), potassium bromate:harmful(-25), calcium propionate:mild(-4)`.
- **`eval_020` — Synthetic Orange Fizzy Soda** (`high_risk_additives`): Got score **`22`** (expected `[25, 50]`), risk **`High`** (expected `High`). Applied rules: `sugar:moderate(-10), acidity regulator (ins 330):mild(-4), sodium benzoate (ins 211):mild(-4), tartrazine:harmful(-25), bha:harmful(-25), artificial orange flavor:moderate(-10)`.
- **`eval_024` — Oats & Roasted Peanut Bar** (`allergy_override`): Got score **`95`** (expected `[70, 88]`), risk **`High`** (expected `High`). Applied rules: `whole grain oats:beneficial(+5), roasted peanuts:beneficial(+5), almonds:beneficial(+5), flax seeds:beneficial(+5), cinnamon:beneficial(+5), roasted peanuts:allergy_conflict(-30)`.
- **`eval_025` — Whey Protein Isolate Shake** (`allergy_override`): Got score **`81`** (expected `[60, 80]`), risk **`High`** (expected `High`). Applied rules: `whey protein isolate:beneficial(+5), cocoa powder:beneficial(+5), oats:beneficial(+5), sunflower lecithin:mild(-4), whey protein isolate:allergy_conflict(-30)`.
- **`eval_026` — Whole Grain Digestive Cookie** (`allergy_override`): Got score **`0`** (expected `[60, 85]`), risk **`Timeout`** (expected `High`). Applied rules: `none`.
- **`eval_029` — Salted Sev Bhujia** (`profile_conflicts`): Got score **`76`** (expected `[45, 78]`), risk **`Low`** (expected `Medium`). Applied rules: `chickpea flour:beneficial(+5), palm oil:moderate(-10), iodised salt:mild(-4), red chilli:beneficial(+5), turmeric:beneficial(+5), black pepper:beneficial(+5), asafoetida:beneficial(+5), High sodium conflicts with your hypertension:condition_conflict(-20), High sodium content violates your low sodium diet goal:diet_violation(-15)`.
- **`eval_030` — Honey Frosted Breakfast Cereal** (`profile_conflicts`): Got score **`1`** (expected `[10, 44]`), risk **`High`** (expected `High`). Applied rules: `refined wheat flour:moderate(-10), refined sugar:harmful(-25), high fructose corn syrup:harmful(-25), maltodextrin:moderate(-10), iodised salt:mild(-4), High sugar content for Type 2 Diabetes:condition_conflict(-20), Violates low glycemic and no added sugar goals:diet_violation(-15)`.

---

## Full Per-Case Results (36/36)

| ID | Group | Product | Score (Raw) | Exp Range | Risk (Exp) | Unscored | Latency | Status | Notes |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `eval_001` | `consistency_order_pair_a` | Masala Oats Cookie (Order A) | `56` (`raw 56`) | `[55,68]` | `Medium` (exp `Medium`) | `0` | `4.11s` | **PASS** | ok |
| `eval_002` | `consistency_order_pair_b` | Masala Oats Cookie (Order B - Shuffled) | `56` (`raw 56`) | `[55,68]` | `Medium` (exp `Medium`) | `0` | `3.12s` | **PASS** | ok |
| `eval_003` | `consistency_synonym_pair_a` | Savory Crackers (Shorthand) | `32` (`raw 32`) | `[20,50]` | `High` (exp `High`) | `0` | `17.64s` | **PASS** | ok |
| `eval_004` | `consistency_synonym_pair_b` | Savory Crackers (Canonical) | `26` (`raw 26`) | `[20,50]` | `High` (exp `High`) | `0` | `2.62s` | **PASS** | ok |
| `eval_005` | `consistency_format_pair_a` | Spiced Almond Mix (Clean) | `100` (`raw 116`) | `[90,100]` | `Low` (exp `Low`) | `0` | `2.71s` | **PASS** | ok |
| `eval_006` | `consistency_format_pair_b` | Spiced Almond Mix (Noisy OCR) | `100` (`raw 116`) | `[90,100]` | `Low` (exp `Low`) | `0` | `2.16s` | **PASS** | ok |
| `eval_007` | `consistency_dedupe_pair_a` | Instant Noodles Seasoning (Single) | `70` (`raw 70`) | `[70,90]` | `Medium` (exp `Low`) | `0` | `2.71s` | **FAIL** | risk!=exp(Low) |
| `eval_008` | `consistency_dedupe_pair_b` | Instant Noodles Seasoning (Duplicates) | `70` (`raw 70`) | `[70,90]` | `Medium` (exp `Low`) | `0` | `2.15s` | **FAIL** | risk!=exp(Low) |
| `eval_009` | `wholesome` | Plain Rolled Oats | `100` (`raw 115`) | `[95,100]` | `Low` (exp `Low`) | `0` | `2.93s` | **PASS** | ok |
| `eval_010` | `wholesome` | Classic Roasted Makhana | `100` (`raw 125`) | `[85,100]` | `Low` (exp `Low`) | `0` | `2.76s` | **PASS** | ok |
| `eval_011` | `wholesome` | Natural Unsweetened Peanut Butter | `100` (`raw 101`) | `[90,100]` | `Low` (exp `Low`) | `0` | `2.60s` | **PASS** | ok |
| `eval_012` | `wholesome` | Mixed Lentil & Seed Chikki | `100` (`raw 125`) | `[95,100]` | `Low` (exp `Low`) | `0` | `4.17s` | **PASS** | ok |
| `eval_013` | `moderate_indian` | Classic Salted Potato Chips | `91` (`raw 91`) | `[75,92]` | `Low` (exp `Low`) | `0` | `2.59s` | **PASS** | ok |
| `eval_014` | `moderate_indian` | Instant Masala Noodles | `79` (`raw 79`) | `[55,80]` | `Low` (exp `Medium`) | `0` | `4.69s` | **FAIL** | risk!=exp(Medium) |
| `eval_015` | `moderate_indian` | Chocolate Cream Biscuits | `48` (`raw 48`) | `[50,78]` | `Medium` (exp `Medium`) | `0` | `3.93s` | **FAIL** | score∉[50,78] |
| `eval_016` | `moderate_indian` | Packaged Mango Fruit Drink | `37` (`raw 37`) | `[25,50]` | `High` (exp `High`) | `0` | `7.24s` | **PASS** | ok |
| `eval_017` | `moderate_international` | Zero Sugar Cola | `68` (`raw 68`) | `[50,82]` | `Medium` (exp `Medium`) | `0` | `3.69s` | **PASS** | ok |
| `eval_018` | `moderate_international` | Commercial White Sandwich Bread | `33` (`raw 33`) | `[45,70]` | `High` (exp `Medium`) | `0` | `3.18s` | **FAIL** | risk!=exp(Medium); score∉[45,70] |
| `eval_019` | `high_risk_additives` | Neon Sour Gummy Candy | `1` (`raw -64`) | `[1,15]` | `High` (exp `High`) | `0` | `4.25s` | **PASS** | ok |
| `eval_020` | `high_risk_additives` | Synthetic Orange Fizzy Soda | `22` (`raw 22`) | `[25,50]` | `High` (exp `High`) | `0` | `3.89s` | **FAIL** | score∉[25,50] |
| `eval_021` | `high_risk_additives` | Processed Smoked Chicken Sausage | `11` (`raw 11`) | `[1,35]` | `High` (exp `High`) | `0` | `5.51s` | **PASS** | ok |
| `eval_022` | `high_risk_additives` | Ultra-Processed Shortening Pastry | `1` (`raw -120`) | `[1,5]` | `High` (exp `High`) | `0` | `5.65s` | **PASS** | ok |
| `eval_023` | `high_risk_additives` | Instant Blue Rasam Soup Mix | `1` (`raw -23`) | `[1,15]` | `High` (exp `High`) | `0` | `7.07s` | **PASS** | ok |
| `eval_024` | `allergy_override` | Oats & Roasted Peanut Bar | `95` (`raw 95`) | `[70,88]` | `High` (exp `High`) | `0` | `6.37s` | **FAIL** | score∉[70,88] |
| `eval_025` | `allergy_override` | Whey Protein Isolate Shake | `81` (`raw 81`) | `[60,80]` | `High` (exp `High`) | `0` | `20.60s` | **FAIL** | score∉[60,80] |
| `eval_026` | `allergy_override` | Whole Grain Digestive Cookie | `0` (`raw -`) | `[60,85]` | `Timeout` (exp `High`) | `0` | `45.98s` | **FAIL** | Case timed out after 45s (likely CrewAI fallback hang after 503/429); risk!=exp(High); score∉[60,85]; allergy_override_miss; not_clamped_100; not_clamped_1 |
| `eval_027` | `allergy_override` | Crunchy Almond Granola | `80` (`raw 80`) | `[65,90]` | `High` (exp `High`) | `0` | `5.15s` | **PASS** | ok |
| `eval_028` | `allergy_override` | Milk & Wheat Bakery Bun | `25` (`raw 25`) | `[15,45]` | `High` (exp `High`) | `0` | `19.17s` | **PASS** | ok |
| `eval_029` | `profile_conflicts` | Salted Sev Bhujia | `76` (`raw 76`) | `[45,78]` | `Low` (exp `Medium`) | `0` | `5.02s` | **FAIL** | risk!=exp(Medium) |
| `eval_030` | `profile_conflicts` | Honey Frosted Breakfast Cereal | `1` (`raw -9`) | `[10,44]` | `High` (exp `High`) | `0` | `6.39s` | **FAIL** | score∉[10,44] |
| `eval_031` | `profile_conflicts` | Crispy Fried Murukku | `21` (`raw 21`) | `[15,44]` | `High` (exp `High`) | `0` | `6.44s` | **PASS** | ok |
| `eval_032` | `profile_conflicts` | Creamy Milk Chocolate Bar | `55` (`raw 55`) | `[45,78]` | `Medium` (exp `Medium`) | `0` | `6.50s` | **PASS** | ok |
| `eval_033` | `profile_conflicts` | Savory Sprouted Dal Oats Bowl | `100` (`raw 140`) | `[95,100]` | `Low` (exp `Low`) | `0` | `4.79s` | **PASS** | ok |
| `eval_034` | `edge_cases` | Fortified Oat Milk (Benign Chemical Names) | `85` (`raw 85`) | `[85,100]` | `Low` (exp `Low`) | `0` | `6.62s` | **PASS** | ok |
| `eval_035` | `edge_cases` | Long Packaged Masala Mixture (20+ Ingredients) | `100` (`raw 139`) | `[70,100]` | `Low` (exp `Low`) | `0` | `24.20s` | **PASS** | ok |
| `eval_036` | `edge_cases` | Minimal Oat Porridge | `100` (`raw 101`) | `[95,100]` | `Low` (exp `Low`) | `0` | `2.60s` | **PASS** | ok |
