# rag-kitei-qa — 就業規則QA(モデル就業規則版)

厚生労働省の**モデル就業規則**(令和7年12月版)を対象に、条文を根拠として
従業員の質問に答える RAG(検索拡張生成)デモです。

**公開デモ: https://rag-kitei-demo.streamlit.app/**
(Streamlit Community Cloud。無料枠のため、しばらくアクセスがないと
スリープします。表示されるボタンから再起動できます)

## このシステムがすること / しないこと

**すること**
- 就業規則に関する質問に対し、該当条文を検索して一次回答を生成する
- 回答の根拠となった条番号と条文本文を必ず提示する(検証可能性)
- 規程に記載のない質問、法的判断・個別事情の判断を求める質問は
  「お答えできません」と棄却する

**しないこと**
- 最終判断(回答は一次回答であり、確定判断は人事担当者が行う)
- 法的助言、個別ケースの判断
- 会話履歴の保持・ユーザー認証・質問ログの保存(スコープとプライバシーの判断)
- 規程で空欄・複数選択肢(記入例)になっている値の断定

## 技術構成

| 要素 | 採用 | 根拠 |
|---|---|---|
| 条文抽出 | 自作パーサ(PyMuPDF)。70条+附則、解説/記入例を種別フラグで識別 | Phase 1 |
| チャンク | 1条=1チャンク(長条は項分割)、102チャンク(条文本体+記入例) | Phase 1/3 |
| 検索 | cl-nagoya/ruri-v3-310m + FAISS(コサイン類似度)、上位k=5 | Phase 0b/3 |
| 生成 | gemini-3.5-flash-lite、temperature=0、条文グラウンディング+棄却を1リクエスト | Phase 4 |
| UI | Streamlit(1問1答) | Phase 5a |

不採用の判断(実測に基づく): BM25ハイブリッド(ベクトル単独より悪化)、
リランカー(精度は+0.10だがメモリ制約2GB超過)。詳細は docs/ の各PHASE記録。

## 評価結果(評価セット50問: 通常40+棄却10、独立検証済み)

| 指標 | 値 |
|---|---|
| 検索 Recall@1 / @5 / MRR | 0.825 / 0.950 / 0.881(ベースライン 0.575 / 0.950 / 0.751) |
| 棄却再現率(棄却質問) | 10/10 |
| 誤棄却(通常質問) | 2/40(いずれも検索圏外の既知の限界) |
| 出典一致(部分/完全) | 38/40 / 36/40 |

指標定義は docs/METRICS.md、評価セットの作成・独立検証は docs/PHASE2_*.md 参照。

## ローカルでの実行方法

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python scripts\fetch_pdf.py     # 元PDFの取得(条文データ再生成時のみ)
copy .env.example .env                        # GEMINI_API_KEY を設定
.venv\Scripts\streamlit run app.py
```

検索インデックス(data/index/)は事前構築済みのものを同梱。再構築は
`scripts\build_index.py`(2回実行でバイト同一になることを確認済み)。

## リポジトリ構成

- `src/parser` 条文パーサ / `src/chunker` チャンク分割 / `src/generator` 回答生成
- `scripts/` 開発時スクリプト(インデックス構築・評価)
- `data/` チャンク・インデックス・評価セット・測定生データ
- `docs/` 各Phaseの記録(設計判断・実測値・失敗分析)
- `prompts/` 開発指示(CANON)の記録

## 改善履歴・判断の記録

(Phase 6 以降で追記予定。各Phaseの詳細は docs/PHASE*_RESULT.md を参照)

## 出典と免責

- 対象文書は厚生労働省が公開する「モデル就業規則」です。
  **本リポジトリには当該PDFを含みません**(scripts/fetch_pdf.py で再取得します)
  https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/zigyonushi/model/index.html
- 本システムの回答は**一次回答であり、法的助言ではありません**
- 実際の規程内容は**各企業の就業規則**を確認する必要があります

## ライセンス

MIT License(LICENSE ファイルを参照)。Copyright (c) 2026 Shota Kikuchi
