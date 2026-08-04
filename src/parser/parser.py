"""厚労省モデル就業規則PDFの条文パーサ。

除去するノイズ(Phase 1 CANONで確定した3種のみ):
  1. ページ番号: `- 数字 -` 形式の独立行
  2. 行折り返し: PDF行末の文中改行(結合規則は _join_lines を参照)
  3. 目次を含む前付け: 本文開始(最初のリーダーなし章見出し行)以前を一括スキップ
     (PO判断 2026-08-04)。Phase 0b の目次条行判別は二重防御として残し、
     本文領域での発火回数を計測する

除去せずフラグのみ立てるもの: 解説(【第○条 …】ブロック)、記入例([例N]ブロック)、
別表参照(本PDFに別表本体は存在せず、労基法別表への文中参照のみ)。

附則(PDF末尾の「附 則」以降)は本則と別名前空間で扱う(is_supplementary)。
解説の帰属条番号はヘッダ【第N条 …】自身の記載から取る。条番号のない
【参考】ヘッダは直前の番号付き解説ヘッダの条に帰属させる(kind_detail="参考")。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import fitz

_Z2H = str.maketrans("０１２３４５６７８９", "0123456789")

PAGE_NUM_RE = re.compile(r"^\s*-\s*[0-9０-９]+\s*-\s*$")
# 目次の条行(二重防御): 条番号の直後(空白0〜2文字)に「（」が続く
TOC_ARTICLE_RE = re.compile(r"^第\s*[0-9０-９]+\s*条\s{0,2}[（(]")
# 本文の条開始行: 「第○条」で始まり、直後に「（」が続かない
ARTICLE_START_RE = re.compile(r"^第\s*([0-9０-９]+)\s*条(?!\s{0,2}[（(])")
# 条見出し行: 「（見出し）」のみの行
HEADING_RE = re.compile(r"^[（(]([^（()）]+)[）)]\s*$")
# 本文の章見出し行(目次の章行は「…」リーダーを含むため除外)
CHAPTER_RE = re.compile(r"^第\s*([0-9０-９]+)\s*章\s+([^…]+?)\s*$")
# 解説ブロック開始: 【第○条 見出し】(帰属条番号はこのヘッダから取る)
COMM_NUM_RE = re.compile(r"^【第\s*([0-9０-９]+)\s*条\s*(.*?)】\s*$")
# 条番号のない参考ヘッダ: 【参考】/【参 考】(後続テキストの有無を問わない)
COMM_REF_RE = re.compile(r"^【参\s*考】")
# 記入例ブロック開始: [例N] / ［例N］
EXAMPLE_RE = re.compile(r"^\s*[［\[]例\s*[0-9０-９]+\s*[］\]]")
# 項開始行: 全角数字+空白で始まる行(第2項以降。第1項は条開始行から始まる)。
# 本PDFの項番号は全角数字で組まれており、表のセル(「2 年」「15 分」等)は
# 半角数字のため、全角に限定することで表データの誤分割を防ぐ(実測で確認)
ITEM_RE = re.compile(r"^([０-９]{1,2})\s+\S")
# 附則の開始行
SUPP_RE = re.compile(r"^附\s*則$")
# 前条・前項参照
REF_RE = re.compile(r"前[各々]?[0-9０-９一二三]*\s*(条|項)")
BEPPYO_RE = re.compile(r"別表")
# 結合してはならない行頭(構造マーカー): 号(（１）等)、丸数字、箇条書き、項番号
NO_JOIN_HEAD_RE = re.compile(
    r"^([（(][0-9０-９一二三四五六七八九十]+[）)]|[①-⑳]|[・○◯]|[0-9０-９]{1,2}\s|"
    r"第\s*[0-9０-９]+\s*[条章]|[（(][^（()）]+[）)]\s*$|[［\[]例|【|-\s*[0-9０-９]+\s*-)"
)


def _to_int(s: str) -> int:
    return int(s.translate(_Z2H))


@dataclass
class Block:
    """パース結果の1ブロック(条文本体の1項、または解説/記入例の1ブロック)。"""
    chapter_num: int
    chapter_title: str
    article_num: int
    article_heading: str
    item_num: int | None  # 条文本体のみ。解説/記入例は None
    kind: str  # "条文本体" | "解説" | "記入例"
    lines: list[str] = field(default_factory=list)
    is_supplementary: bool = False
    kind_detail: str | None = None  # 解説のうち【参考】ブロックは "参考"
    text: str = ""

    def finalize(self):
        self.text = _join_lines(self.lines)

    @property
    def has_prev_ref(self) -> bool:
        return REF_RE.search(self.text) is not None

    @property
    def has_beppyo_ref(self) -> bool:
        return BEPPYO_RE.search(self.text) is not None

    def to_dict(self) -> dict:
        return {
            "chapter_num": self.chapter_num,
            "chapter_title": self.chapter_title,
            "article_num": self.article_num,
            "article_heading": self.article_heading,
            "item_num": self.item_num,
            "kind": self.kind,
            "kind_detail": self.kind_detail,
            "is_supplementary": self.is_supplementary,
            "text": self.text,
            "has_prev_ref": self.has_prev_ref,
            "prev_ref_terms": sorted(set(m.group(0) for m in REF_RE.finditer(self.text))),
            "has_beppyo_ref": self.has_beppyo_ref,
        }


@dataclass
class ParseResult:
    blocks: list[Block]
    page_numbers_removed: int
    toc_lines_removed: int  # 二重防御の発火回数(本文領域内。0が期待値)
    join_count: int
    skipped_lines: int
    skipped_chars: int
    skipped_head: str
    skipped_tail: str
    skipped_article_like: list[str]  # スキップ領域内の条文本体らしき行(0件が期待値)


def _join_lines(lines: list[str]) -> str:
    """行折り返しの結合。

    規則: 直前行が文末記号(。．)や区切り記号(：:)で終わらず、かつ現在行が
    構造マーカー(号「（１）」・丸数字・箇条書き・項番号・条/章・見出し行・
    [例]・【 等)で始まらない場合に、改行を除去して直前行と結合する。
    それ以外は改行を保持する。日本語のため結合時に空白は挿入しない。
    """
    out: list[str] = []
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        if out and not out[-1].endswith(("。", "．", "：", ":")) and not NO_JOIN_HEAD_RE.match(line.strip()):
            out[-1] += line.strip()
            _join_lines.count += 1
        else:
            out.append(line.strip())
    return "\n".join(out)


_join_lines.count = 0


def _find_body_start(lines: list[str]) -> int:
    """本文開始行(最初のリーダーなし章見出し行)のインデックスを返す。

    目次の章行は「第１章 総則…………１０」のようにリーダー「…」を含むため、
    CHAPTER_RE(「…」を含む行を除外)の最初のマッチが本文開始となる。
    """
    for i, raw in enumerate(lines):
        line = raw.strip()
        if CHAPTER_RE.match(line) and "…" not in line:
            return i
    raise ValueError("本文開始(リーダーなしの章見出し行)が見つからない")


def parse_pdf(pdf_path: str) -> ParseResult:
    doc = fitz.open(pdf_path)
    lines = "".join(p.get_text() for p in doc).split("\n")
    doc.close()

    body_start = _find_body_start(lines)
    skipped = lines[:body_start]
    skipped_text = "\n".join(skipped)
    # スキップ領域に条文本体らしき行(条番号直後に（が続かない条開始行)が
    # 含まれていないことの機械検査
    skipped_article_like = [
        ln.strip() for ln in skipped if ARTICLE_START_RE.match(ln.strip())
    ]
    lines = lines[body_start:]

    page_removed = 0
    toc_removed = 0
    _join_lines.count = 0

    blocks: list[Block] = []
    seen_articles: set[int] = set()
    seen_supp_articles: set[int] = set()
    chapter_num, chapter_title = 0, ""
    cur: Block | None = None
    pending_heading = ""
    supplementary = False  # 「附 則」以降
    last_comm_num, last_comm_heading = 0, ""  # 直前の番号付き解説ヘッダ
    # 記入例の状態: ［例N］ラベルは「ラベル→（見出し）→条文変形」の順で1つの条変形を
    # 導く。ラベル直後は awaiting、変形条を取り込んだら active、次の構造マーカー
    # (（見出し）・［例］・【解説】・章見出し)で終了する
    in_example = False
    example_has_article = False

    def flush():
        nonlocal cur
        if cur is not None and cur.lines:
            cur.finalize()
            blocks.append(cur)
        cur = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if PAGE_NUM_RE.match(line):
            page_removed += 1
            continue
        if TOC_ARTICLE_RE.match(line):
            toc_removed += 1
            continue
        if SUPP_RE.match(line):
            flush()
            supplementary = True
            in_example = False
            pending_heading = ""
            continue
        m = CHAPTER_RE.match(line)
        if m and "…" not in line:
            flush()
            chapter_num, chapter_title = _to_int(m.group(1)), m.group(2).strip()
            in_example = False
            pending_heading = ""
            continue
        if HEADING_RE.match(line):
            # 条見出し行。変形条を取り込み済みの例ブロックはここで終了する
            if in_example and example_has_article:
                flush()
                in_example = False
            pending_heading = HEADING_RE.match(line).group(1).strip()
            continue
        m = COMM_NUM_RE.match(line)
        if m:
            flush()
            in_example = False
            last_comm_num = _to_int(m.group(1))
            last_comm_heading = m.group(2).strip()
            cur = Block(chapter_num, chapter_title, last_comm_num,
                        last_comm_heading, None, "解説", [line])
            continue
        if COMM_REF_RE.match(line):
            # 条番号のない【参考】ヘッダ: 直前の番号付き解説ヘッダの条に帰属
            flush()
            in_example = False
            cur = Block(chapter_num, chapter_title, last_comm_num,
                        last_comm_heading, None, "解説", [line],
                        kind_detail="参考")
            continue
        if EXAMPLE_RE.match(line):
            flush()
            in_example = True
            example_has_article = False
            base = blocks[-1] if blocks else None
            cur = Block(chapter_num, chapter_title,
                        base.article_num if base else 0,
                        base.article_heading if base else "",
                        None, "記入例", [line])
            continue
        m = ARTICLE_START_RE.match(line)
        if m:
            n = _to_int(m.group(1))
            if 1 <= n <= 200:
                seen = seen_supp_articles if supplementary else seen_articles
                if not supplementary and (in_example or n in seen):
                    # 記入例ブロック内の条、または既出条番号の再出現(=規程例の変形)
                    if cur is not None and cur.kind == "記入例":
                        if not cur.article_num or not example_has_article:
                            cur.article_num = n
                            if pending_heading:
                                cur.article_heading = pending_heading
                        cur.lines.append(line)
                    else:
                        flush()
                        base = blocks[-1] if blocks else None
                        cur = Block(chapter_num, chapter_title, n,
                                    pending_heading or (base.article_heading if base else ""),
                                    None, "記入例", [line])
                        in_example = True
                    example_has_article = True
                    pending_heading = ""
                    continue
                flush()
                seen.add(n)
                cur = Block(chapter_num, chapter_title, n, pending_heading,
                            1, "条文本体", [line],
                            is_supplementary=supplementary)
                pending_heading = ""
                continue
        m = ITEM_RE.match(line)
        if m and cur is not None and cur.kind == "条文本体":
            item = _to_int(m.group(1))
            if item == (cur.item_num or 0) + 1:  # 連番の項のみ新規項として扱う
                keep = cur
                flush()
                cur = Block(keep.chapter_num, keep.chapter_title,
                            keep.article_num, keep.article_heading,
                            item, "条文本体", [line],
                            is_supplementary=keep.is_supplementary)
                continue
        if cur is not None:
            cur.lines.append(line)
    flush()

    return ParseResult(
        blocks, page_removed, toc_removed, _join_lines.count,
        skipped_lines=len(skipped),
        skipped_chars=len(skipped_text),
        skipped_head=skipped_text[:50],
        skipped_tail=skipped_text[-50:],
        skipped_article_like=skipped_article_like,
    )
