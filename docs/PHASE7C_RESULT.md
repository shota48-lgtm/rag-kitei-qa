# Phase 7c: MCP サーバ化

実施日: 2026-08-04

## 目的

本プロジェクトの検索機能を MCP(Model Context Protocol)サーバとして公開し、Claude Code から呼び出せるようにする。Gemini API を消費しない構成を基本とする(条文さえ取得できれば、回答は呼び出し側の Claude 自身が組み立てられるため)。

## STEP 1: 仕様確認の結果(2026-08-04、すべて公式ドキュメントを実地確認)

- 現行仕様バージョン: **2026-07-28**(出典: https://modelcontextprotocol.io/specification/latest)
- Python 公式SDK: パッケージ名 **`mcp`**、最新 **v2.0.0**(2026-07-28リリース、Python>=3.10)。v2 で `FastMCP` から **`MCPServer`** クラスに変更された大規模改訂(出典: https://github.com/modelcontextprotocol/python-sdk / https://pypi.org/pypi/mcp/json)
- プリミティブ: Tools(モデルが実行する関数)/ Resources(アプリ主導のコンテキスト提供)/ Prompts(ユーザー主導のテンプレート)(出典: 仕様 Features 節)
- Claude Code への接続: `claude mcp add [options] <name> -- <command>`、スコープは local(既定・~/.claude.json)/ project(.mcp.json・VCS共有)/ user(~/.claude.json)(出典: https://code.claude.com/docs/en/mcp)
- トランスポート: stdio(ローカル)/ Streamable HTTP(リモート推奨)/ SSE(非推奨)/ WebSocket(特殊用途)

設計側の想定(FastMCP)と実際の v2.0.0 API(MCPServer)が異なっており、仕様確認の先行が有効だった。

## 設計判断

| 論点 | 判断 | 理由 |
|---|---|---|
| SDK バージョン | `mcp==2.0.0` にパッチまで固定 | リリース直後(2026-07-28)で破壊的変更の可能性があるため |
| トランスポート | stdio | Claude Code と同一マシンで完結し、認証・ポート管理が不要 |
| スコープ | project(`.mcp.json` をリポジトリに同梱) | 第三者が clone してそのまま接続でき、成果物として提示できる |
| Resources | **不採用** | (1)条文取得は search_kitei で足り、Resources を足しても提供情報が増えない (2)条文全文(チャンク261KB)をリソース公開するとクライアントのコンテキストを不必要に圧迫する (3)本リポジトリでは Claude Code がファイルを直接読めるため、静的データの公開経路としての価値が低い。学習効果より複雑化のコストが上回ると判断 |
| ツール分割 | search_kitei(必須)/ answer_kitei(任意) | 検索は Gemini 非消費・回答生成は消費と、コストが本質的に異なるため別ツールに分離。answer_kitei の docstring に「APIを消費する。search_kitei で足りる場合はそちらを使う」と明記し、Claude が不用意に呼ばない設計にした |
| モデル読込 | 起動時(`__main__`)に1回 | ツール呼び出し時の遅延を避ける。プロセス内キャッシュ |
| エラー処理 | `ToolError`(mcp.server.mcpserver.exceptions)に変換 | スタックトレースを返さず、ログは stderr へ、クライアントには短い日本語メッセージのみ |

### stdout を汚さない要件について

stdio トランスポートでは stdout が JSON-RPC の通信路であり、print やログの混入はプロトコルを壊す。本実装では logging を `stream=sys.stderr` で構成し、stdout への出力を一切行わない。sentence-transformers の進捗バー(tqdm)も stderr 出力のため通信路に影響しない。単体テスト(initialize→tools/list→tools/call を stdin/stdout で実行)で、stdout の全行が JSON-RPC としてパース可能であることを確認した。

なお動作確認時、テストハーネス側で stderr をパイプにしたまま読み出さなかったためにバッファ詰まりのデッドロックが発生した(モデル読込の進捗出力が数KBを超えるため)。stderr をファイルへ逃がして解決。stdio サーバをプログラムから起動する際の注意点として記録する。

## .mcp.json と Python 実行パスの判断

```json
{
  "mcpServers": {
    "kitei-qa": {
      "type": "stdio",
      "command": ".venv/Scripts/python.exe",
      "args": ["mcp_server.py"]
    }
  }
}
```

- APIキーは書かない(git管理のため)。answer_kitei は環境変数 `GEMINI_API_KEY` または `.env` から読む
- Python は **プロジェクト相対の venv パス**(`.venv/Scripts/python.exe`)を指定。理由: (1)`python` 裸指定は PATH 依存で、mcp==2.0.0 が入った環境で動く保証がない (2)絶対パスはユーザー名(全角スペース)を含み移植不能 (3)README 記載のセットアップ手順(.venv 作成)と一貫する。制約: パスは Windows 形式であり、macOS/Linux では `.venv/bin/python` に読み替えが必要(README に記載)

## 動作確認

1. **単体起動**(stdio 直結テスト): initialize 応答まで **16.2秒**(モデル読込含む)、tools/list は `search_kitei`・`answer_kitei` の2件、stdout は JSON-RPC のみで汚染なし
2. **Claude Code 接続**: `claude mcp list` → `kitei-qa: .venv/Scripts/python.exe mcp_server.py - ✔ Connected`
3. **Claude Code からの実呼び出し**(ヘッドレス `claude -p`、allowedTools を search_kitei のみに制限):

> | # | chunk_id | article_num | article_heading | score |
> |---|----------|-------------|-----------------|-------|
> | 1 | art023_p7 | 23 | 年次有給休暇 | 0.8761873245239258 |
> | 2 | art023_p1 | 23 | 年次有給休暇 | 0.8504716753959656 |
> | 3 | art023_p3 | 23 | 年次有給休暇 | 0.8494018316268921 |

Phase 7a(ローカルAPI)・Phase 7b(コンテナ)と同一の上位・スコアであり、**Claude Code → MCP → 自作RAG検索** の経路が機能した。Gemini API は消費していない(answer_kitei 未呼び出し)。

## requirements の分離判断

**`requirements-mcp.txt` として分離**した(内容: `-r requirements.txt` + `mcp==2.0.0`)。理由: デプロイ先 Streamlit Community Cloud は requirements.txt を自動インストールするため、そこに mcp を足すとデプロイに不要な依存(cryptography 等12パッケージ)が増え、ビルド時間と障害面が広がる。MCP サーバ利用者のみ `pip install -r requirements-mcp.txt` を実行する。

## 変更ログ
- 2026-08-04: 初版作成
