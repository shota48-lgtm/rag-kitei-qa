"""Phase 7a: FastAPI のテスト(/answer はAPI消費のため自動テストに含めない)。"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # with句でlifespan(モデル読み込み)が走る
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["retriever_loaded"] is True


def test_search_structure(client):
    r = client.post("/search", json={"query": "有給休暇はいつから使えますか"})
    assert r.status_code == 200
    body = r.json()
    assert body["query"] == "有給休暇はいつから使えますか"
    assert len(body["results"]) == 5  # top_k省略時は5
    hit = body["results"][0]
    for key in ("chunk_id", "article_num", "article_heading", "text",
                "kind", "is_example_only", "score"):
        assert key in hit
    assert hit["article_num"] == 23  # 既知の正解(Phase 2実測)


def test_search_top_k_limit(client):
    r = client.post("/search", json={"query": "有給", "top_k": 3})
    assert r.status_code == 200
    assert len(r.json()["results"]) == 3
    # 上限20を超える指定は422で弾く
    r = client.post("/search", json={"query": "有給", "top_k": 21})
    assert r.status_code == 422
    r = client.post("/search", json={"query": "有給", "top_k": 0})
    assert r.status_code == 422


def test_search_invalid_query(client):
    r = client.post("/search", json={"query": ""})
    assert r.status_code == 422  # 空文字
    r = client.post("/search", json={"query": "あ" * 501})
    assert r.status_code == 422  # 極端に長い入力
