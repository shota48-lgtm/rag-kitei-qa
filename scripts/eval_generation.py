"""Phase 4 STEP 3: 回答生成と棄却の評価(方式4a / 4b)。

使い方: python scripts/eval_generation.py --mode 4a|4b
- 検索: Phase 3 確定構成(ruri-v3-310m + FAISS、条文本体+記入例102チャンク)、上位k=3
- 全リクエスト間に最低5秒待機(RPM 15 対策)
- 結果は data/stage_results/gen_<mode>.json に保存
"""
import argparse
import json
import sys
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


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["4a", "4b"])
    ap.add_argument("--topk", type=int, default=3)
    ap.add_argument("--tag", default="")
    ap.add_argument("--prompt", default="answer.txt",
                    help="answer系プロンプトファイル名(prompts/配下)")
    args = ap.parse_args()
    TOPK = args.topk

    load_dotenv(ROOT / ".env")
    chunks = [c for c in json.load(open(ROOT / "data" / "chunks.json", encoding="utf-8"))
              if c["kind"] in ("条文本体", "記入例")]
    qs = json.load(open(ROOT / "data" / "eval_set.json", encoding="utf-8"))

    model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
    doc_vecs = model.encode([DOC_PREFIX + c["text"] for c in chunks],
                            normalize_embeddings=True)
    index = faiss.IndexFlatIP(doc_vecs.shape[1])
    index.add(np.asarray(doc_vecs, dtype="float32"))
    q_vecs = model.encode([QUERY_PREFIX + q["question"] for q in qs],
                          normalize_embeddings=True)
    _, ids = index.search(np.asarray(q_vecs, dtype="float32"), TOPK)

    gen = Generator(answer_prompt=args.prompt)
    results = []
    for qi, q in enumerate(qs):
        top = [chunks[i] for i in ids[qi]]
        try:
            out = gen.answer_4a(q["question"], top) if args.mode == "4a" \
                else gen.answer_4b(q["question"], top)
        except Exception as e:  # 429等はそのまま記録(再試行しない)
            out = {"answer": f"ERROR: {e}", "citations": [],
                   "is_rejected": None, "rejection_reason": "api_error"}
        results.append({
            "id": q["id"], "question": q["question"],
            "difficulty": q["difficulty"], "expected_answer": q["answer"],
            "expected_articles": q["expected_articles"],
            "expected_chunks": q["expected_chunks"],
            "retrieved_chunks": [c["chunk_id"] for c in top],
            "retrieved_articles": [c["article_num"] for c in top],
            **out,
        })
        mark = "棄却" if out["is_rejected"] else f"回答(出典{out['citations']})"
        print(f"{q['id']} [{q['difficulty']}] {mark}")

    summary = evaluate(results)
    summary["mode"] = args.mode
    summary["topk"] = TOPK
    summary["total_requests"] = gen.request_count
    summary["requests_per_q"] = round(gen.request_count / len(qs), 2)
    if gen.prompt_tokens:
        summary["prompt_tokens_avg"] = round(
            sum(gen.prompt_tokens) / len(gen.prompt_tokens))
        summary["prompt_tokens_max"] = max(gen.prompt_tokens)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    out_path = ROOT / "data" / "stage_results" / f"gen_{args.mode}{args.tag}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "results": results}, f,
                  ensure_ascii=False, indent=1)
    print(f"saved: {out_path}")


def evaluate(results: list[dict]) -> dict:
    rej = [r for r in results if r["difficulty"] == "rejection"]
    normal = [r for r in results if r["difficulty"] != "rejection"]
    rejected_ok = [r["id"] for r in rej if r["is_rejected"]]
    false_rej = [r["id"] for r in normal if r["is_rejected"]]
    # 出典の正確性(通常質問・非棄却のみ対象)
    cite_overlap, cite_exact, gen_side_err = [], [], []
    for r in normal:
        if r["is_rejected"]:
            continue
        exp, got = set(r["expected_articles"]), set(r["citations"])
        if exp & got:
            cite_overlap.append(r["id"])
        if exp == got:
            cite_exact.append(r["id"])
        retrieved_hit = bool(set(r["expected_chunks"]) & set(r["retrieved_chunks"]))
        if retrieved_hit and not (exp & got):
            gen_side_err.append(r["id"])
    return {
        "rejection_recall": f"{len(rejected_ok)}/{len(rej)}",
        "rejected_ok_ids": rejected_ok,
        "false_rejections": f"{len(false_rej)}/{len(normal)}",
        "false_rejection_ids": false_rej,
        "citation_overlap": f"{len(cite_overlap)}/{len(normal)}",
        "citation_exact": f"{len(cite_exact)}/{len(normal)}",
        "generation_side_errors": gen_side_err,
    }


if __name__ == "__main__":
    main()
