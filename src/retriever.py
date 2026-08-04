"""検索器(UI非依存の共通ロジック。Streamlit と FastAPI の両方から使う)。

- 事前構築済みインデックス(data/index/)とメタデータを読み込み、
  ruri-v3-310m でクエリを埋め込んで FAISS 検索する
- キャッシュ(モデルの再読み込み防止)は呼び出し側の責務
  (Streamlit は @st.cache_resource、FastAPI は lifespan で1回だけ生成する)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUERY_PREFIX = "検索クエリ: "


class Retriever:
    def __init__(self, root: Path = ROOT):
        import faiss
        from sentence_transformers import SentenceTransformer
        # faiss のC層は全角スペースを含む絶対パスを開けないため(Phase 5aで実測)、
        # cwd をリポジトリルートに移して相対パスで読み込む
        os.chdir(root)
        self.index = faiss.read_index("data/index/kitei.faiss")
        with open("data/index/meta.json", encoding="utf-8") as f:
            self.meta = json.load(f)
        self.model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """上位 top_k 件のチャンクを score 付きで返す。"""
        import numpy as np
        q_vec = self.model.encode([QUERY_PREFIX + query], normalize_embeddings=True)
        scores, ids = self.index.search(np.asarray(q_vec, dtype="float32"), top_k)
        results = []
        for i, s in zip(ids[0], scores[0]):
            c = self.meta[i]
            results.append({
                "chunk_id": c["chunk_id"],
                "article_num": c["article_num"],
                "article_heading": c["article_heading"],
                "text": c["text"],
                "kind": c["kind"],
                "is_example_only": c.get("is_example_only", False),
                "score": float(s),
            })
        return results
