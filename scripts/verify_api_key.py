"""Gemini API キーの検証(キー全体は絶対に出力しない)。

使い方: python scripts/verify_api_key.py [モデル名]
既定モデルは gemini-2.5-flash-lite(検証用の最小リクエストのみ)。
"""
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
import os

ROOT = Path(__file__).resolve().parent.parent


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    model = sys.argv[1] if len(sys.argv) > 1 else "gemini-2.5-flash-lite"
    load_dotenv(ROOT / ".env")
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("NG: .env から GEMINI_API_KEY を読み込めない(値が空)")
        sys.exit(1)
    print(f"キー読み込み: OK / 文字数: {len(key)} / 先頭4文字: {key[:4]}")

    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent")
    t0 = time.perf_counter()
    resp = requests.post(
        url,
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        json={"contents": [{"parts": [{"text": "1+1は？数字のみで答えて。"}]}]},
        timeout=60,
    )
    elapsed = time.perf_counter() - t0
    print(f"使用モデル: {model}")
    print(f"HTTPステータス: {resp.status_code} / 応答時間: {elapsed:.2f}秒")
    if resp.ok:
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        print(f"応答: {text.strip()[:50]}")
    else:
        # エラー本文にキーは含まれないが、念のため先頭300字のみ
        print(f"エラー: {resp.text[:300]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
