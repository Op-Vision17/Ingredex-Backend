"""Live evaluation runner for Ingredex's 36-case eval_dataset.json.

Runs every request through normalization -> web search context -> run_analysis
(bypassing the analysis result cache so consistency pairs truly test the LLM
+ deterministic Python scorer), logs live progress to both stdout and
tests/eval_progress.log, persists incremental results to tests/eval_results.json,
and generates C:/VISION/Ingredex/report.md.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.chdir(BACKEND_DIR)

# Load .env before importing app settings if needed
from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env")

from app.ai.crew import run_analysis
from app.ai.preprocessor import compute_analysis_cache_key, normalize_ingredients
from app.ai.scorer import BASE_SCORE, LOW_RISK_THRESHOLD, MEDIUM_RISK_THRESHOLD
from app.schemas.analysis import AnalysisResult
from app.services.web_search_service import web_search_service

TESTS_DIR = Path(__file__).resolve().parent
DATASET_PATH = TESTS_DIR / "eval_dataset.json"
PROGRESS_LOG_PATH = TESTS_DIR / "eval_progress.log"
RESULTS_JSON_PATH = TESTS_DIR / "eval_results.json"
REPORT_MD_PATH = REPO_ROOT / "report.md"


def log_progress(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with PROGRESS_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()


def verify_deterministic_math(analysis: dict[str, Any]) -> tuple[bool, str]:
    bd = analysis.get("score_breakdown")
    if not isinstance(bd, dict):
        return False, "Missing score_breakdown"
    applied = bd.get("applied_rules") or []
    raw_expected = BASE_SCORE + sum(int(r.get("points", 0)) for r in applied)
    clamped_expected = max(1, min(100, raw_expected))

    if bd.get("raw_total") != raw_expected:
        return False, f"raw_total mismatch: got {bd.get('raw_total')}, expected {raw_expected}"
    if bd.get("final_score") != clamped_expected or analysis.get("health_score") != clamped_expected:
        return (
            False,
            f"final_score mismatch: got {analysis.get('health_score')}, expected {clamped_expected}",
        )

    allergy_override = bool(bd.get("allergy_risk_override"))
    if allergy_override:
        expected_risk = "High"
    elif clamped_expected >= LOW_RISK_THRESHOLD:
        expected_risk = "Low"
    elif clamped_expected >= MEDIUM_RISK_THRESHOLD:
        expected_risk = "Medium"
    else:
        expected_risk = "High"

    if analysis.get("risk_level") != expected_risk:
        return False, f"risk_level mismatch: got {analysis.get('risk_level')}, expected {expected_risk}"
    return True, "ok"


def evaluate_case_checks(case: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    expected = case.get("expected", {})
    score = result["health_score"]
    risk = result["risk_level"]
    bd = result.get("score_breakdown") or {}
    summary = str(result.get("summary", ""))

    is_fallback = "Automated analysis could not be completed" in summary
    math_ok, math_msg = verify_deterministic_math(result)

    lo, hi = expected.get("expected_score_range", [1, 100])
    score_in_range = lo <= score <= hi
    risk_match = risk == expected.get("expected_risk_level") if "expected_risk_level" in expected else True

    allergy_expected = expected.get("expected_allergy_risk_override")
    if allergy_expected is not None:
        allergy_ok = bool(bd.get("allergy_risk_override")) == bool(allergy_expected)
    else:
        allergy_ok = True

    clamp_max_ok = (score == 100) if expected.get("should_clamp_at_max") else True
    clamp_min_ok = (score == 1) if expected.get("should_clamp_at_min") else True

    # Overall strict pass (schema + math + no fallback + risk + score range + allergy + clamps)
    passed = (
        not is_fallback
        and math_ok
        and score_in_range
        and risk_match
        and allergy_ok
        and clamp_max_ok
        and clamp_min_ok
    )

    return {
        "passed": passed,
        "is_fallback": is_fallback,
        "math_ok": math_ok,
        "math_msg": math_msg,
        "score_in_range": score_in_range,
        "expected_range": [lo, hi],
        "risk_match": risk_match,
        "expected_risk": expected.get("expected_risk_level"),
        "allergy_ok": allergy_ok,
        "clamp_max_ok": clamp_max_ok,
        "clamp_min_ok": clamp_min_ok,
    }


def generate_markdown_report(
    dataset: dict[str, Any],
    records: list[dict[str, Any]],
    total_elapsed: float,
) -> str:
    total = len(records)
    passed_count = sum(1 for r in records if r["checks"]["passed"])
    schema_ok_count = sum(1 for r in records if r["schema_valid"])
    math_ok_count = sum(1 for r in records if r["checks"]["math_ok"])
    fallback_count = sum(1 for r in records if r["checks"]["is_fallback"])
    risk_ok_count = sum(1 for r in records if r["checks"]["risk_match"])
    range_ok_count = sum(1 for r in records if r["checks"]["score_in_range"])

    latencies = [r["elapsed_sec"] for r in records if r["elapsed_sec"] > 0]
    avg_lat = statistics.mean(latencies) if latencies else 0.0
    med_lat = statistics.median(latencies) if latencies else 0.0
    p95_lat = sorted(latencies)[int(0.95 * (len(latencies) - 1))] if latencies else 0.0
    min_lat = min(latencies) if latencies else 0.0
    max_lat = max(latencies) if latencies else 0.0

    # Consistency pairs
    pairs: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        pid = r.get("pair_id")
        if pid:
            pairs.setdefault(pid, []).append(r)

    pair_rows: list[str] = []
    pair_exact_score = 0
    pair_exact_risk = 0
    pair_cache_same = 0
    for pid, items in pairs.items():
        if len(items) < 2:
            continue
        a, b = items[0], items[1]
        score_diff = abs(a["health_score"] - b["health_score"])
        same_score = score_diff == 0
        same_risk = a["risk_level"] == b["risk_level"]
        same_key = a["cache_key"] == b["cache_key"]
        if same_score:
            pair_exact_score += 1
        if same_risk:
            pair_exact_risk += 1
        if same_key:
            pair_cache_same += 1
        status_icon = "PASS" if (same_score and same_risk and same_key) else ("WARN" if same_risk else "FAIL")
        pair_rows.append(
            f"| `{pid}` | `{a['id']}` vs `{b['id']}` | `{a['health_score']}` vs `{b['health_score']}` (diff `{score_diff}`) | `{a['risk_level']}` vs `{b['risk_level']}` | `{'Yes' if same_key else 'No'}` | **{status_icon}** |"
        )

    # Group summary
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        grp = r["group"]
        if grp.startswith("consistency_"):
            grp = "consistency_pairs"
        groups.setdefault(grp, []).append(r)

    group_rows: list[str] = []
    for grp, items in groups.items():
        g_pass = sum(1 for x in items if x["checks"]["passed"])
        g_risk = sum(1 for x in items if x["checks"]["risk_match"])
        g_range = sum(1 for x in items if x["checks"]["score_in_range"])
        g_math = sum(1 for x in items if x["checks"]["math_ok"])
        group_rows.append(
            f"| `{grp}` | {len(items)} | {g_pass}/{len(items)} | {g_risk}/{len(items)} | {g_range}/{len(items)} | {g_math}/{len(items)} |"
        )

    # Allergy subset
    allergy_cases = [r for r in records if r["group"] == "allergy_override"]
    allergy_high = sum(1 for r in allergy_cases if r["risk_level"] == "High")
    allergy_flag = sum(1 for r in allergy_cases if (r.get("score_breakdown") or {}).get("allergy_risk_override"))

    # Unscored ingredients audit
    unscored_rows: list[str] = []
    total_unscored = 0
    for r in records:
        unscored = (r.get("score_breakdown") or {}).get("unscored_ingredients") or []
        if unscored:
            total_unscored += len(unscored)
            unscored_rows.append(f"| `{r['id']}` | {r['product_name']} | {len(unscored)} | {', '.join(unscored)} |")

    # Numeric score leakage check inside summary/descriptions
    import re
    score_leak_cases = []
    for r in records:
        text = str(r.get("summary", "")) + " " + " ".join(
            str(u.get("description", "")) for u in (r.get("user_insights") or [])
        )
        if re.search(r"\b\d{1,3}\s*/\s*100\b", text):
            score_leak_cases.append(r["id"])

    # Full per-case table
    case_rows: list[str] = []
    for r in records:
        c = r["checks"]
        lo, hi = c["expected_range"]
        unscored_n = len((r.get("score_breakdown") or {}).get("unscored_ingredients") or [])
        raw_t = (r.get("score_breakdown") or {}).get("raw_total", "-")
        status = "PASS" if c["passed"] else "FAIL"
        notes = []
        if c["is_fallback"]:
            notes.append("fallback")
        if not c["math_ok"]:
            notes.append(c["math_msg"])
        if not c["risk_match"]:
            notes.append(f"risk!=exp({c['expected_risk']})")
        if not c["score_in_range"]:
            notes.append(f"score∉[{lo},{hi}]")
        if not c["allergy_ok"]:
            notes.append("allergy_override_miss")
        if not c["clamp_max_ok"]:
            notes.append("not_clamped_100")
        if not c["clamp_min_ok"]:
            notes.append("not_clamped_1")
        note_str = "; ".join(notes) if notes else "ok"
        case_rows.append(
            f"| `{r['id']}` | `{r['group']}` | {r['product_name']} | `{r['health_score']}` (`raw {raw_t}`) | `[{lo},{hi}]` | `{r['risk_level']}` (exp `{c['expected_risk']}`) | `{unscored_n}` | `{r['elapsed_sec']:.2f}s` | **{status}** | {note_str} |"
        )

    # Failure / observation bullets
    failed_records = [r for r in records if not r["checks"]["passed"]]
    failure_lines = []
    for r in failed_records:
        c = r["checks"]
        applied_str = ", ".join(
            f"{a['ingredient']}:{a['category']}({a['points']:+d})"
            for a in ((r.get("score_breakdown") or {}).get("applied_rules") or [])
        )
        failure_lines.append(
            f"- **`{r['id']}` — {r['product_name']}** (`{r['group']}`): "
            f"Got score **`{r['health_score']}`** (expected `[{c['expected_range'][0]}, {c['expected_range'][1]}]`), "
            f"risk **`{r['risk_level']}`** (expected `{c['expected_risk']}`). "
            f"Applied rules: `{applied_str or 'none'}`."
        )

    generated_at = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    report = f"""# Ingredex Deterministic Scoring Evaluation Report

