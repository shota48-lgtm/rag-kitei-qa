"""Phase 3: 検索改善の段階的測定。

使い方: python scripts/eval_stage.py --stage <1a|1b|1c|2b|2c|3b|3c|4b>

測定条件(全段階で固定):
- 評価セット: data/eval_set.json の通常質問40問
- 埋め込み: cl-nagoya/ruri-v3-310m + プレフィックス(検索クエリ/検索文書)
- 正解判定: expected_chunks が上位k件に1つでも含まれれば正解
- 指標: Recall@1/3/5/10、MRR、難易度別 Recall@5

段階:
- 1a: ベクトルのみ・全チャンク(ベースライン再現)
- 1b: ベクトルのみ・条文本体のみ
- 1c: ベクトルのみ・条文本体+記入例
- 2b/2c: 種別係数によるスコア重み付け(2b: 1.0/0.9/0.8, 2c: 1.0/0.8/0.6)
- 3b: BM25のみ / 3c: ベクトル+BM25のRRF融合(k=60)
- 4b: 3の最良構成の上位10件をリランカーで再採点(評価専用)
"""
import argparse
import json
import math
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np
import psutil
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
QUERY_PREFIX = "検索クエリ: "
DOC_PREFIX = "検索文書: "
KS = (1, 3, 5, 10)
RRF_K = 60
TOPN = 10

KIND_WEIGHTS = {
    "2b": {"条文本体": 1.0, "記入例": 0.9, "解説": 0.8},
    "2c": {"条文本体": 1.0, "記入例": 0.8, "解説": 0.6},
}


def load_corpus(stage: str) -> list[dict]:
    chunks = json.load(open(ROOT / "data" / "chunks.json", encoding="utf-8"))
    if stage == "1b":
        return [c for c in chunks if c["kind"] == "条文本体"]
    if stage == "1c":
        return [c for c in chunks if c["kind"] in ("条文本体", "記入例")]
    if stage in ("2b", "2c", "3b", "3c", "4b"):
        # STAGE 1 の採用構成 = 1c(条文本体+記入例)。
        # 1b(条文本体のみ)は記入例のみで構成される第51条が構造的に検索不能に
        # なり(q034がrank圏外)、R@5が悪化するため不採用(2026-08-04実測)
        return [c for c in chunks if c["kind"] in ("条文本体", "記入例")]
    return chunks  # 1a


def tokenize_ja(text: str) -> list[str]:
    """BM25用の日本語トークナイザ(Janome。STAGE 3 でPO承認後に使用)。"""
    global _janome
    try:
        _janome
    except NameError:
        from janome.tokenizer import Tokenizer
        _janome = Tokenizer(wakati=True)
    # 記号と空白を除いた表層形
    return [t for t in _janome.tokenize(text) if re.search(r"[一-龥ぁ-んァ-ヶa-zA-Z0-9０-９]", t)]


class BM25:
    def __init__(self, docs_tokens: list[list[str]], k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.N = len(docs_tokens)
        self.doc_len = [len(d) for d in docs_tokens]
        self.avgdl = sum(self.doc_len) / self.N
        self.tf = [defaultdict(int) for _ in docs_tokens]
        df = defaultdict(int)
        for i, d in enumerate(docs_tokens):
            for w in d:
                self.tf[i][w] += 1
            for w in set(d):
                df[w] += 1
        self.idf = {w: math.log((self.N - n + 0.5) / (n + 0.5) + 1) for w, n in df.items()}

    def scores(self, query_tokens: list[str]) -> np.ndarray:
        out = np.zeros(self.N)
        for w in query_tokens:
            if w not in self.idf:
                continue
            idf = self.idf[w]
            for i in range(self.N):
                f = self.tf[i].get(w, 0)
                if f:
                    out[i] += idf * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl))
        return out


