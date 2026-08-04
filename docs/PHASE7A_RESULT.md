# PHASE7A_RESULT: FastAPI による API 化

- 実施日: 2026-08-04
- ブランチ: phase7a/fastapi

## STEP 1: 共通ロジックの切り出し

- 切り出し前の app.py のUI非依存部分: インデックス・メタデータの読み込み、
  埋め込みモデルのロード、クエリ埋め込み+FAISS検索。生成は既に
  src/generator/ に切り出し済みだった
- 新設: **src/retriever.py の Retriever クラス**(読み込み+search(query, top_k))。
  faiss の日本語絶対パス問題(Phase 5a)への対処(cwd移動+相対パス)も
  ここに集約した
- キャッシュは呼び出し側の責務: Streamlit は @st.cache_resource で
  Retriever を保持、FastAPI は lifespan で起動時に1回生成
- app.py は Retriever を使う形にリファクタリング。**表示・挙動は不変**
  (回答・根拠条文・検索詳細のスコア表示とも同一。既存テスト10件も全て通過)

## STEP 2: API 設計(api.py)

| エンドポイント | 入力 | 出力 | Gemini消費 |
|---|---|---|---|
| GET /health | ― | status / retriever_loaded / api_key_configured | なし |
| POST /search | query(1〜500字), top_k(1〜20, 既定5) | 上位k件(chunk_id/条番号/見出し/本文/種別/is_example_only/score) | **なし** |
| POST /answer | query(1〜500字) | answer/citations/is_rejected/rejection_reason/references(検索上位5件) | あり |

- **/search と /answer を分けた理由**: 検索はAPIクォータを消費しないため、
  外部クライアント(MCP等)が「まず条文を引き、必要なときだけ生成する」
  段階的な利用ができる。RPD 500 の制約下で消費を呼び出し側が制御できる
- スキーマは Pydantic で定義し /docs(Swagger UI)が自動生成される
- エラー: Gemini の 429/5xx → **HTTP 503**(detail に retryable の旨)、
  その他 → HTTP 500。例外詳細はレスポンスに含めない
- CORS は未設定(ブラウザから直接叩く用途が現時点でないため。必要時に追加)
- requirements.txt に fastapi==0.129.* / uvicorn==0.52.* を追記。
  既存と同じ「マイナー固定(==X.Y.*)」方針で統一

## STEP 3: テスト(tests/test_api.py)

TestClient(with句でlifespan実行)により4件: /health 200、/search の構造
(既定5件・既知の正解23条が1位)、top_k上限(21・0は422)、不正入力
(空文字・501字は422)。**全体で 14 passed**(既存10+API4)。
/answer はAPI消費のため自動テスト対象外(手動確認)。

## STEP 4: ローカル動作確認

- 起動: uvicorn 起動から /health 応答まで**30秒以内**(モデル読み込み込み。
  正確な秒数は計測スクリプトの不調により概測)。起動後RSS **565.8MB**
- /docs: HTTP 200(Swagger UIにタイトル表示)、/openapi.json も200
- /search 3回(API消費なし、各約2.2秒):
  - 「有給休暇はいつから使えますか」→ 第23条の各項が上位(1位 art023_p7 0.876)
  - 「有給」→ 第23条が上位(1位 art023_p7 0.869)
  - 「健康保険の保険料率は何%ですか」→ 最高スコア0.821(棄却判定は生成側の責務のため/searchは結果を返すのみ)
- /answer 1回: **Gemini 503(需要スパイク)が継続中**のため、実装通り
  **HTTP 503 + 「一時的に混雑しています…(retryable)」**が返った(3.3秒)。
  エラーハンドリングの実地検証となった。正常応答の確認は503解消後の課題
- Streamlit 共存: app.py はリファクタリング後も HTTP 200 で表示
  (1.4秒、質問は投げていない)

## 変更ログ

- 2026-08-04: 初版作成
