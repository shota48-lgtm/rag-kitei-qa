# PROJECT_SUMMARY — rag-kitei-qa 総括

作成日: 2026-08-04。各数値の出典は括弧内のドキュメントを正とする。

## 1. Phase 一覧と確定事項

| Phase | 内容 | 確定したこと |
|---|---|---|
| 0 | 実現性spike | ruri-v3 CPU動作合格(最大0.104s/文)。検索は3問中明確合格1問で不合格。HF Spaces無料枠でGradio/Docker Space新規作成に有料プラン必須と判明(PHASE0_RESULT.md) |
| 0b | 検索再検証 | プレフィックス(`検索クエリ: `/`検索文書: `)必須化で検索5/5合格。HF Spaces不採用、Streamlit Community Cloud に確定(PHASE0B_RESULT.md) |
| 0c | デプロイ先調査 | 9サービス調査。無条件合格は0、条件付き○は Streamlit Community Cloud と Vercel Hobby(DEPLOY_OPTIONS.md) |
| 0d | メモリ実測 | リランカー込みピークRSS 2505.2MBで基準2048MB超過。Streamlit初回起動71.4秒(PHASE0D_RESULT.md) |
| 0e | 本番相当再測定 | batch_size=1でも2550.7MB。超過の支配要因はリランカーCPU推論(+約1.9GB)と確定(PHASE0E_RESULT.md) |
| 1 | パーサ+チャンク | 総チャンク181(条文本体85/記入例16/解説79)、附則の名前空間分離(PHASE1_RESULT.md) |
| 2 | 評価セット | 50問(通常40+棄却10)。独立検証で完全一致50/50。ベースライン R@1 0.575(PHASE2_RESULT.md) |
| 2v | 評価の検証 | 変異テストで検出率10/10。エージェント突合のみでは8/10で、機械的evidence検査との両輪が必須(PHASE2_VALIDATION.md) |
| 3 | 検索改善 | 解説除外(条文本体+記入例102チャンク)で R@1 0.825/MRR 0.8812。BM25ハイブリッド・重み付けは実測で不採用(PHASE3_RESULT.md) |
| 4 | 回答生成 | 4a'方式(1リクエスト、k=5、v1プロンプト、temperature=0)。棄却再現率10/10、誤棄却2/40(PHASE4_RESULT.md) |
| 5a | Streamlitアプリ | インデックス同梱で起動71秒→約14秒。応答1.4〜1.7秒、ピークRSS 1,476.8MB(PHASE5A_RESULT.md) |
| 5b | デプロイ | https://rag-kitei-demo.streamlit.app/ 公開。応答8〜10秒以内(粗い計測)(PHASE5B_RESULT.md) |
| 5c | 頑健性 | 評価セット外20問で誤棄却5/20→v3プロンプトで1/20。既存の棄却再現率10/10維持(PHASE5C_RESULT.md) |
| 5d | 障害切り分け | 本番エラーの原因はGemini 503(需要スパイク)でデプロイと無関係。5xxを「一時的な混雑」案内に分類(PHASE5D_RESULT.md) |
| 6 | README | 成果物としてのREADME完成(R@1を筆頭指標に)(git履歴) |
| 7a | FastAPI化 | /health・/search(Gemini非消費)・/answer。検索器を src/retriever.py に共通化。テスト14 passed(PHASE7A_RESULT.md) |
| 7b | Docker化 | python:3.12-slim+CPU torch+モデル同梱+非root。イメージ4.7GB、起動24.2秒(PHASE7B_RESULT.md) |
| 7c | MCPサーバ化 | mcp==2.0.0/stdio。search_kitei(API非消費)をClaude Codeから実呼び出し成功(PHASE7C_RESULT.md) |

## 2. 当初計画から変更した判断

| 項目 | 当初 | 変更後 | 理由 |
|---|---|---|---|
| デプロイ先 | HF Spaces | Streamlit Community Cloud | 公式docsで無料アカウントはGradio/Docker Spaceを新規作成不可(有料PRO必須)、ZeroGPUはGPU 5分/日と判明(PHASE0/0B_RESULT.md) |
| BM25ハイブリッド | 採用予定(Phase 1冒頭で確定扱い) | 不採用 | 実測でR@1 0.825→0.625に悪化。「ベクトルで外しBM25で取れた問題は0問」、RRF融合でrank1を8問喪失(PHASE3_RESULT.md) |
| リランカー | デプロイ予定 | 評価専用 | R@1 0.925への改善を実測したが、batch_size=1でもピーク2550.7MBでデプロイ先の2048MB制約超過(PHASE0E/PHASE3_RESULT.md) |
| Docker | デプロイに使用予定 | ローカル+MCP実行環境 | Streamlit Community CloudがDocker非対応で、無料でDockerをホストできる選択肢がなかった(DEPLOY_OPTIONS.md, PHASE7B_RESULT.md) |

## 3. 実測値の一覧

### 検索(40問、PHASE2/PHASE3_RESULT.md)

| 構成 | R@1 | R@5 | MRR |
|---|---|---|---|
| ベースライン(全181チャンク) | 0.575 | 0.950 | 0.751 |
| **最終(条文本体+記入例102)** | **0.825** | **0.950** | **0.8812** |
| 参考: リランカー(評価専用) | 0.925 | 0.975 | 0.9500 |