def rrf_fuse(rank_lists: list[list[int]], n: int) -> list[int]:
    """RRF: score(d) = Σ 1/(RRF_K + rank_i(d))。rank は1始まり。"""
    score = defaultdict(float)
    for ranks in rank_lists:
        for r, di in enumerate(ranks):
            score[di] += 1.0 / (RRF_K + r + 1)
    return sorted(range(n), key=lambda di: -score[di])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True,
                    choices=["1a", "1b", "1c", "2b", "2c", "3b", "3c", "4b"])
    args = ap.parse_args()
    stage = args.stage

    corpus = load_corpus(stage)
    qs = [q for q in json.load(open(ROOT / "data" / "eval_set.json", encoding="utf-8"))
          if q["difficulty"] != "rejection"]
    print(f"stage={stage} コーパス{len(corpus)}チャンク / 通常質問{len(qs)}問")

    need_vec = stage != "3b"
    need_bm25 = stage in ("3b", "3c", "4b")

    vec_ranks = {}
    if need_vec:
        model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
        doc_vecs = model.encode([DOC_PREFIX + c["text"] for c in corpus],
                                normalize_embeddings=True)
        q_vecs = model.encode([QUERY_PREFIX + q["question"] for q in qs],
                              normalize_embeddings=True)
        sims = np.asarray(q_vecs) @ np.asarray(doc_vecs).T  # 正規化済み=コサイン
        if stage in ("2b", "2c"):
            w = np.array([KIND_WEIGHTS[stage][c["kind"]] for c in corpus])
            sims = sims * w
        for qi in range(len(qs)):
            vec_ranks[qi] = list(np.argsort(-sims[qi]))

    bm25_ranks = {}
    if need_bm25:
        docs_tokens = [tokenize_ja(c["text"]) for c in corpus]
        bm25 = BM25(docs_tokens)
        for qi, q in enumerate(qs):
            s = bm25.scores(tokenize_ja(q["question"]))
            bm25_ranks[qi] = list(np.argsort(-s))

    reranker = None
    rerank_times = []
    if stage == "4b":
        import torch
        from sentence_transformers import CrossEncoder
        reranker = CrossEncoder("cl-nagoya/ruri-v3-reranker-310m", device="cpu")

    results = []
    for qi, q in enumerate(qs):
        if stage == "3b":
            ranked_idx = bm25_ranks[qi]
        elif stage in ("3c", "4b"):
            ranked_idx = rrf_fuse([vec_ranks[qi], bm25_ranks[qi]], len(corpus))
        else:
            ranked_idx = vec_ranks[qi]
        if stage == "4b":
            import torch
            cand = ranked_idx[:TOPN]
            t0 = time.perf_counter()
            with torch.inference_mode():
                sc = reranker.predict([(q["question"], corpus[i]["text"]) for i in cand],
                                      batch_size=1)
            rerank_times.append(time.perf_counter() - t0)
            ranked_idx = [cand[i] for i in np.argsort(-np.asarray(sc))]
        ranked_ids = [corpus[i]["chunk_id"] for i in ranked_idx[:TOPN]]
        expected = set(q["expected_chunks"])
        rank = next((r + 1 for r, cid in enumerate(ranked_ids) if cid in expected), None)
        results.append({
            "id": q["id"], "question": q["question"], "difficulty": q["difficulty"],
            "category": q["category"], "expected": sorted(expected), "rank": rank,
            "top5": [{"chunk_id": corpus[i]["chunk_id"],
                      "article": corpus[i]["article_num"],
                      "heading": corpus[i]["article_heading"],
                      "kind": corpus[i]["kind"]} for i in ranked_idx[:5]],
        })

    n = len(results)
    metrics = {"stage": stage, "corpus_size": len(corpus), "n": n}
    for k in KS:
        metrics[f"recall@{k}"] = round(
            sum(1 for r in results if r["rank"] and r["rank"] <= k) / n, 4)
    metrics["mrr"] = round(
        sum(1 / r["rank"] for r in results if r["rank"]) / n, 4)
    by_diff = defaultdict(lambda: [0, 0])
    for r in results:
        by_diff[r["difficulty"]][0] += bool(r["rank"] and r["rank"] <= 5)
        by_diff[r["difficulty"]][1] += 1
    metrics["recall@5_by_difficulty"] = {
        d: f"{h}/{t}" for d, (h, t) in by_diff.items()}
    if rerank_times:
        metrics["rerank_sec_per_q"] = round(sum(rerank_times) / len(rerank_times), 2)
    metrics["peak_rss_mb"] = round(psutil.Process().memory_info().peak_wset / 1024 / 1024, 1)

    print(json.dumps(metrics, ensure_ascii=False, indent=1))
    out = ROOT / "data" / "stage_results" / f"stage_{stage}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"metrics": metrics, "results": results}, f, ensure_ascii=False, indent=1)
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
