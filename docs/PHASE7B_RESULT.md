# Phase 7b: Docker によるコンテナ化

実施日: 2026-08-04

## 目的

デプロイ先(Streamlit Community Cloud)は Docker を使わないため、本 Phase の目的はコンテナ化そのものを成果物として残すことである。API(api.py / FastAPI)の実行環境を Dockerfile で明示的に定義し、再現性を担保する。MCP サーバ(Phase 7c)の実行環境としても使用する想定。

## Dockerfile の設計判断

| 論点 | 判断 | 理由 |
|---|---|---|
| ベースイメージ | `python:3.12-slim` | ローカルと同じ Python 3.12。slim はフルイメージ比で約900MB小さく、本アプリはOSレベルの追加パッケージ不要で slim で完結した。alpine は musl libc 由来で PyTorch の動作に問題が起きやすいため不使用(CANON指定) |
| torch の入れ方 | CPU版を `--index-url https://download.pytorch.org/whl/cpu` で明示 | Linux の pip 既定 torch は CUDA 同梱で数GB大きい。本アプリは `device="cpu"` 固定のため CUDA は不要 |
| 埋め込みモデル(ruri-v3-310m, 約1.2GB) | **ビルド時にダウンロードしイメージに含める** | 再現性の担保が本Phaseの目的のため、起動時のネットワーク・HuggingFace Hub 依存を排除した。影響: イメージ +約1.3GB、起動は24秒(モデルDL不要)。実行時DL方式ならイメージは小さいが、初回起動が数分になり、Hub障害時に起動不能になる |
| モデルDLのタイミング | **USER 切替後に実行** | root でDLしてから `chown -R` すると約1.2GBのキャッシュがレイヤーに複製されイメージが倍増するため |
| マルチステージビルド | **不採用** | 全依存が wheel で提供されておりビルド専用ツール(コンパイラ等)を最終イメージから分離する必要がない。分離しても削減はほぼ0で、Dockerfile の複雑化に見合わない |
| レイヤー順序 | requirements.txt → pip install → モデルDL → ソースCOPY | コード変更時に pip install・モデルDLのレイヤーキャッシュが効く構成 |
| 実行ユーザー | 非root(`appuser`) | CANON指定。`useradd --create-home` で作成し、モデルキャッシュは `/home/appuser/.cache/huggingface` に配置 |
| APIキー | イメージに焼き込まない | 実行時に `--env-file .env` / compose の `env_file` で渡す |

### .dockerignore の除外内容と理由

- `.venv/`, `__pycache__/`, `*.pyc` — ホスト環境固有・再生成物
- `.git/`, `.pytest_cache/` — 実行に不要、コンテキスト肥大防止
- `.env`, `.env.example`, `.streamlit/` — **秘匿情報をイメージ・ビルドコンテキストに入れない**
- `data/*.pdf`, `data/stage_results/` — 実行時はインデックス(data/index/)のみ必要
- `docs/`, `prompts/`, `scripts/`, `tests/`, `*.md`, `LICENSE` — 開発時資料・実行に不要
- `app.py` — Streamlit はコンテナ化対象外(CANON指定)
- `Dockerfile`, `docker-compose.yml`, `.gitignore` — イメージ内に不要

## ビルド結果

| 項目 | 値 | 出典 |
|---|---|---|
| ビルド時間(初回) | 約7分(pip install + モデルDL含む。イメージ展開段階でディスク枯渇により失敗) | 2026-08-04 実測 |
| ビルド時間(キャッシュ利用・成功時) | **69秒** | `Measure-Command` 実測 |
| イメージサイズ | **4.7GB**(DISK USAGE)/ 圧縮 CONTENT SIZE 1.19GB | `docker images` 出力 |
| ビルド警告 | なし(ログを WARN/warning で検索しヒット0件) | docker_build2.log |

## 起動と動作確認

| 項目 | 値 | 出典 |
|---|---|---|
| 起動→ /health 応答 | **24.2秒** | `docker run` 時刻とポーリング成功時刻の差、実測 |
| メモリ使用量 | **608.2MiB**(起動直後、検索実行前) | `docker stats --no-stream` |
| /docs | HTTP 200(Swagger UI表示) | Invoke-WebRequest |
| /health | `{"status":"ok","retriever_loaded":true,"api_key_configured":true}` | 実測 |

### /search の結果(2回、API非消費)と Phase 7a との比較

| クエリ | コンテナ実行(今回) | Phase 7a ローカル実行 | 一致 |
|---|---|---|---|
| 有給休暇はいつから使えますか | 1位 art023_p7 score 0.8762 | 1位 art023_p7 0.876 | **一致** |
| 有給 | 1位 art023_p7 score 0.8690 | 1位 art023_p7 0.869 | **一致** |

上位5件の chunk_id 顔ぶれも第23条(年次有給休暇)・第42/43条(代替休暇・休暇等の賃金)で妥当。/answer は Gemini 503 継続の可能性があり API を消費しても情報が増えないため呼んでいない(CANON指定)。

### ローカル実行時との比較

| 項目 | ローカル(Phase 7a) | コンテナ(今回) |
|---|---|---|
| 起動→ /health | 概測で数十秒(モデル読込) | 24.2秒 |
| メモリ(起動後) | RSS 565.8MB | 608.2MiB |
| /search 結果 | 上記 | スコア小数3桁まで一致 |

## docker compose

`docker-compose.yml` を作成(ports 8000:8000、`env_file: .env`)。`docker compose up -d` で起動し /health が ok を返すことを確認、`docker compose down` で正常終了した。

## ディスクイメージの D ドライブ移動(前提作業)

初回ビルドは C ドライブ枯渇(空き11MB)により「read-only file system」でイメージ展開に失敗した。調査・対処は claude ルートの DISK_MANAGEMENT.md に記録。Docker Desktop の Disk image location を `D:\DockerDesktopWSL` へ移動(PO実施)後、再ビルドで成功した。

- 移動確認: VHDX は `D:\DockerDesktopWSL\disk\docker_data.vhdx`(6.2GB)、C:側の旧VHDXは消滅
- ビルド前後で C の空きは 20.31→20.43GB(**消費なし**)、D は 693.57→690.57GB(約3GB消費)— 移動が正しく機能

## Docker Desktop のライセンスと導入方式

- ライセンス: 個人・非商用利用であり、無料条件(従業員250人未満かつ年商1,000万ドル未満)を満たす
- 導入方式: **Per-user installation**(WSL2バックエンド)。開発機に管理者権限がなかったため、管理者権限不要のこの方式を選んだ。docker CLI は `%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin` に配置され、必要時にユーザーPATHへ追加して使う

## なぜ Docker があるのにデプロイに使っていないか

デプロイ先の Streamlit Community Cloud が Docker 非対応(requirements.txt ベースのビルドのみ)であり、無料で Docker コンテナをホストできる選択肢がなかったため。コンテナ化は実行環境の再現性の担保と、Phase 7c(MCPサーバ)の実行環境として残している。

## 変更ログ
- 2026-08-04: 初版作成