### 生成(最終構成 v3、PHASE5C_RESULT.md)

- 棄却再現率 10/10 / 誤棄却 2/40(q023・q036、検索圏外)
- 出典一致: 部分 38/40 / 完全 35/40(検索成功なのに生成が誤った条番号を出した例は0件)
- 頑健性20問: 検索20/20成功、誤棄却1/20(r015のみ)

### メモリ・時間

| 項目 | 値 | 出典 |
|---|---|---|
| ローカル応答(Streamlit) | 1.4〜1.7秒/問 | PHASE5A_RESULT.md |
| クラウド応答 | 8〜10秒以内(粗い計測) | PHASE5B_RESULT.md |
| ローカルピークRSS(最終構成) | 1,476.8MB | PHASE5A_RESULT.md |
| リランカー込みピーク(不採用理由) | 2,550.7MB(batch=1) | PHASE0E_RESULT.md |
| モデル読込 | 71.4秒 → 約14秒(インデックス同梱後) | PHASE0D/5A_RESULT.md |
| Dockerイメージ | 4.7GB(圧縮1.19GB)、起動→/health 24.2秒、608.2MiB | PHASE7B_RESULT.md |
| FastAPI /search | 約2.2秒/問(Gemini非消費) | PHASE7A_RESULT.md |
| MCP initialize応答 | 16.2秒 | PHASE7C_RESULT.md |
| Gemini応答(生成のみ) | 約1.05秒 | API_CONSTRAINTS.md |

## 4. API消費の総量

各Phaseの記録の積算(出典: API_CONSTRAINTS.md および各PHASE_RESULT.md):

| 時点 | 消費 | 累計 |
|---|---|---|
| 疎通確認(Phase 0系) | 7 | 7 |
| Phase 4 方式比較(4a 50+4b 80+4a' 50) | 180 | 187 |
| Phase 4 追加修正の再測定 | 50 | 237 |
| Phase 4 temperature検証 | 103 | 340 |
| Phase 5a/5b 動作確認 | 3+3 | 346 |
| Phase 5c 頑健性(20)+5c-2(70) | 90 | 436 |
| Phase 5d 検証 | 1 | 437 |
| Phase 7a /answer(503確認) | 1 | **438** |

Phase 7b・7c は生成APIを消費していない(検索のみ)。無料枠は RPD 500/RPM 15(gemini-3.5-flash-lite)であり、1日での最大消費は Phase 4 の評価バッチ。全スクリプトにリクエスト間5秒待機を実装。

## 5. 未着手のまま残した項目

何をやっていないかの把握も判断能力の一部であるため、隠さず列挙する。

1. **q023 / q036 の検索圏外(既知の限界)** — 「給料の前払い」「休みの日に仕事を頼まれたら」の2問は最終構成でも上位5件に正解が入らず誤棄却として残存。BM25・重み付け・リランカーまで測定済みで、デプロイ可能な改善手段は使い切っている。誤棄却時の応答は「記載がありません」で安全側(PHASE3/4_RESULT.md)
2. **q038 の割増率25%の明示** — 深夜割増の質問で、4プロンプトパターンすべてが25%の明示に至らなかった。第40条で25%が計算式の係数(×0.25)として現れるためで、対処にはチャンク設計側の変更が必要(PHASE4_RESULT.md)
3. **Ragas による回答品質評価** — faithfulness / answer relevancy 等の体系的な自動評価は未実施。現在の生成評価は出典一致と棄却判定に限られる
4. **Arize Phoenix によるトレーシング** — 検索〜生成のトレース可視化・本番監視は未導入。本番の障害検知は現状ユーザー報告頼み
5. **開発プロジェクト本体の D ドライブ移行** — C枯渇対策としてキャッシュ類のみD移行済み(DISK_MANAGEMENT.md)。プロジェクト本体(OneDrive配下)の移行は独立タスクとして未実施
6. **単語入力時の項の優先順位(既知の挙動・対処見送り)** — 実機確認(2026-08-04、503解消後にPOが確認)で観測。「有給」という単語入力に対し、第23条は正しく取得されるが、検索1位が art023_p7(第7項=繰越に関する条項)となり、回答が繰越の説明から始まる。ユーザーが単語検索で最も知りたいのは「いつから使えるか」「何日もらえるか」であると推測されるため、情報の優先順位が実用上は最適でない。対処には「単語検索時は条全体を返す」等の分岐が必要となり、Phase 3 で確定した検索構成の変更と全指標の測り直しが発生する一方、改善幅は不確実。条文の取得自体は正しく誤答ではないため、既知の挙動として記録し対処を見送る。Phase 3 で条単位から項単位の分割を導入した際の想定内の副作用だが、実機確認で初めて具体的な形として観測された
7. その他の細部: r015(引っ越し→届出の含意読み取り失敗、v3でも残存)、art040_p2 の分割基準超過(1,261文字)、【参考】系5件の帰属方式のPO裁定未取得、Streamlit Community Cloud のメモリ保証なし(OOM可能性)

## 変更ログ
- 2026-08-04: 初版作成(Phase 7c 完了処理)
- 2026-08-04: 未着手項目6を追加(単語入力時の項の優先順位。実機確認で観測、対処見送り)
