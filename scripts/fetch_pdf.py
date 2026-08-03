"""厚労省モデル就業規則PDFの取得スクリプト(開発時のみ実行)。

PDFはgit管理外のため、clone後に本スクリプトで再取得する。
"""
import sys
from pathlib import Path

import fitz
import requests

# 出典: https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/zigyonushi/model/index.html
# (令和7年12月版。Phase 0 で確認済み)
PDF_URL = "https://www.mhlw.go.jp/content/001620507.pdf"
DEST = Path(__file__).resolve().parent.parent / "data" / "model_work_rules.pdf"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if DEST.exists():
        print(f"既に存在するため再ダウンロードしません: {DEST}")
    else:
        DEST.parent.mkdir(parents=True, exist_ok=True)
        print(f"ダウンロード中: {PDF_URL}")
        resp = requests.get(PDF_URL, timeout=60)
        resp.raise_for_status()
        DEST.write_bytes(resp.content)
        print(f"保存しました: {DEST}")
    doc = fitz.open(DEST)
    print(f"ファイルサイズ: {DEST.stat().st_size:,} bytes")
    print(f"ページ数: {doc.page_count}")
    doc.close()


if __name__ == "__main__":
    main()