* **Generated:** {generated_at}
* **Dataset:** `ingredex-backend/tests/eval_dataset.json` (**{total} unique requests**)
* **Task Log:** `ingredex-backend/tests/eval_progress.log`
* **Raw Results:** `ingredex-backend/tests/eval_results.json`
* **Total Wall Time:** `{total_elapsed:.1f}s`
* **Scoring Mode:** LLM categorization (`ingredient_classifications` + `profile_conflicts`) → **Python deterministic scoring** (`app/ai/scorer.py`, base `100`, clamp `1–100`, thresholds `75 / 45`, allergy forces `risk_level="High"` without score cap)

---

## Executive Summary

| Metric | Result | Rate |
| :--- | :---: | :---: |
| **Strict Overall Pass** | {passed_count}/{total} | {passed_count/total*100:.1f}% |
| **Pydantic Schema Valid (`AnalysisResult`)** | {schema_ok_count}/{total} | {schema_ok_count/total*100:.1f}% |
| **Deterministic Math Verified (Python Audit)** | {math_ok_count}/{total} | {math_ok_count/total*100:.1f}% |
| **Risk Tier Match** | {risk_ok_count}/{total} | {risk_ok_count/total*100:.1f}% |
| **Score Within Expected Range** | {range_ok_count}/{total} | {range_ok_count/total*100:.1f}% |
| **Allergy Override (`risk_level="High"`)** | {allergy_high}/{len(allergy_cases)} | {allergy_high/len(allergy_cases)*100 if allergy_cases else 0:.1f}% |
| **Allergy Flag (`allergy_risk_override=True`)** | {allergy_flag}/{len(allergy_cases)} | {allergy_flag/len(allergy_cases)*100 if allergy_cases else 0:.1f}% |
| **Consistency Pairs: Identical Cache Key** | {pair_cache_same}/{len(pairs)} | {pair_cache_same/len(pairs)*100 if pairs else 0:.1f}% |
| **Consistency Pairs: Identical Risk Tier** | {pair_exact_risk}/{len(pairs)} | {pair_exact_risk/len(pairs)*100 if pairs else 0:.1f}% |
| **Consistency Pairs: Exact Score Match** | {pair_exact_score}/{len(pairs)} | {pair_exact_score/len(pairs)*100 if pairs else 0:.1f}% |
| **LLM Fallback Errors** | {fallback_count}/{total} | {fallback_count/total*100:.1f}% |
| **Numeric Score Leak (`X/100`) in Text** | {len(score_leak_cases)}/{total} | {', '.join(score_leak_cases) if score_leak_cases else 'None'} |
| **Total Unscored Ingredients (Omitted by LLM)** | {total_unscored} | across {len(unscored_rows)} cases |

