"""チャンク分割。

方針(Phase 1 CANON):
- 1条=1チャンクを基本とし、条文が1000文字を超える場合は項単位で分割する
- 「前条」を含む条文は、参照先(直前の条)の見出しをチャンク先頭に付与する
  付与形式: 「（関連: 第{N}条 {見出し}）」の1行をテキスト先頭に追加
- 項分割したチャンクが「前項」を含む場合: 「（関連: 第{自条}条 {見出し} 第{K-1}項）」
  (分割しない場合の「前項」は同一チャンク内参照のため付与しない)
- 解説・記入例は除去せず、種別フラグ付きの独立チャンクとする(分割しない)
- 記入例チャンクには is_example_only / example_count / example_index を付与する
  (PO判断 2026-08-04: 例のみで構成される条(22条・51条)は条文本体に昇格させない)
- 記入例チャンクの先頭には「第{N}条（{見出し}）［例{K}（全{M}例中）］」を付与する
  形式の理由: 条見出しを含めることでどの例にヒットしても対象条が分かり、
  例番号と総数を含めることで「複数の選択肢の1つ」であることが本文からも読める
"""
from __future__ import annotations

import re

EXAMPLE_LABEL_RE = re.compile(r"[［\[]例\s*([0-9０-９]+)\s*[］\]]")
_Z2H = str.maketrans("０１２３４５６７８９", "0123456789")
REF_RE = re.compile(r"前[各々]?[0-9０-９一二三]*\s*(条|項)")

SPLIT_THRESHOLD = 1000  # 文字。これを超える条は項単位で分割する

ZENJO = "前条"
ZENKO = "前項"


def _prefix_for(article_num: int, articles_meta: dict[int, str],
                text: str, item_num: int | None, split: bool) -> str:
    parts = []
    if ZENJO in text and (article_num - 1) in articles_meta:
        parts.append(f"（関連: 第{article_num - 1}条 {articles_meta[article_num - 1]}）")
    if split and ZENKO in text and item_num and item_num > 1:
        parts.append(f"（関連: 第{article_num}条 第{item_num - 1}項）")
    return "".join(parts)


def build_chunks(blocks: list[dict]) -> list[dict]:
    """パーサ出力(Block.to_dict のリスト)からチャンクのリストを作る。"""
    articles_meta = {b["article_num"]: b["article_heading"]
                     for b in blocks
                     if b["kind"] == "条文本体" and not b["is_supplementary"]}

    # 条文本体を条ごとに集約(項の出現順を保持)。附則は別名前空間のためキーを分ける
    by_article: dict[tuple[bool, int], list[dict]] = {}
    others: list[dict] = []
    for b in blocks:
        if b["kind"] == "条文本体":
            by_article.setdefault((b["is_supplementary"], b["article_num"]), []).append(b)
        else:
            others.append(b)
    main_articles = {n for (supp, n) in by_article if not supp}

    chunks: list[dict] = []

    def add(chunk_id, b, text, item_num, prefix, *,
            is_example_only=False, example_count=None, example_index=None):
        chunks.append({
            "chunk_id": chunk_id,
            "chapter_num": b["chapter_num"],
            "chapter_title": b["chapter_title"],
            "article_num": b["article_num"],
            "article_heading": b["article_heading"],
            "item_num": item_num,
            "kind": b["kind"],
            "char_count": len(text),
            "text": (prefix + "\n" + text) if prefix else text,
            "has_prev_ref": b["has_prev_ref"],
            "has_beppyo_ref": b["has_beppyo_ref"],
            "is_supplementary": b.get("is_supplementary", False),
            "kind_detail": b.get("kind_detail"),
            "is_example_only": is_example_only,
            "example_count": example_count,
            "example_index": example_index,
        })

    for supp, num in sorted(by_article):
        items = by_article[(supp, num)]
        stem = f"supp{num:03d}" if supp else f"art{num:03d}"
        if supp:
            # 附則であることが条見出しから分かるようにする(形式: 「附則 施行期日」)。
            # 入力ブロックを破壊しないようコピーする
            items = [{**b, "article_heading": f"附則 {b['article_heading']}".strip()}
                     for b in items]
        full_text = "\n".join(b["text"] for b in items)
        if len(full_text) <= SPLIT_THRESHOLD or len(items) == 1:
            prefix = "" if supp else _prefix_for(num, articles_meta, full_text,
                                                 None, split=False)
            merged = dict(items[0])
            # フラグは第1項だけでなく条全体のテキストから判定し直す
            merged["has_prev_ref"] = REF_RE.search(full_text) is not None
            merged["has_beppyo_ref"] = "別表" in full_text
            add(stem, merged, full_text, None, prefix)
        else:
            for b in items:
                prefix = "" if supp else _prefix_for(num, articles_meta, b["text"],
                                                     b["item_num"], split=True)
                add(f"{stem}_p{b['item_num']}", b, b["text"],
                    b["item_num"], prefix)

    # 記入例: 条ごとに例の総数と順序を確定してからチャンク化する
    examples_by_article: dict[int, list[dict]] = {}
    for b in others:
        if b["kind"] == "記入例":
            examples_by_article.setdefault(b["article_num"], []).append(b)

    kind_seq: dict[str, int] = {}
    for b in others:
        key = f"art{b['article_num']:03d}_{'comm' if b['kind'] == '解説' else 'ex'}"
        kind_seq[key] = kind_seq.get(key, 0) + 1
        seq = kind_seq[key]
        if b["kind"] == "記入例":
            group = examples_by_article[b["article_num"]]
            count = len(group)
            m = EXAMPLE_LABEL_RE.search(b["text"])
            idx = int(m.group(1).translate(_Z2H)) if m else seq
            header = (f"第{b['article_num']}条（{b['article_heading']}）"
                      f"［例{idx}（全{count}例中）］")
            add(f"{key}{seq}", b, b["text"], None, header,
                is_example_only=b["article_num"] not in main_articles,
                example_count=count, example_index=idx)
        else:
            add(f"{key}{seq}", b, b["text"], None, "")

    return chunks


def example_only_articles(blocks: list[dict]) -> list[int]:
    """条文本体が存在せず記入例のみで構成される条を機械判定で列挙する。

    判定ロジック: kind=記入例 のブロックが持つ条番号の集合から、
    kind=条文本体 のブロックが持つ条番号の集合を引いた差分(0=条番号不明は除外)。
    """
    canonical = {b["article_num"] for b in blocks
                 if b["kind"] == "条文本体" and not b["is_supplementary"]}
    in_examples = {b["article_num"] for b in blocks if b["kind"] == "記入例"}
    return sorted(n for n in in_examples - canonical if n > 0)
