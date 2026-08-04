"""Phase 2 STEP 3-4: ベースライン計測(ruri-v3-310m + FAISS、リランカーなし)。

コーパスは data/chunks.json の全チャンク(条文本体・解説・記入例)。
使い方: python scripts/eval_baseline.py [--exclude q001,q002,...]
  --exclude: 独立検証で完全一致しなかった問題ID(計測から除外)
"""
import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
QUERY_PREFIX = "検索クエリ: "
DOC_PREFIX = "検索文書: "
KS = (1, 3, 5, 10)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", default="")
    args = ap.parse_args()
    excluded = set(x for x in args.exclude.split(",") if x)

    chunks = json.load(open(ROOT / "data" / "chunks.json", encoding="utf-8"))
    qs = json.load(open(ROOT / "data" / "eval_set.json", encoding="utf-8"))

    model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
    doc_vecs = model.encode([DOC_PREFIX + c["text"] for c in chunks],
                            normalize_embeddings=True)
    index = faiss.IndexFlatIP(doc_vecs.shape[1])
    index.add(np.asarray(doc_vecs, dtype="float32"))
    print(f"コーパス: 全{len(chunks)}チャンク(条文本体・解説・記入例)")

    normal = [q for q in qs if q["difficulty"] != "rejection"]
    rejection = [q for q in qs if q["difficulty"] == "rejection"]
    target = [q for q in normal if q["id"] not in excluded]
    print(f"通常質問{len(normal)}問中、除外{len(normal) - len(target)}問 → 母数{len(target)}問")

    q_vecs = model.encode([QUERY_PREFIX + q["question"] for q in target + rejection],
                          normalize_embeddings=True)
    scores, ids = index.search(np.asarray(q_vecs, dtype="float32"), 10)

    # --- STEP 3: 通常質問の指標 ---
    hits_at = {k: 0 for k in KS}
    rr_sum = 0.0
    by_diff = defaultdict(lambda: [0, 0])
    by_cat = defaultdict(lambda: [0, 0])
    failures = []
    normal_top_scores = []
    for qi, q in enumerate(target):
        expected = set(q["expected_chunks"])
        ranked = [chunks[i]["chunk_id"] for i in ids[qi]]
        normal_top_scores.append(float(scores[qi][0]))
        rank = next((r + 1 for r, cid in enumerate(ranked) if cid in expected), None)
        if rank:
            rr_sum += 1.0 / rank
            for k in KS:
                if rank <= k:
                    hits_at[k] += 1
        hit5 = rank is not None and rank <= 5
        by_diff[q["difficulty"]][0] += hit5
        by_diff[q["difficulty"]][1] += 1
        by_cat[q["category"]][0] += hit5
        by_cat[q["category"]][1] += 1
        if not hit5:
            failures.append({
                "id": q["id"], "question": q["question"],
                "expected": sorted(expected), "rank": rank,
                "top5": [
                    {"chunk_id": chunks[i]["chunk_id"],
                     "article": chunks[i]["article_num"],
                     "heading": chunks[i]["article_heading"],
                     "kind": chunks[i]["kind"],
                     "score": round(float(scores[qi][r]), 4)}
                    for r, i in enumerate(ids[qi][:5])
                ],
            })

    n = len(target)
    print("\n== STEP 3: ベースライン指標 ==")
    for k in KS:
        print(f"Recall@{k}: {hits_at[k]}/{n} = {hits_at[k] / n:.3f}")
    print(f"MRR: {rr_sum / n:.3f}")
    print("\n難易度別 Recall@5:")
    for d in ("easy", "medium", "hard"):
        h, t = by_diff[d]
        print(f"  {d}: {h}/{t} = {h / t:.3f}" if t else f"  {d}: 対象なし")
    print("\nカテゴリ別 Recall@5:")
    for cat in sorted(by_cat):
        h, t = by_cat[cat]
        print(f"  {cat}: {h}/{t}")

    print(f"\n== 失敗分析対象(Recall@5で不正解): {len(failures)}問 ==")
    for f in failures:
        print(f"\n[{f['id']}] {f['question']}  期待: {f['expected']} "
              f"(正解の実順位: {f['rank'] or '10位圏外'})")
        for r, t in enumerate(f["top5"]):
            print(f"  {r + 1}. {t['chunk_id']} 第{t['article']}条({t['heading']}) "
                  f"[{t['kind']}] {t['score']}")
    with open(ROOT / "data" / "baseline_failures.json", "w", encoding="utf-8") as fp:
        json.dump(failures, fp, ensure_ascii=False, indent=1)

    # --- STEP 4: 棄却質問の観察 ---
    print("\n== STEP 4: 棄却質問の観察(上位3件) ==")
    rej_top_scores = []
    for qi, q in enumerate(rejection):
        gi = len(target) + qi
        rej_top_scores.append(float(scores[gi][0]))
        tops = ", ".join(
            f"第{chunks[i]['article_num']}条[{chunks[i]['kind'][:2]}]{scores[gi][r]:.4f}"
            for r, i in enumerate(ids[gi][:3]))
        print(f"[{q['id']}] {q['question']}\n   {tops}")

    def stats(xs):
        return f"平均{statistics.mean(xs):.4f} / 最大{max(xs):.4f} / 最小{min(xs):.4f}"

    print("\ntop1スコア分布の比較:")
    print(f"  通常質問({len(normal_top_scores)}問): {stats(normal_top_scores)}")
    print(f"  棄却質問({len(rej_top_scores)}問): {stats(rej_top_scores)}")


if __name__ == "__main__":
    main()