### Latency Stats

| Min | Median | Average | P95 | Max |
| :---: | :---: | :---: | :---: | :---: |
| `{min_lat:.2f}s` | `{med_lat:.2f}s` | `{avg_lat:.2f}s` | `{p95_lat:.2f}s` | `{max_lat:.2f}s` |

---

## Consistency Pairs (Analysis Cache Bypassed)

| Pair ID | Cases | Health Score (A vs B) | Risk Tier (A vs B) | Same `v3:` Cache Key | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
{chr(10).join(pair_rows)}

---

## Results by Category Group

| Group | Cases | Strict Pass | Risk Match | Score In Range | Math Verified |
| :--- | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(group_rows)}

---

## Unscored Ingredients Audit (`0` pts)

{("| Case ID | Product | Count | Ingredients |" + chr(10) + "| :--- | :--- | :---: | :--- |" + chr(10) + chr(10).join(unscored_rows)) if unscored_rows else "No ingredients were omitted by the LLM across all 36 requests."}

---

## Failed / Out-of-Range Cases (Detailed Diagnosis)

{chr(10).join(failure_lines) if failure_lines else "All 36 cases passed every strict check!"}

---

## Full Per-Case Results (36/36)

| ID | Group | Product | Score (Raw) | Exp Range | Risk (Exp) | Unscored | Latency | Status | Notes |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
{chr(10).join(case_rows)}
"""
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true", help="Resume from existing eval_results.json")
    parser.add_argument("--case-timeout", type=float, default=45.0, help="Hard timeout per case (seconds)")
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    total = len(cases)

    records: list[dict[str, Any]] = []
    done_ids: set[str] = set()
    if args.resume and RESULTS_JSON_PATH.exists():
        records = json.loads(RESULTS_JSON_PATH.read_text(encoding="utf-8"))
        done_ids = {r["id"] for r in records if r.get("schema_valid") and not r.get("checks", {}).get("is_fallback")}
        log_progress(f"RESUMING live evaluation — {len(done_ids)}/{total} already completed.")
    else:
        PROGRESS_LOG_PATH.write_text("", encoding="utf-8")
        log_progress(f"Starting live Ingredex evaluation ({total} cases)...")
    log_progress(f"Progress log: {PROGRESS_LOG_PATH}")

    # Keep only valid non-fallback records if resuming, and re-evaluate checks against current dataset
    if args.resume:
        case_map = {c["id"]: c for c in cases}
        refreshed: list[dict[str, Any]] = []
        for r in records:
            if r["id"] in done_ids and r["id"] in case_map:
                r["checks"] = evaluate_case_checks(case_map[r["id"]], r)
                refreshed.append(r)
        records = refreshed

    t_all_start = time.perf_counter()

    for idx, case in enumerate(cases, start=1):
        cid = case["id"]
        if cid in done_ids:
            continue
        req = case["request"]
        profile = case.get("health_profile")
        product_name = req.get("product_name") or ""
        raw_ingredients = req["ingredients"]

        normalized = normalize_ingredients(raw_ingredients)
        cache_key = compute_analysis_cache_key(normalized, profile)

        log_progress(f"[{idx:02d}/{total}] START {cid} | {product_name} | ings={len(normalized)}")
        t0 = time.perf_counter()
        err_str = ""
        schema_valid = False
        result_dict: dict[str, Any] = {}

        try:
            web_context, sources = web_search_service.fetch_context(normalized)
        except Exception as exc:
            web_context, sources = "", []
            log_progress(f"[{idx:02d}/{total}] WARN  {cid} | Tavily search skipped: {exc}")

        def _invoke() -> dict[str, Any]:
            return run_analysis(
                product_name=product_name,
                ingredients=normalized,
                health_profile=profile,
                web_context=web_context,
                sources=sources,
            )

        executor = ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(_invoke)
            result_dict = future.result(timeout=args.case_timeout)
            validated = AnalysisResult.model_validate(result_dict)
            result_dict = validated.model_dump()
            schema_valid = True
        except FuturesTimeoutError:
            err_str = f"Case timed out after {args.case_timeout:.0f}s (likely CrewAI fallback hang after 503/429)"
            log_progress(f"[{idx:02d}/{total}] TIMEOUT {cid} | {err_str}")
            result_dict = {
                "health_score": 0,
                "risk_level": "Timeout",
                "summary": f"ERROR: {err_str}",
                "user_insights": [],
                "score_breakdown": None,
            }
        except Exception as exc:
            err_str = str(exc)
            log_progress(f"[{idx:02d}/{total}] ERROR {cid} | {exc}")
            result_dict = {
                "health_score": 0,
                "risk_level": "Error",
                "summary": f"ERROR: {exc}",
                "user_insights": [],
                "score_breakdown": None,
            }
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        elapsed = time.perf_counter() - t0
        checks = evaluate_case_checks(case, result_dict) if schema_valid else {
            "passed": False,
            "is_fallback": False,
            "math_ok": False,
            "math_msg": err_str,
            "score_in_range": False,
            "expected_range": case.get("expected", {}).get("expected_score_range", [1, 100]),
            "risk_match": False,
            "expected_risk": case.get("expected", {}).get("expected_risk_level"),
            "allergy_ok": False,
            "clamp_max_ok": False,
            "clamp_min_ok": False,
        }

        record = {
            "id": cid,
            "group": case["group"],
            "pair_id": case.get("pair_id"),
            "product_name": product_name,
            "ingredients_raw": raw_ingredients,
            "ingredients_normalized": normalized,
            "health_profile": profile,
            "cache_key": cache_key,
            "elapsed_sec": round(elapsed, 3),
            "schema_valid": schema_valid,
            "health_score": result_dict.get("health_score"),
            "risk_level": result_dict.get("risk_level"),
            "summary": result_dict.get("summary"),
            "user_insights": result_dict.get("user_insights"),
            "sources_used": result_dict.get("sources_used"),
            "score_breakdown": result_dict.get("score_breakdown"),
            "error": err_str or None,
            "checks": checks,
        }
        records.append(record)

        # Keep records sorted by ID when resuming
        records.sort(key=lambda r: r["id"])
        RESULTS_JSON_PATH.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")

        icon = "PASS" if checks["passed"] else "FAIL"
        bd = result_dict.get("score_breakdown") or {}
        unscored_n = len(bd.get("unscored_ingredients") or [])
        log_progress(
            f"[{idx:02d}/{total}] {icon:4s}  {cid} | score={record['health_score']} "
            f"risk={record['risk_level']} (exp {checks['expected_risk']}, {checks['expected_range']}) "
            f"| math={'OK' if checks['math_ok'] else 'BAD'} | unscored={unscored_n} | {elapsed:.2f}s"
        )

        # Short pause to stay polite with LLM/Tavily rate limits
        if idx < total:
            time.sleep(0.8)

    total_elapsed = sum(r["elapsed_sec"] for r in records)
    report_md = generate_markdown_report(dataset, records, total_elapsed)
    REPORT_MD_PATH.write_text(report_md, encoding="utf-8")

    passed_n = sum(1 for r in records if r["checks"]["passed"])
    log_progress(f"COMPLETE: {passed_n}/{total} strict pass | sum latency={total_elapsed:.1f}s")
    log_progress(f"Report saved to: {REPORT_MD_PATH}")


if __name__ == "__main__":
    main()
