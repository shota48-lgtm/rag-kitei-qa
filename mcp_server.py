"""就業規則QAのMCPサーバ(stdioトランスポート)。

Claude Code等のMCPクライアントから条文検索を呼び出せるようにする。

- search_kitei: 条文検索のみ(Gemini APIを消費しない)。基本はこちらを使う
- answer_kitei: 検索+Gemini APIでの回答生成(APIを消費する)

注意: stdioトランスポートではstdoutがプロトコルの通信路のため、
ログ・診断出力はすべてstderrに出すこと。stdoutへのprintは禁止。

起動: python mcp_server.py
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# stdoutは通信路。ログはstderrへ
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("kitei-qa")

ROOT = Path(__file__).resolve().parent

mcp = MCPServer(
    "kitei-qa",
    instructions=(
        "厚生労働省モデル就業規則(令和7年12月版)の条文検索・QAサーバ。"
        "条文の取得は search_kitei を使う(API消費なし)。"
        "answer_kitei は外部生成APIを消費するため、search_kitei で足りる場合は使わない。"
    ),
)

_state: dict = {"retriever": None}


def _retriever():
    if _state["retriever"] is None:
        # モデル(ruri-v3-310m)とFAISSインデックスの読み込み。プロセス内で1回だけ
        log.info("loading retriever (model + index)...")
        from src.retriever import Retriever
        _state["retriever"] = Retriever(ROOT)
        log.info("retriever loaded")
    return _state["retriever"]


@mcp.tool()
def search_kitei(query: str, top_k: int = 5) -> list[dict]:
    """厚生労働省「モデル就業規則」(令和7年12月版)の条文を意味検索して、関連する条文チャンクを返す。

    就業規則に関する質問(有給休暇、労働時間、賃金、休職、服務規律、懲戒など)に答えるとき、
    根拠となる条文を探すために使う。質問文でも検索語でもよい。

    返るのは条文そのもの(条番号・見出し・本文・スコア)であり、質問への回答ではない。
    回答は呼び出し側(あなた)が条文を読んで組み立てること。

    注意: is_example_only=true の項は、モデル就業規則の「記入例」(各社が数値等を
    埋める箇所)のみの条文であり、規定値そのものではない。回答時はその旨を踏まえること。

    Args:
        query: 質問文または検索語(1〜500字)
        top_k: 取得件数(既定5、上限20)
    """
    if not query or not query.strip():
        raise ToolError("query が空です")
    if len(query) > 500:
        raise ToolError("query は500字以内にしてください")
    if not 1 <= top_k <= 20:
        raise ToolError("top_k は1〜20の範囲で指定してください")
    try:
        return _retriever().search(query, top_k)
    except ToolError:
        raise
    except Exception:
        log.exception("search failed")
        raise ToolError("検索に失敗しました(サーバ側エラー)")


@mcp.tool()
def answer_kitei(query: str) -> dict:
    """モデル就業規則への質問に、検索+外部生成API(Gemini)で回答を生成する。

    警告: このツールは外部の生成APIを消費する(クォータ・レート制限あり)。
    条文さえ取得できれば足りる場合は、API を消費しない search_kitei を使うこと。
    このツールを使うのは、Gemini側の生成品質(引用形式・棄却判定)自体を確認したい場合に限る。

    返り値: answer(回答本文)、citations(引用条番号)、is_rejected(棄却フラグ)、
    rejection_reason(棄却理由)。

    Args:
        query: 質問文(1〜500字)
    """
    if not query or not query.strip():
        raise ToolError("query が空です")
    if len(query) > 500:
        raise ToolError("query は500字以内にしてください")
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        # .env からの読み込みを試みる(ローカル実行時)
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
            key = os.environ.get("GEMINI_API_KEY")
        except Exception:
            key = None
    if not key:
        raise ToolError("GEMINI_API_KEY が設定されていません")
    try:
        top = _retriever().search(query, 5)
        from src.generator import Generator
        out = Generator(api_key=key).answer_4a(query, top)
        return {
            "answer": out["answer"],
            "citations": out["citations"],
            "is_rejected": out["is_rejected"],
            "rejection_reason": out["rejection_reason"],
        }
    except ToolError:
        raise
    except Exception:
        log.exception("answer failed")
        raise ToolError("回答の生成に失敗しました(生成APIの混雑または一時的エラーの可能性)")


if __name__ == "__main__":
    # モデルとインデックスは起動時に1回だけ読み込む
    _retriever()
    mcp.run()  # transport既定はstdio
