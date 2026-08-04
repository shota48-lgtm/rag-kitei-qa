# rag-kitei-qa — 就業規則QA(モデル就業規則版)

厚生労働省の「モデル就業規則」を対象に、条文を根拠として従業員の質問に答える
RAG(検索拡張生成: 検索した文書を根拠にLLMが回答を作る方式)のデモです。

## 🚀 公開デモ

**https://rag-kitei-demo.streamlit.app/**

(Streamlit Community Cloud の無料枠。しばらくアクセスがないとスリープしますが、
表示されるボタンから再起動できます)

## 主要指標

| 指標 | 値 | 出典 |
|---|---|---|
| 検索 Recall@1(正解条文が1位に来る割合) | **0.825**(ベースライン 0.575 から改善) | docs/PHASE3_RESULT.md |
| 検索 Recall@5(正解条文が上位5件に入る割合) | 0.950(ベースラインと同値) | docs/PHASE3_RESULT.md |
| 棄却再現率(答えるべきでない質問を正しく断る割合) | **10/10** | docs/PHASE5C_RESULT.md |
| 誤棄却(答えるべき質問を誤って断った数) | **2/40** | docs/PHASE5C_RESULT.md |
| 応答時間(1問あたり) | 公開デモで **8〜10秒以内**(粗い計測)、ローカル実測 1.4〜1.7秒 | docs/PHASE5B_RESULT.md, PHASE5A_RESULT.md |

## 目次

