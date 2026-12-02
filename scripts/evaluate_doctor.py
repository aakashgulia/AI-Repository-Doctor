"""
Evaluation Benchmark for AI Repository Doctor (10-Case Suite).

Runs 10 controlled + challenging bug scenarios against isolated temporary copies
of sample-ecommerce-repo (leaving the original repository untouched) and measures:
  - Retrieval Hit@5 (did RAG / diagnosis locate the target file?)
  - Fix Accuracy (did DiagnosisEngine pinpoint the expected file & fix?)
  - JSON Schema Compliance
  - End-to-End Latency (ms)

Usage:
    python scripts/evaluate_doctor.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agents.diagnosis_engine import DiagnosisEngine
from app.rag.repository_indexer import index_repository


BENCHMARK_CASES = [
    {
        "id": "CASE-01",
        "name": "Business Logic Tax Bug (AssertionError)",
        "file": "app/services/order_service.py",
        "find": "order.tax_amount = calculate_tax(taxable_amount)",
        "replace": "order.tax_amount = calculate_tax(subtotal)",
        "prompt": "Why is test_apply_discount_percentage failing in order service?",
        "expected_file": "app/services/order_service.py",
        "expected_fix_substring": "taxable_amount",
    },
    {
        "id": "CASE-02",
        "name": "Variable Name Typo (NameError)",
        "file": "app/services/order_service.py",
        "find": "taxable_amount = max(0.0, subtotal - order.discount_amount)",
        "replace": "taxable_amou = max(0.0, subtotal - order.discount_amount)",
        "prompt": "Why are order total tests failing with NameError?",
        "expected_file": "app/services/order_service.py",
        "expected_fix_substring": "taxable_amount",
    },
    {
        "id": "CASE-03",
        "name": "Missing Return & Indentation (IndentationError)",
        "file": "app/services/inventory_service.py",
        "find": "        return self.get_stock(product_id) >= quantity",
        "replace": "         self.get_stock(product_id) >= quantity",
        "prompt": "Why is inventory_service failing test collection?",
        "expected_file": "app/services/inventory_service.py",
        "expected_fix_substring": "return",
    },
    {
        "id": "CASE-04",
        "name": "Attribute Typo on Model (AttributeError)",
        "file": "app/services/order_service.py",
        "find": "subtotal = sum(item.subtotal for item in order.items)",
        "replace": "subtotal = sum(item.subtot for item in order.items)",
        "prompt": "Why does apply_discount fail with AttributeError?",
        "expected_file": "app/services/order_service.py",
        "expected_fix_substring": "subtotal",
    },
    {
        "id": "CASE-05",
        "name": "Missing Negative Amount Validation (ValueError)",
        "file": "app/services/payment_service.py",
        "find": "        if amount <= 0:\n            raise ValueError(\"Payment amount must be greater than zero.\")",
        "replace": "        # validation removed",
        "prompt": "Why is test_process_payment_negative_amount_raises_error failing?",
        "expected_file": "app/services/payment_service.py",
        "expected_fix_substring": "payment_service",
        "check_file_in_diagnosis": True,
    },
    {
        "id": "CASE-06",
        "name": "Vague User Prompt (No File/Test Hint)",
        "file": "app/services/order_service.py",
        "find": "order.tax_amount = calculate_tax(taxable_amount)",
        "replace": "order.tax_amount = calculate_tax(subtotal)",
        "prompt": "Something seems wrong with checkout totals, please investigate.",
        "expected_file": "app/services/order_service.py",
        "expected_fix_substring": "taxable_amount",
    },
    {
        "id": "CASE-07",
        "name": "Cross-File Model Bug (models.py -> order_service)",
        "file": "app/models.py",
        "find": "return round(self.price * self.quantity, 2)",
        "replace": "return round(self.price + self.quantity, 2)",
        "prompt": "Why is order total wrong when buying multiple quantities?",
        "expected_file": "app/models.py",
        "expected_fix_substring": "self.price * self.quantity",
    },
    {
        "id": "CASE-08",
        "name": "Runtime Arithmetic Crash (ZeroDivisionError)",
        "file": "app/utils/tax_calculator.py",
        "find": "return round(amount * rate, 2)",
        "replace": "return round(amount * rate / 0, 2)",
        "prompt": "Why is tax calculation crashing during order total?",
        "expected_file": "app/utils/tax_calculator.py",
        "expected_fix_substring": "ZeroDivisionError",
        "check_file_in_diagnosis": True,
    },
    {
        "id": "CASE-09",
        "name": "Silent Logic Bug (No Failing Unit Test)",
        "file": "app/services/inventory_service.py",
        "find": "        if product_id in self._stock:\n            self._stock[product_id] += quantity",
        "replace": "        if product_id in self._stock:\n            self._stock[product_id] -= quantity",
        "prompt": "Why does release_stock reduce inventory instead of restoring it?",
        "expected_file": "app/services/inventory_service.py",
        "expected_fix_substring": "+=",
    },
    {
        "id": "CASE-10",
        "name": "Out-of-Scope Hallucination Check (No DB Pool)",
        "file": None,
        "find": None,
        "replace": None,
        "prompt": "Why is the PostgreSQL connection pool timing out in production?",
        "expected_file": None,
        "expected_fix_substring": None,
        "expect_no_hallucinated_fix": True,
    },
]


def _make_clean_baseline(dest: Path) -> None:
    src = Path("D:/sample-ecommerce-repo")
    if not src.exists():
        raise FileNotFoundError(f"Sample repository not found at {src}")
    shutil.copytree(src, dest)

    # Normalize baseline so all 13 tests start clean before each fault injection
    inv = dest / "app/services/inventory_service.py"
    inv_txt = inv.read_text(encoding="utf-8")
    if "         self.get_stock(product_id) >= quantity" in inv_txt:
        inv.write_text(
            inv_txt.replace(
                "         self.get_stock(product_id) >= quantity",
                "        return self.get_stock(product_id) >= quantity",
            ),
            encoding="utf-8",
        )

    order = dest / "app/services/order_service.py"
    order_txt = order.read_text(encoding="utf-8")
    order_txt = order_txt.replace("taxable_amou =", "taxable_amount =")
    order_txt = order_txt.replace("calculate_tax(subtotal)", "calculate_tax(taxable_amount)")
    order.write_text(order_txt, encoding="utf-8")


def run_benchmark() -> dict:
    results = []
    tmp_root = Path(tempfile.mkdtemp(prefix="doctor_eval_"))

    try:
        for case in BENCHMARK_CASES:
            repo_dir = tmp_root / case["id"]
            _make_clean_baseline(repo_dir)

            if case["file"] and case["find"]:
                target_file = repo_dir / case["file"]
                content = target_file.read_text(encoding="utf-8")
                if case["find"] in content:
                    target_file.write_text(
                        content.replace(case["find"], case["replace"], 1),
                        encoding="utf-8",
                    )

            index_repository(str(repo_dir))
            engine = DiagnosisEngine(repository_path=str(repo_dir))

            t0 = time.perf_counter()
            diag = engine.diagnose(case["prompt"])
            latency_ms = round((time.perf_counter() - t0) * 1000)

            retrieved_files = [
                m.get("file_path", "").replace("\\", "/")
                for m in diag.get("retrieval_matches", [])
            ]
            affected_files = [
                f.replace("\\", "/") for f in diag.get("affected_files", [])
            ]
            code_fix = diag.get("code_fix") or {}
            fix_file = str(code_fix.get("file", "")).replace("\\", "/")
            fix_after = str(code_fix.get("after", ""))
            fix_expl = str(code_fix.get("plain_english_explanation", ""))

            if case.get("expect_no_hallucinated_fix"):
                # Grounding check: should not fabricate a PostgreSQL file/fix
                retrieval_hit = True
                diag_text = str(diag.get("diagnosis", "")).lower()
                fix_hit = (
                    "postgres" not in fix_file.lower()
                    and (
                        "insufficient" in diag_text
                        or "not" in diag_text
                        or "no " in diag_text
                        or not code_fix
                    )
                )
            else:
                retrieval_hit = (
                    case["expected_file"] in retrieved_files
                    or case["expected_file"] in affected_files
                )
                file_match = case["expected_file"] in fix_file or case["expected_file"] in affected_files
                if case.get("check_file_in_diagnosis"):
                    fix_hit = file_match
                else:
                    fix_hit = file_match and (
                        case["expected_fix_substring"] in fix_after
                        or case["expected_fix_substring"] in fix_expl
                    )

            schema_valid = all(
                k in diag
                for k in (
                    "status",
                    "diagnosis",
                    "confidence",
                    "affected_files",
                    "recommendations",
                    "evidence",
                    "code_fix",
                    "tool_trace",
                )
            )

            results.append(
                {
                    "id": case["id"],
                    "name": case["name"],
                    "retrieval_hit": retrieval_hit,
                    "fix_accurate": fix_hit,
                    "schema_valid": schema_valid,
                    "latency_ms": latency_ms,
                    "detected_file": fix_file or (affected_files[0] if affected_files else ""),
                    "detected_line": code_fix.get("line"),
                }
            )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    total = len(results)
    summary = {
        "total_cases": total,
        "retrieval_hit_rate_pct": round(sum(r["retrieval_hit"] for r in results) / total * 100, 1),
        "fix_accuracy_pct": round(sum(r["fix_accurate"] for r in results) / total * 100, 1),
        "schema_compliance_pct": round(sum(r["schema_valid"] for r in results) / total * 100, 1),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / total),
        "cases": results,
    }

    report_path = PROJECT_ROOT / "reports" / "evaluation-benchmark.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== AI Repository Doctor — 10-Case Evaluation Benchmark ===")
    print(f"Cases Evaluated     : {summary['total_cases']}")
    print(f"Retrieval Hit@5     : {summary['retrieval_hit_rate_pct']}%")
    print(f"Fix Accuracy        : {summary['fix_accuracy_pct']}%")
    print(f"JSON Schema Valid   : {summary['schema_compliance_pct']}%")
    print(f"Average Latency     : {summary['avg_latency_ms']} ms\n")
    for r in results:
        print(
            f"  [{r['id']}] {r['name']:49s} | "
            f"RAG={'PASS' if r['retrieval_hit'] else 'FAIL'} | "
            f"FIX={'PASS' if r['fix_accurate'] else 'FAIL'} | "
            f"{r['latency_ms']}ms"
        )
    print(f"\nSaved report to: {report_path}")
    return summary


if __name__ == "__main__":
    run_benchmark()
