"""就業規則QAのAPI(FastAPI)。Streamlitアプリと同じ検索・生成ロジックを共有する。

- /health: 稼働確認(モデル・インデックスの読み込み状態)
- /search: 検索のみ(Gemini APIを消費しない)
- /answer: 検索+回答生成(Gemini APIを消費する)

起動: uvicorn api:app --port 8000
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent

state: dict = {"retriever": None}


def get_api_key() -> str | None:
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return key
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return os.environ.get("GEMINI_API_KEY") or None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # モデルとインデックスは起動時に1回だけ読み込む
    from src.retriever import Retriever
    state["retriever"] = Retriever(ROOT)
    yield
    state["retriever"] = None


app = FastAPI(
    title="rag-kitei-qa API",
    description="厚労省モデル就業規則を対象とした条文検索・QA API(回答は一次回答であり法的助言ではない)",
    version="0.1.0",
    lifespan=lifespan,
)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500, description="質問文")
    top_k: int = Field(default=5, ge=1, le=20, description="取得件数(上限20)")


class SearchHit(BaseModel):
    chunk_id: str
    article_num: int
    article_heading: str
    text: str
    kind: str
    is_example_only: bool
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit]


class AnswerRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500, description="質問文")


class AnswerResponse(BaseModel):
    query: str
    answer: str
    citations: list[int]
    is_rejected: bool
    rejection_reason: str
    references: list[SearchHit] = Field(description="回答の根拠として渡した検索上位5件")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "retriever_loaded": state["retriever"] is not None,
        "api_key_configured": get_api_key() is not None,
    }


@app.post("/search", response_model=SearchResponse)
def search(req: SearchRequest):
    results = state["retriever"].search(req.query, req.top_k)
    return {"query": req.query, "results": results}


@app.post("/answer", response_model=AnswerResponse)
def answer(req: AnswerRequest):
    key = get_api_key()
    if not key:
        raise HTTPException(status_code=500, detail="APIキーが設定されていません")
    top = state["retriever"].search(req.query, 5)
    from src.generator import Generator
    try:
        out = Generator(api_key=key).answer_4a(req.query, top)
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else None
        if status == 429 or (status is not None and 500 <= status <= 504):
            raise HTTPException(
                status_code=503,
                detail="生成APIが一時的に混雑しています。時間をおいて再試行してください(retryable)")
        raise HTTPException(status_code=500, detail="回答の作成に失敗しました")
    except Exception:
        raise HTTPException(status_code=500, detail="回答の作成に失敗しました")
    return {"query": req.query, **out, "references": top}
