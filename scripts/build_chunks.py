"""パーサ+チャンカーを実行し data/chunks.json を生成する(開発時のみ実行)。"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.chunker import build_chunks, example_only_articles
from src.parser import parse_pdf


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    result = parse_pdf(str(ROOT / "data" / "model_work_rules.pdf"))
    print(f"ページ番号除去: {result.page_numbers_removed}件")
    print(f"目次行除去: {result.toc_lines_removed}件")
    print(f"行結合: {result.join_count}箇所")

    blocks = [b.to_dict() for b in result.blocks]
    kinds = {}
    for b in blocks:
        kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
    print(f"パースブロック数: {len(blocks)} 内訳: {kinds}")

    art_nums = sorted({b["article_num"] for b in blocks if b["kind"] == "条文本体"})
    print(f"条文本体の条番号: {len(art_nums)}条 (1..70の欠落: "
          f"{[n for n in range(1, 71) if n not in art_nums] or 'なし'})")
    print(f"例のみで構成される条(機械判定): {example_only_articles(blocks)}")

    chunks = build_chunks(blocks)
    out = ROOT / "data" / "chunks.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=1)

    lens = [c["char_count"] for c in chunks]
    kinds = {}
    for c in chunks:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"\n総チャンク数: {len(chunks)}")
    print(f"種別内訳: {kinds}")
    print(f"文字数: 最小{min(lens)} / 最大{max(lens)} / "
          f"平均{statistics.mean(lens):.1f} / 中央値{statistics.median(lens):.0f}")
    print(f"保存先: {out}")

    refs = sorted({c["article_num"] for c in chunks
                   if c["kind"] == "条文本体" and c["has_prev_ref"]})
    print(f"\n前条・前項参照を含む条: {len(refs)}条 → {refs}")


if __name__ == "__main__":
    main()
