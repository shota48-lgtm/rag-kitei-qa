"""BM25用の日本語トークナイザ(Janome。PO承認 2026-08-04)。

設計(PHASE3_RESULT.md に理由を記録):
1. 品詞フィルタ: 助詞・助動詞・記号を除外(機能語はBM25のノイズになるため)
2. 原形を使用(活用形の揺れ「使えます/使える」を吸収するため)。原形が
   未登録(*)の場合は表層形を使う
3. 数字: 全角数字を半角に正規化(「第２３条」と「第23条」を一致させるため)。
   英字は小文字化。数字トークン自体は保持する(条番号検索を機能させるため)
"""
from __future__ import annotations

from janome.tokenizer import Tokenizer

_Z2H = str.maketrans("０１２３４５６７８９", "0123456789")
_EXCLUDE_POS = ("助詞", "助動詞", "記号")

_tokenizer: Tokenizer | None = None


def tokenize_ja(text: str) -> list[str]:
    global _tokenizer
    if _tokenizer is None:
        _tokenizer = Tokenizer()
    out = []
    for t in _tokenizer.tokenize(text.translate(_Z2H)):
        pos = t.part_of_speech.split(",")[0]
        if pos in _EXCLUDE_POS:
            continue
        base = t.base_form if t.base_form != "*" else t.surface
        base = base.strip().lower()
        if base:
            out.append(base)
    return out
