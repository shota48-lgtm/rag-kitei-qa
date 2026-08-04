"""就業規則QA(厚労省モデル就業規則)の Streamlit アプリ。

構成(Phase 3/4 で確定):
- 検索: ruri-v3-310m + FAISS(事前構築済み data/index/)、上位k=5
- 生成: gemini-3.5-flash-lite(temperature=0)、プロンプトは src/generator/prompts/
- 1問1答(会話履歴・認証・ログ保存は実装しない: スコープとプライバシーの判断)
"""
import os
import sys
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)  # faissのC層は全角スペースを含む絶対パスを開けないため相対パスで扱う
sys.path.insert(0, str(ROOT))

from src.generator import Generator  # noqa: E402

QUERY_PREFIX = "検索クエリ: "
TOPK = 5


def get_api_key() -> str | None:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return os.environ.get("GEMINI_API_KEY") or None


@st.cache_resource(show_spinner="検索モデルを読み込んでいます(初回のみ約1分)…")
def load_resources():
    import json
    import faiss
    from sentence_transformers import SentenceTransformer
    index = faiss.read_index("data/index/kitei.faiss")
    with open("data/index/meta.json", encoding="utf-8") as f:
        meta = json.load(f)
    model = SentenceTransformer("cl-nagoya/ruri-v3-310m", device="cpu")
    return index, meta, model


st.title("就業規則QA(モデル就業規則版)")
st.markdown(
    "厚生労働省の**モデル就業規則**(令和7年12月版)を対象に、条文を根拠として"
    "質問に答えるデモです。回答は**一次回答**であり、最終的な判断は必ず"
    "人事担当者にご確認ください。"
)

api_key = get_api_key()
if not api_key:
    st.error("APIキーが設定されていません。管理者にお問い合わせください。")
    st.stop()

index, meta, model = load_resources()

question = st.text_input(
    "質問を入力してください",
    placeholder="例: 有給休暇はいつから使えますか",
)

if question:
    import numpy as np
    with st.spinner("条文を検索しています…"):
        q_vec = model.encode([QUERY_PREFIX + question], normalize_embeddings=True)
        scores, ids = index.search(np.asarray(q_vec, dtype="float32"), TOPK)
        top = [meta[i] for i in ids[0]]
    try:
        with st.spinner("回答を作成しています…"):
            gen = Generator(api_key=api_key)
            result = gen.answer_4a(question, top)
    except requests.HTTPError as e:
        # 429(レート制限)と5xx(APIサーバ側の一時障害。503需要スパイクを実測)は
        # いずれも「時間をおけば復旧する」状況のため同じ案内にする(Phase 5d-3)
        status = e.response.status_code if e.response is not None else None
        if status == 429 or (status is not None and 500 <= status <= 504):
            st.warning("一時的に混雑しています。しばらく待ってから再度お試しください。")
        else:
            st.error("回答の作成に失敗しました。時間をおいて再度お試しください。")
        st.stop()
    except Exception:
        st.error("回答の作成に失敗しました。時間をおいて再度お試しください。")
        st.stop()

    if result["is_rejected"]:
        st.info("この質問には規程を根拠にお答えできません。")
        st.text(result["answer"])
        if result["rejection_reason"]:
            st.caption(f"理由: {result['rejection_reason']}")
    else:
        st.subheader("回答")
        # 生成文にMarkdown記法が混入してもそのまま安全に表示するため st.text を使用
        st.text(result["answer"])

        cited = [c for c in top if c["article_num"] in result["citations"]]
        if cited:
            st.subheader("根拠となった条文")
            for c in cited:
                st.markdown(f"**第{c['article_num']}条 {c['article_heading']}**")
                if c.get("is_example_only"):
                    st.caption("この条は規程内で複数の選択肢(記入例)が示されています")
                st.text(c["text"])

    with st.expander("検索結果の詳細(上位5件)"):
        for r, (i, s) in enumerate(zip(ids[0], scores[0]), start=1):
            c = meta[i]
            st.write(f"{r}. 第{c['article_num']}条({c['article_heading']}) "
                     f"[{c['kind']}] スコア {s:.4f}")
