"""回答生成と棄却機構(gemini-3.5-flash-lite、REST直叩き)。

- プロンプトは prompts/ 配下のテキストファイル(コード埋め込み禁止)
- RPM 15 対策として全リクエスト間に最低5秒待機(API_CONSTRAINTS.md)
- 方式4a: 回答生成と棄却判定を1リクエストで実施
- 方式4b: 独立の棄却判定 → 棄却でなければ回答生成(最大2リクエスト)
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

MODEL = "gemini-3.5-flash-lite"
URL = (f"https://generativelanguage.googleapis.com/v1beta/models/"
       f"{MODEL}:generateContent")
PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
MIN_INTERVAL_SEC = 5.0


def _load_prompt(name: str) -> str:
    # utf-8-sig でBOMを除去して読む。BOM付きファイルでは先頭行が「﻿#」に
    # なりコメント除去が効かず、ヘッダがプロンプトに混入するため(Phase 5dで実測)
    lines = (PROMPT_DIR / name).read_text(encoding="utf-8-sig").splitlines()
    return "\n".join(ln for ln in lines if not ln.startswith("#")).strip()


def format_contexts(chunks: list[dict]) -> str:
    parts = []
    for c in chunks:
        note = "(記入例のみの条)" if c.get("is_example_only") else ""
        kind = f"[{c['kind']}]" if c.get("kind") else ""
        parts.append(f"【第{c['article_num']}条 {c['article_heading']}】{kind}{note}\n{c['text']}")
    return "\n\n".join(parts)


# 生成パラメータの固定(2026-08-04、再現性確保のため)。
# 出典: https://ai.google.dev/api/generate-content (GenerationConfig)
# - temperature 0: 貪欲選択で揺らぎを排除
# - topP 1 / candidateCount 1: サンプリング系を固定(temperature 0では実質不使用)
# - topK: 既定値のまま(temperature 0 では選択に影響しないため未指定)
# - seed: 公式ドキュメントのGenerationConfigに記載が確認できないため未使用
GENERATION_CONFIG = {
    "response_mime_type": "application/json",
    "temperature": 0,
    "topP": 1,
    "candidateCount": 1,
}


class Generator:
    def __init__(self, api_key: str | None = None, answer_prompt: str = "answer.txt"):
        self.api_key = api_key or os.environ["GEMINI_API_KEY"]
        self.answer_tpl = _load_prompt(answer_prompt)
        self.reject_tpl = _load_prompt("reject.txt")
        self.request_count = 0
        self.prompt_tokens = []  # リクエストごとの入力トークン数(usageMetadata)
        self._last_request_at = 0.0

    def _call(self, prompt: str) -> dict:
        wait = MIN_INTERVAL_SEC - (time.monotonic() - self._last_request_at)
        if wait > 0:
            time.sleep(wait)
        resp = requests.post(
            URL,
            headers={"x-goog-api-key": self.api_key,
                     "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": GENERATION_CONFIG},
            timeout=120,
        )
        self._last_request_at = time.monotonic()
        self.request_count += 1
        resp.raise_for_status()
        body = resp.json()
        self.prompt_tokens.append(
            body.get("usageMetadata", {}).get("promptTokenCount", 0))
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)

    def _render(self, tpl: str, question: str, chunks: list[dict]) -> str:
        return (tpl.replace("{contexts}", format_contexts(chunks))
                   .replace("{question}", question))

    def answer_4a(self, question: str, chunks: list[dict]) -> dict:
        """方式4a: 1リクエストで回答生成+棄却判定。"""
        out = self._call(self._render(self.answer_tpl, question, chunks))
        return {
            "answer": str(out.get("answer", "")),
            "citations": [int(x) for x in out.get("citations", [])],
            "is_rejected": bool(out.get("is_rejected", False)),
            "rejection_reason": str(out.get("rejection_reason", "")),
        }

    def answer_4b(self, question: str, chunks: list[dict]) -> dict:
        """方式4b: 独立棄却判定 → 棄却でなければ回答生成。"""
        judge = self._call(self._render(self.reject_tpl, question, chunks))
        if not judge.get("answerable", False):
            return {
                "answer": "規程に記載がありません。",
                "citations": [],
                "is_rejected": True,
                "rejection_reason": str(judge.get("reason", "")),
            }
        return self.answer_4a(question, chunks)
