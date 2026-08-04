# METRICS.md — 評価指標の定義

Phase 2 以降の検索評価で用いる指標の定義。計測実装は scripts/eval_baseline.py。

## 前提

- 評価セット: data/eval_set.json(50問 = 通常40問 + 棄却10問)
- 通常質問の正解: 各問の expected_chunks(チャンクID配列)
- 検索器: ruri-v3-310m 埋め込み + FAISS IndexFlatIP(コサイン類似度)。
  クエリに「検索クエリ: 」、文書に「検索文書: 」のプレフィックスを付与
- コーパス: data/chunks.json の全チャンク(条文本体・解説・記入例。Phase 2 時点で181件)
- 計測母数: 通常質問のうち、独立検証で「完全一致」と判定された問題のみ

## 指標

### Recall@k (k = 1, 3, 5, 10)

検索結果の上位k件に、expected_chunks に含まれるチャンクが**1つでも**含まれる
問題の割合。

Recall@k = (上位k件に正解チャンクを含む問題数) / (計測母数)

正解が複数チャンクある問題(複数条またがり)でも、いずれか1つが入れば正解と
数える(部分正解の重み付けはしない)。

### MRR (Mean Reciprocal Rank)

各問について、正解チャンクが最初に出現する順位 r の逆数 1/r を取り、
全問題で平均した値。上位10件に正解がない場合は 0 とする。

MRR = (1/N) × Σ (1 / r_i)   (r_i > 10 のとき項は 0)

### 難易度別 / カテゴリ別 Recall@5

計測母数を難易度(easy/medium/hard)またはカテゴリで分割し、それぞれの
部分集合内で Recall@5 を計算したもの。分母が小さいため参考値として扱う。

### 棄却質問の観察値(Phase 2 では指標化しない)

棄却質問10問それぞれの top1〜top3 の類似度スコアと、通常質問の top1 スコア
分布(平均/最大/最小)との比較。棄却閾値設計(Phase 4)の材料であり、
合否判定には使わない。

## RRF(Reciprocal Rank Fusion)の融合式(Phase 3 STAGE 3)

ベクトル検索とBM25の順位リストを以下で融合する。

RRF_score(d) = Σ_i 1 / (k + rank_i(d))

- rank_i(d): 手法 i(ベクトル / BM25)における文書 d の順位(1始まり)
- k = 60(初期値)
- RRF_score の降順に並べたものを融合結果とする

BM25 は k1=1.5, b=0.75、トークナイザは Janome
(助詞・助動詞・記号を除外、原形使用、全角数字を半角に正規化)。
※Phase 3 の実測ではハイブリッドがベクトル単独を下回り不採用
(docs/PHASE3_RESULT.md 参照)。定義は再現のため残す。

## 生成評価における temperature 固定(Phase 4 で確立)

- 生成(LLM)を含む評価・A/B比較では、generationConfig に temperature=0、
  topP=1、candidateCount=1 を必ず明示する(src/generator/generator.py の
  GENERATION_CONFIG)。未固定の比較は揺らぎとプロンプト差を分離できない
- ただし gemini-3.5-flash-lite は temperature=0 でも文言レベルでは
  非決定的であることを実測済み(同一入力3回で answer が毎回異なる。
  citations・棄却判定は一致)。生成評価の指標は±1問程度の揺らぎを含む
  ものとして解釈し、1問差での優劣判断をしない

## 変更ログ

- 2026-08-04: 初版作成(Phase 2 CANON STEP 3)
- 2026-08-04: RRF融合式を追記(Phase 3 STAGE 3)
- 2026-08-04: 生成評価のtemperature固定の必要性を追記(Phase 4)