- [何をするか / 何をしないか](#何をするか--何をしないか)
- [技術構成](#技術構成)
- [評価](#評価)
- [判断の記録(不採用にしたもの)](#判断の記録不採用にしたもの)
- [MCP サーバ](#mcp-サーバ)
- [開発上の発見](#開発上の発見)
- [ローカルでの実行方法](#ローカルでの実行方法)
- [リポジトリ構成](#リポジトリ構成)
- [制約と免責](#制約と免責)

## 何をするか / 何をしないか

- **想定ユーザー**: 中小企業の従業員(人事担当者ではない)。「有給はいつから
  使えるか」を人事に聞く心理的・時間的負担と、人事側の同じ質問への繰り返し
  対応を減らす
- **解く課題**: 規程を読めば書いてあるが、100ページ超のPDFから探すコストが
  高い。このシステムは**探す時間のみを削減し、判断は人に残す**
- **出力**: 回答本文 + 根拠条文番号 + 条文原文(無加工)。人事担当者が原文で
  検証してから正式回答する運用を前提とする
- **スコープ外**: 法的判断(解雇の有効性など)、規程に記載のない事項の推測・
  補完、個別事情を踏まえた判断。これらは「お答えできません」と棄却する

詳細は [PRODUCT_DEFINITION.md](PRODUCT_DEFINITION.md)。

## 技術構成

| 要素 | 採用 | 選択の理由 |
|---|---|---|
| 条文抽出 | 自作パーサ(PyMuPDF) | 目次・解説・記入例が混在するPDFで、行単位の形式判別と種別フラグ付けが必要だったため(docs/PHASE1_RESULT.md) |
| 検索 | cl-nagoya/ruri-v3-310m + FAISS | 日本語特化埋め込み。プレフィックス付与で評価5問全問一致を実測して採用(docs/PHASE0B_RESULT.md) |
| 生成 | gemini-3.5-flash-lite(temperature=0) | 無料枠のRPD 500/RPM 15が候補中唯一実用水準で、応答約1秒・条文グラウンディング良好を実測(docs/API_CONSTRAINTS.md) |
| UI | Streamlit(1問1答) | @st.cache_resource でモデルを常駐でき、無料デプロイ先と一体で運用できるため |
| デプロイ | Streamlit Community Cloud | クレジットカード登録が構造的に不要な無料ホスティングを9サービス調査した結果の現実解(DEPLOY_OPTIONS.md) |
| MCPサーバ | mcp==2.0.0(公式SDK)+ stdio | Claude Code から条文検索を直接呼び出せる。検索はGemini API非消費(docs/PHASE7C_RESULT.md) |

検索インデックスは事前構築して同梱(313KB)。デプロイ先での埋め込み計算を
回避し、起動時のモデル準備を71秒→約14秒に短縮した(docs/PHASE5A_RESULT.md)。

## 評価

指標の定義は [docs/METRICS.md](docs/METRICS.md)。

### 評価セットと、評価セット自体の検証

- 50問(通常40 + 棄却10)。正解チャンクID・期待条番号・条文からの根拠引用付き
  (docs/PHASE2_RESULT.md)
- **独立検証**: 正解を知らないエージェントに質問文のみを渡して全50問を
  再判定させ、突合の完全一致 **50/50**
- **変異テスト**: 一致率100%だけでは「評価セットが正しい」のか「検証が
  機能していない」のか区別できないため、意図的に誤りを10問混入して検出率を
  測定。**検出率10/10**。ただしエージェント突合(条番号+回答)だけでは
  **8/10**で、evidence(引用)の誤り2件は機械的なsubstring検査のみが検出した。
  検証は両輪で初めて成立する(docs/PHASE2_VALIDATION.md)

### 検索指標の推移(docs/PHASE3_RESULT.md)

| 段階 | 構成 | R@1 | R@3 | R@5 | MRR | 判断 |
|---|---|---|---|---|---|---|
| ベース | ベクトル・全チャンク(解説含む) | 0.575 | 0.925 | 0.950 | 0.751 | ― |
| STAGE1 | 解説を除外(条文+記入例) | **0.825** | 0.925 | 0.950 | **0.881** | **採用** |
| STAGE2 | +種別係数の重み付け | 0.825 | 0.900 | 0.925 | 0.869 | 不採用 |
| STAGE3 | +BM25ハイブリッド(RRF) | 0.625 | 0.900 | 0.950 | 0.762 | 不採用 |
| STAGE4 | +リランカー(評価専用) | 0.925 | 0.975 | 0.975 | 0.950 | デプロイ外 |

※Recall@k(R@k)=正解が上位k件に入る割合、MRR=正解順位の逆数の平均。

### 生成指標(最終構成、docs/PHASE5C_RESULT.md)

- 棄却再現率 **10/10** / 誤棄却 **2/40**(いずれも検索圏外の既知の限界)
- 出典一致: 部分 **38/40** / 完全 **35/40**(検索成功なのに生成が誤った条番号を
  出した例は0件)

### 頑健性テスト(評価セット外の入力20問、docs/PHASE5C_RESULT.md)

デプロイ後の目視確認で「有給」の単語入力が誤棄却される盲点が発覚したため、
単語のみ/口語/長文/表記ゆれの4カテゴリ×5問を追加測定した。

- 検索は誤字(「試傭期間」)含め **20/20 成功**。問題は生成側の棄却判定に集中
- プロンプト修正(棄却基準の明文化+単語入力への概要回答)で誤棄却
  **5/20 → 1/20**。既存50問の棄却再現率10/10は維持(緩めすぎの副作用なし)

## 判断の記録(不採用にしたもの)

うまくいった施策だけでは判断の質は示せないため、実測して捨てたものを記録する。

### BM25ハイブリッド — 不採用

語彙一致検索(BM25)とベクトル検索のRRF融合(順位の逆数和で統合する手法)を
実測した結果、**ベクトル単独より悪化**した(R@1 0.825→0.625)。3分類分析では
「ベクトルで外しBM25で取れた問題は **0問**」、逆にRRF融合で**rank1を8問失った**。
口語の質問と条文の文語の語彙ギャップが大きい本データでは、BM25の得意領域を
活かせる質問がほぼ存在しなかった(docs/PHASE3_RESULT.md)。

### リランカー(ruri-v3-reranker-310m) — デプロイ不採用

リランカー(検索候補をより精密に並べ替える2段目のモデル)は R@1 を
0.825→**0.925** に押し上げることを実測したが、CPU推論のワークメモリで
ピークRSSが **2,551MB**(最省メモリのbatch_size=1でも)となり、デプロイ先の
制約2,048MBを超えるため見送った。評価実験専用として保持している
(docs/PHASE0E_RESULT.md, docs/PHASE3_RESULT.md)。

### Docker デプロイ — 使わなかった経緯

当初候補の Hugging Face Spaces は、公式ドキュメントで**無料アカウントでは
Gradio/Docker Space を新規作成できない**(有料プラン必須)ことが判明。
代替9サービスの調査では、Fly.io は新規向け無料枠を廃止(カード必須)、
Glitch は2025年7月にホスティング自体を終了、Render は512MBでメモリ不足。
カード登録が構造的に不要でPythonが動く現実解が Streamlit Community Cloud
だった(DEPLOY_OPTIONS.md)。

### v2プロンプト — 不採用

空欄条文の扱いに判断順序を明示したv2は、温度固定下の比較で空欄案内の
一貫性が劣り(9問中5問しか維持されず)、記入例のみの条で特定の例を前面に
出す傾向(雛形の選択肢を確定情報として扱わない原則に反する)があったため
v1を採用した。v2は src/generator/prompts/answer_v2_rejected.txt として
保存している(docs/PHASE4_RESULT.md)。

### MCP Resources — 不採用

MCPサーバには Tools のほかに Resources(静的データの公開)を実装できるが、見送った。条文取得は search_kitei で完結して提供情報が増えないこと、条文全文(261KB)の公開はクライアントのコンテキストを不必要に圧迫すること、リポジトリ内では Claude Code がファイルを直接読めることから、複雑化のコストが学習効果を上回ると判断した(docs/PHASE7C_RESULT.md)。

### requirements への mcp 追加 — 分離を選択

mcp==2.0.0 を requirements.txt に足すと、デプロイ先(Streamlit Community Cloud)が自動インストールする依存にデプロイ不要な12パッケージが増えるため、`requirements-mcp.txt` として分離した。MCPサーバ利用者のみ追加インストールする(docs/PHASE7C_RESULT.md)。

## 開発上の発見

- **temperature=0 でも文言は非決定的**。同一入力の3回実行で citations と
  棄却判定は一致したが、answer の文言は3回とも異なった。以後、生成評価は
  ±1問の揺らぎを含むものとして解釈し、1問差で優劣判断をしないルールにした
  (docs/PHASE4_RESULT.md, docs/METRICS.md)
- **指標が良くても実機で盲点が出る**。R@5 0.950 でも「有給」という単語入力は
  誤棄却された。評価セットが「文として整った質問」だけで構成され、実ユーザーの
  入力分布(単語のみ・一人称の相談形式)をカバーしていなかった
  (docs/PHASE5C_RESULT.md)
- **時系列は因果の証拠にならない**。プロンプト更新の直後に本番でエラーが発生し、
  当初は更新が原因と推定されたが、変更前環境(ローカル)での再現試行が推定を
  棄却。実体は Gemini API 側の 503(需要スパイク)だった。この切り分けを機に、
  5xxを「一時的な混雑」として案内するエラー分岐を実装した
  (docs/PHASE5D_RESULT.md)

## ローカルでの実行方法

前提: Windows / Python 3.12 / Gemini API キー(無料枠で可)

```
git clone https://github.com/shota48-lgtm/rag-kitei-qa.git
cd rag-kitei-qa
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
:: .env の GEMINI_API_KEY= にキーを設定する
.venv\Scripts\streamlit run app.py
```

検索インデックス(data/index/)は構築済みを同梱。条文データから再構築する場合:

```
.venv\Scripts\python scripts\fetch_pdf.py     :: 厚労省PDFの取得
.venv\Scripts\python scripts\build_chunks.py  :: パース+チャンク生成
.venv\Scripts\python scripts\build_index.py   :: 埋め込み+FAISS(2回実行でバイト同一を確認済み)
```

### Docker での実行(API)

FastAPI 版(api.py)は Docker でも実行できる。埋め込みモデルはイメージに同梱済みのため、起動時のダウンロードは発生しない。

```
docker build -t rag-kitei-qa:latest .
docker run -d -p 8000:8000 --env-file .env rag-kitei-qa:latest
:: または
docker compose up -d
```

なお、公開デモのデプロイに Docker は使っていない。デプロイ先の Streamlit Community Cloud が Docker 非対応であり、無料で Docker コンテナをホストできる選択肢がなかったためである(コンテナ化は実行環境の再現性担保と MCP サーバの実行環境として残している)。

## MCP サーバ

本プロジェクトの条文検索は MCP(Model Context Protocol)サーバとしても公開している(`mcp_server.py`、stdio トランスポート、SDK: mcp==2.0.0)。Claude Code をはじめとする MCP クライアントから、このリポジトリの検索器を直接ツールとして呼び出せる。

- `search_kitei` — 条文の意味検索。**Gemini API を消費しない。** 条文さえ取得できれば回答は呼び出し側の LLM(Claude)自身が組み立てられるため、生成APIを経由する必然性がない。検索は完全にローカルで完結する
- `answer_kitei` — 検索+Gemini による回答生成(API消費あり)。docstring で「search_kitei で足りる場合は使わない」ことを明示し、既定では使わない想定

### 接続方法(リポジトリ直下に `.mcp.json` を同梱済み)

```
pip install -r requirements-mcp.txt
:: このリポジトリで claude を起動すると .mcp.json の kitei-qa が検出される(初回は承認が必要)
claude mcp list   :: kitei-qa - ✔ Connected と表示されれば成功
```

`.mcp.json` の Python パスは Windows 形式(`.venv/Scripts/python.exe`)のため、macOS/Linux では `.venv/bin/python` に読み替えること。

### Claude Code からの実行結果(実例)

Claude Code(ヘッドレス実行)から search_kitei を「有給休暇はいつから使えますか」で呼んだ実際の出力:

> | # | chunk_id | article_num | article_heading | score |
> |---|----------|-------------|-----------------|-------|
> | 1 | art023_p7 | 23 | 年次有給休暇 | 0.876 |
> | 2 | art023_p1 | 23 | 年次有給休暇 | 0.850 |
> | 3 | art023_p3 | 23 | 年次有給休暇 | 0.849 |

ローカルAPI(Phase 7a)・Dockerコンテナ(Phase 7b)と同一の上位・スコアであり、同じ検索器が3つの経路(Streamlit / FastAPI+Docker / MCP)から一貫して動くことを確認している(docs/PHASE7C_RESULT.md)。

## リポジトリ構成

- `app.py` — Streamlit アプリ本体
- `src/parser` 条文パーサ / `src/chunker` チャンク分割 / `src/generator` 回答生成(プロンプトは prompts/ 配下のテキストファイル)
- `scripts/` — 開発時スクリプト(PDF取得・インデックス構築・各種評価)
- `data/` — チャンク・インデックス・評価セット・測定生データ(stage_results/)
- `docs/` — 各Phaseの記録。**設計判断・実測値・失敗分析はすべてここにある**
- `prompts/` — 開発指示(CANON)の記録

## 制約と免責

- 対象文書は厚生労働省が公開する「モデル就業規則」(令和7年12月版)であり、
  **本リポジトリに当該PDFは含まない**(scripts/fetch_pdf.py で再取得する)
- 本システムの回答は**一次回答であり、法的助言ではない**
- 実際の規程内容は**各企業の就業規則**を確認する必要がある
- 機密情報は投入しない設計(コーパスを公開文書に限定。Gemini API 無料枠は
  入力が製品改善に利用され得るため)
- ライセンス: MIT([LICENSE](LICENSE))。Copyright (c) 2026 Shota Kikuchi

出典: 厚生労働省 モデル就業規則
https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/zigyonushi/model/index.html
