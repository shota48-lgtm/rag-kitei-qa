# PHASE5B_RESULT: GitHub公開と Streamlit Community Cloud デプロイ

- 実施日: 2026-08-04
- 公開URL: **https://rag-kitei-demo.streamlit.app/**
- リポジトリ: https://github.com/shota48-lgtm/rag-kitei-qa (Public)

## 5b-1: GitHub 公開

- 機密情報チェック(push前に2回実施): .env / secrets.toml の追跡なし、
  履歴全体にキー先頭パターン・AIza該当なし、PDF追跡なし。
  40文字以上の英数字連続はURLスラッグとカレンダー表数字列のみ(無害を確認)
- push: main + phase1〜5a の全6ブランチ。追跡ファイル1.4MB
- LICENSE(MIT, Shota Kikuchi)追加、READMEに出典・免責(PDF非同梱・
  一次回答・各社規程の確認要)を追記

## 5b-2: デプロイ

### サインインと権限

- share.streamlit.io に GitHub でサインイン。GitHub OAuth の要求スコープは
  **Personal user data — Email addresses (read-only)(user:email)のみ**
- 認可ボタンがブラウザ自動操作で反応しなかったため、クリックのみPOが手動実施
  (パスワード・2FAの入力は発生せず)

### 設定内容

- Repository: shota48-lgtm/rag-kitei-qa / Branch: main / Main file path: app.py
- App URL: **rag-kitei-demo**(注: 当初指定の rag-kitei-qa は
  「Custom subdomains can't include the term 'qa'」の制約で使用不可。
  'qa' を含まない代替として rag-kitei-demo を採用)
- 設定画面で選択可能だった項目: Repository / Branch / Main file path /
  App URL(任意) / Advanced settings 内に Python version(3.10〜3.14、
  既定3.14 → **3.12を選択**)と Secrets(TOML)
- Secrets: デプロイ実行前に GEMINI_API_KEY をTOML形式で設定
  (値はクリップボード経由で貼り付け、ログ・報告には非出力)

### ビルド

- 開始 13:52 → アプリ表示確認 14:01(**9分以内**。依存インストール+
  モデル約1.2GBのダウンロード込み)
- ビルドエラー・警告による失敗なし(アプリは正常表示。APIキー未設定
  エラーなし=Secrets読み込み成功)

### 動作確認(API 3回のみ)

| 質問 | 表示 | 応答時間 |
|---|---|---|
| 有給休暇はいつから使えますか | 回答「採用日から6か月間継続勤務し、所定労働日の8割以上出勤した労働者に対して年次有給休暇を与えます。」+根拠条文(第23条のチャンク群) | 約10秒以内(体感数秒) |
| 健康保険の保険料率は何%ですか | 棄却「この質問には規程を根拠にお答えできません。/規程に記載がありません。」+理由(該当条文が存在しない) | 8秒以内 |
| 定年は何歳ですか | 回答「規程には複数の定年年齢の例(満60・65・70歳)が記載…実際の適用内容は会社への確認が必要」+第51条記入例4件+「複数の選択肢(記入例)」注記 | 8秒以内 |

- **3問ともローカル実行時と同趣旨の結果で一致**(生成文言は非決定性により
  完全同一ではない。Phase 4 で実測済みの挙動)

## 残課題・備考

- 公開URLをREADMEに追記(本コミット)
- アプリのスリープ(12時間無トラフィック)からの復帰時間は未計測
  (閲覧者のボタン操作で復帰する仕様)

## 変更ログ

- 2026-08-04: 初版作成
