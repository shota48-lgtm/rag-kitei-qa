"""Phase 5c: 評価セット外の入力パターン(頑健性)の測定。

現行構成(4a'、k=5、v1プロンプト、temperature=0)で data/robustness_set.json の
20問を実行し、検索と生成(棄却)を分離して測定する。修正は行わない。
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.generator import Generator  # noqa: E402

QUERY_PREFIX = "検索クエリ: "
DOC_PREFIX = "検索文書: "
TOPK = 5


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv(ROOT / ".env")
    chunks = [c for c in json.load(open(ROOT / "data" / "chunks.json", encoding="utf-8"))
              if c["kind"] in ("条文本体", "記入例")]
    qs = json.load(open(ROOT / "data" / "robustness_set.json", encoding="utf-8"))

    model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
    doc_vecs = model.encode([DOC_PREFIX + c["text"] for c in chunks],
                            normalize_embeddings=True)
    index = faiss.IndexFlatIP(doc_vecs.shape[1])
    index.add(np.asarray(doc_vecs, dtype="float32"))
    q_vecs = model.encode([QUERY_PREFIX + q["question"] for q in qs],
                          normalize_embeddings=True)
    _, ids = index.search(np.asarray(q_vecs, dtype="float32"), TOPK)

    gen = Generator()
    results = []
    for qi, q in enumerate(qs):
        top = [chunks[i] for i in ids[qi]]
        retrieved_arts = [c["article_num"] for c in top]
        retrieval_hit = bool(set(q["expected_articles"]) & set(retrieved_arts))
        out = gen.answer_4a(q["question"], top)
        cite_hit = bool(set(q["expected_articles"]) & set(out["citations"]))
        results.append({**q, "retrieved_articles": retrieved_arts,
                        "retrieval_hit": retrieval_hit,
                        "citation_hit": cite_hit, **out})
        mark = "棄却" if out["is_rejected"] else f"回答(出典{out['citations']})"
        print(f"{q['id']} [{q['category']}] 検索{'○' if retrieval_hit else '×'} {mark}")

    n = len(results)
    by_cat = defaultdict(lambda: {"n": 0, "rej": 0, "ret": 0, "cite": 0})
    for r in results:
        c = by_cat[r["category"]]
        c["n"] += 1
        c["rej"] += r["is_rejected"]
        c["ret"] += r["retrieval_hit"]
        c["cite"] += r["citation_hit"] and not r["is_rejected"]
    summary = {
        "retrieval_hit@5": f"{sum(r['retrieval_hit'] for r in results)}/{n}",
        "false_rejections": f"{sum(r['is_rejected'] for r in results)}/{n}",
        "citation_hit": f"{sum(r['citation_hit'] and not r['is_rejected'] for r in results)}/{n}",
        "by_category": {k: f"検索{v['ret']}/{v['n']} 誤棄却{v['rej']}/{v['n']} 出典{v['cite']}/{v['n']}"
                        for k, v in by_cat.items()},
        "total_requests": gen.request_count,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    with open(ROOT / "data" / "stage_results" / "robustness.json", "w",
              encoding="utf-8") as f:
        json.dump({"summary": summary, "results": results}, f,
                  ensure_ascii=False, indent=1)
    print("\n=== 誤棄却の詳細 ===")
    for r in results:
        if r["is_rejected"]:
            print(f"{r['id']} [{r['category']}] {r['question']}")
            print(f"  検索: {'成功' if r['retrieval_hit'] else '失敗'} {r['retrieved_articles']}")
            print(f"  answer: {r['answer'][:60]}")
            print(f"  理由: {r['rejection_reason'][:120]}")


if __name__ == "__main__":
    main()
