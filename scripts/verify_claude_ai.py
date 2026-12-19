"""10-prompt verification harness for Claude AI recommendations and rule fallback (#15).

Usage:
    ANTHROPIC_API_KEY=sk-ant-... python scripts/verify_claude_ai.py --require-ai
    python scripts/verify_claude_ai.py
"""

import argparse
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import catalog
import recommend

ANKARA = (39.9208, 32.8401)

VERIFICATION_PROMPTS = (
    ("Sessiz çalışma kafesi, priz ve wi-fi olsun", ANKARA),
    ("Yakında kampanyalı bir kafe", ANKARA),
    ("Akşam yemeği için aile dostu restoran", ANKARA),
    ("Uygun fiyatlı öğle yemeği restoranı", None),
    ("Açık alanlı kahveci", ANKARA),
    ("Gece açık eczane", ANKARA),
    ("Nöbetçi eczane arıyorum", None),
    ("Hızlı alışveriş için yakın market", ANKARA),
    ("Otoparklı büyük market", None),
    ("Vegan seçenekli kafe veya restoran", ANKARA),
)


def run_verification(claude=None, require_ai=False):
    valid_ids = {b["id"] for b in catalog.all_businesses()}
    claude_client = claude if claude is not None else recommend.ClaudeRecommender()
    results = []
    failures = []

    for prompt, coords in VERIFICATION_PROMPTS:
        lat, lng = coords if coords else (None, None)
        started = time.perf_counter()
        output = recommend.recommend(prompt, lat, lng, claude_client)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

        recs = output["recommendations"]
        ids = [item["business"]["id"] for item in recs]
        expected_cat = output["category"]["id"] if output["category"] else None

        if len(recs) < 1 or len(ids) != len(set(ids)):
            failures.append(f"Geçersiz öneri sayısı/tekrarı: {prompt!r}")
        if any(bid not in valid_ids for bid in ids):
            failures.append(f"Katalog dışı işletme kimliği döndü: {prompt!r}")
        if expected_cat is not None and any(item["business"]["categoryId"] != expected_cat for item in recs):
            failures.append(f"Kategori dışı işletme döndü: {prompt!r}")
        if require_ai and output["source"] != "ai":
            failures.append(f"AI yerine {output['source']} döndü: {prompt!r}")

        results.append({
            "prompt": prompt,
            "locationShared": coords is not None,
            "source": output["source"],
            "count": len(recs),
            "elapsedMs": elapsed_ms,
            "names": [item["business"]["name"] for item in recs],
        })

    avg_ms = round(statistics.mean(r["elapsedMs"] for r in results), 1) if results else 0.0
    return {"results": results, "averageMs": avg_ms, "failures": failures}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Önersene Claude AI öneri doğrulama betiği (#15)")
    parser.add_argument("--require-ai", action="store_true", help="Tüm yanıtların source='ai' olmasını zorunlu kıl")
    args = parser.parse_args(argv)

    report = run_verification(require_ai=args.require_ai)
    for idx, row in enumerate(report["results"], start=1):
        loc = "konumlu" if row["locationShared"] else "konumsuz"
        print(f"{idx:2d}. [{row['source']}] ({loc}, {row['elapsedMs']} ms) {row['prompt']} -> {', '.join(row['names'])}")
    print(f"\nOrtalama yanıt süresi: {report['averageMs']} ms")
    if report["failures"]:
        print("\nHatalar:", file=sys.stderr)
        for err in report["failures"]:
            print(f" - {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
