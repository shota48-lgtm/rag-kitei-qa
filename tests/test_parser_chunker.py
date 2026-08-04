"""Phase 1 STEP 4: パーサ・チャンカーの検証テスト。"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.chunker import build_chunks, example_only_articles
from src.parser import parse_pdf

# PO判断(2026-08-04): 第22条・第51条はPDF上で記入例のみで構成され条文本体が存在しない
EXAMPLE_ONLY = {22, 51}

PDF = ROOT / "data" / "model_work_rules.pdf"


@pytest.fixture(scope="module")
def parsed():
    return parse_pdf(str(PDF))


@pytest.fixture(scope="module")
def blocks(parsed):
    return [b.to_dict() for b in parsed.blocks]


@pytest.fixture(scope="module")
def chunks(blocks):
    return build_chunks(blocks)


def test_article_coverage(blocks, chunks):
    """1. カバレッジ: 条文本体68条 + 第22条・第51条の記入例チャンクが存在すること"""
    nums = {b["article_num"] for b in blocks if b["kind"] == "条文本体"}
    missing = [n for n in range(1, 71) if n not in nums and n not in EXAMPLE_ONLY]
    assert missing == [], f"欠落した条: {missing}"
    assert nums.isdisjoint(EXAMPLE_ONLY), "例のみの条に条文本体が存在してはならない"
    for n in EXAMPLE_ONLY:
        ex = [c for c in chunks if c["article_num"] == n and c["kind"] == "記入例"]
        assert ex, f"第{n}条の記入例チャンクが存在しない"
        assert all(c["is_example_only"] for c in ex)


def test_example_only_detection(blocks):
    """4-2. 例のみの条の機械検査(全70条対象)が既知の2条だけを検出すること"""
    assert example_only_articles(blocks) == sorted(EXAMPLE_ONLY)


def test_article_headings(blocks):
    """2. 条番号と見出しの対応(第1・23・52・70条、Phase 0bで実測済みの見出し)"""
    headings = {b["article_num"]: b["article_heading"]
                for b in blocks
                if b["kind"] == "条文本体" and not b["is_supplementary"]}
    assert headings[1] == "目的"
    assert headings[23] == "年次有給休暇"
    assert headings[52] == "退職"
    assert headings[70] == "副業・兼業"


def test_supplementary_namespace(chunks):
    """附則が本則と別名前空間で保持されているか(第1条同士が別チャンク)"""
    main1 = [c for c in chunks if c["article_num"] == 1
             and c["kind"] == "条文本体" and not c["is_supplementary"]]
    supp1 = [c for c in chunks if c["article_num"] == 1
             and c["kind"] == "条文本体" and c["is_supplementary"]]
    assert len(main1) == 1 and main1[0]["chunk_id"] == "art001"
    assert len(supp1) == 1 and supp1[0]["chunk_id"] == "supp001"
    assert supp1[0]["article_heading"] == "附則 施行期日"


def test_commentary_attribution(chunks):
    """解説チャンクの帰属条番号が本文中の【第N条】と一致するか(修正3の機械検証)"""
    z2h = str.maketrans("０１２３４５６７８９", "0123456789")
    for c in chunks:
        if c["kind"] == "解説":
            m = re.search(r"【第\s*([0-9０-９]+)\s*条", c["text"])
            if m:
                assert int(m.group(1).translate(z2h)) == c["article_num"], c["chunk_id"]
            else:
                assert c["kind_detail"] == "参考", c["chunk_id"]


def test_no_article_zero(chunks):
    """article_num が 0 のチャンクが存在しないこと(修正1の検証)"""
    assert [c["chunk_id"] for c in chunks if not c["article_num"]] == []


def test_no_page_numbers_remain(chunks):
    """3. ページ番号 `- 数字 -` の残留がゼロか"""
    pat = re.compile(r"(^|\n)\s*-\s*[0-9０-９]+\s*-\s*(\n|$)")
    remain = [c["chunk_id"] for c in chunks if pat.search(c["text"])]
    assert remain == [], f"ページ番号が残留: {remain}"


def test_prev_ref_detection(chunks):
    """4. 前条・前項参照の検出(検出結果の一覧を出力し、既知の参照条を含むか確認)"""
    refs = sorted({c["article_num"] for c in chunks
                   if c["kind"] == "条文本体" and c["has_prev_ref"]})
    print(f"\n前条・前項参照を含む条: {refs}")
    # 第24条(年次有給休暇の時間単位付与)は「前条」で第23条を参照する(実データで確認済み)
    assert 24 in refs
    # 参照を含む条のチャンクには文脈プレフィックスまたは同一チャンク内参照がある
    for c in chunks:
        if c["kind"] == "条文本体" and "前条" in c["text"]:
            assert c["has_prev_ref"]


def test_chunk_length_range(chunks):
    """5. チャンク文字数が想定範囲内か(極端な外れ値の一覧を出力)"""
    body = [c for c in chunks if c["kind"] == "条文本体"]
    short = [(c["chunk_id"], c["char_count"]) for c in body if c["char_count"] < 30]
    long_ = [(c["chunk_id"], c["char_count"]) for c in body if c["char_count"] > 1000]
    print(f"\n30文字未満: {short}")
    print(f"1000文字超(項分割後も超過=単一項が長い): {long_}")
    assert all(c["char_count"] > 0 for c in body)
    # 分割不能な単一項を除き、条文本体チャンクは2000文字以下に収まること
    assert all(c["char_count"] <= 2000 for c in body), f"2000文字超: {long_}"


def test_kinds_not_removed(chunks):
    """解説・記入例が除去されずチャンクとして残っているか(Phase 1では識別のみ)"""
    kinds = {c["kind"] for c in chunks}
    assert "解説" in kinds
    assert "記入例" in kinds
