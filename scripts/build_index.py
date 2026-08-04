"""検索インデックスの事前構築(開発時のみ実行。デプロイ版は成果物を読み込む)。

Phase 3 確定構成: 条文本体+記入例(102チャンク)を ruri-v3-310m で埋め込み、
FAISS IndexFlatIP(正規化済み内積=コサイン類似度)とメタデータを data/index/ に保存する。
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
DOC_PREFIX = "検索文書: "
OUT_DIR = ROOT / "data" / "index"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    chunks = [c for c in json.load(open(ROOT / "data" / "chunks.json", encoding="utf-8"))
              if c["kind"] in ("条文本体", "記入例")]
    print(f"対象チャンク: {len(chunks)}件(条文本体+記入例)")

    model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
    vecs = model.encode([DOC_PREFIX + c["text"] for c in chunks],
                        normalize_embeddings=True)
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(np.asarray(vecs, dtype="float32"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # faiss のC層はユーザー名の全角スペースを含む絶対パスを開けない
    # (Illegal byte sequence、2026-08-04実測)。cwdをROOTに移し相対パスで渡す
    os.chdir(ROOT)
    faiss.write_index(index, "data/index/kitei.faiss")
    with open(OUT_DIR / "meta.json", "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=1)

    for name in ("kitei.faiss", "meta.json"):
        p = OUT_DIR / name
        digest = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        print(f"{name}: {p.stat().st_size:,} bytes / sha256先頭16={digest}")


if __name__ == "__main__":
    main()
