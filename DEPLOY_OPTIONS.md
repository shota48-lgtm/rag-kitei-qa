# DEPLOY_OPTIONS.md — 無料デプロイ先の代替調査(Phase 0c)

- 調査実施日: 2026-08-04
- 調査方法: 各サービスの公式料金ページ・公式ドキュメントを一次情報としてWebFetchで確認。二次情報(フォーラム・ニュース)は補助のみに使用し、本文中で「参考・非一次情報」と明記。
- 前提条件: 完全無料(クレジットカード登録経路の存在自体を不可)/ Pythonホスト可 / スリープ可 / メモリ最低2GB / 数百MBのリポジトリ同梱ファイルを読み込める / 公開URL発行。
- アカウント登録・支払い情報入力は一切行っていない(文書調査のみ)。

## 比較表

| サービス名 | CC登録要否 | メモリ | ディスク | スリープ条件 | Docker対応 | 前提条件を満たすか |
|---|---|---|---|---|---|---|
| Hugging Face Spaces (CPU Basic) | 記載なし(ただし作成に有料プラン必須) | 16GB | 50GB(非永続) | 未使用一定期間でスリープ(具体値記載なし) | 可(要有料プラン) | ×(無料アカウントでGradio/Docker Space新規作成不可) |
| Streamlit Community Cloud | 不要(GitHubログインのみ) | 690MB〜最大約2.7GB | 最大50GB | 12時間トラフィックなしでスリープ、閲覧者操作で復帰 | 記載なし(実質不可) | ○(条件付き。詳細参照) |
| Render (Free) | 不要(超過時課金にはカード要) | 512MB | 非永続(容量記載なし) | 15分無トラフィックでスピンダウン、復帰最大約1分 | 可 | ×(メモリ512MBで最低2GB未満) |
| Fly.io | 必須(カードまたは$25以上のクレジット前払い) | ―(無料枠なし) | ― | ― | 可 | ×(新規向け無料枠なし・カード必須) |
| Koyeb (Free instance) | 必須($29プリオーソリあり) | 512MB | 2GB SSD | 無トラフィック1時間でスケールtoゼロ | 可 | ×(カード必須・メモリ512MB) |
| PythonAnywhere (Beginner) | 不要 | プロセスあたり3GB上限 | 512MB | 記載なし | 不可 | ×(ディスク512MBで数百MBファイル同梱が実質不可、CPU 100秒/日) |
| Google Cloud Run (Always Free) | 必須(課金アカウント=支払い方法登録が必要) | 構成可能(使用量課金) | 永続なし(インメモリFS) | アイドルで0までスケール(コールドスタート) | 可 | ×(カード等の支払い方法登録が必須) |
| Vercel (Hobby, Python Functions) | 不要(Hobbyに課金サイクル自体が存在しない) | 最大2GB / 1vCPU | 関数バンドル500MB(Large Functionsで最大5GB) | サーバーレス(アクセス時起動、復帰時間記載なし) | 不可(ランタイム方式) | ○(条件付き。詳細参照) |
| Leapcell (Hobby/Free) | 記載なし(一次情報で未確認) | 4GB / 最大3vCPU | 記載なし(イメージ上限10GB) | 記載なし(非稼働時停止のサーバーレス) | 記載なし | 要確認(CC要否未確認・コンピュート月3GB-hoursが極小) |

## 条件を満たすサービス(結論)

**全条件を無条件に満たすサービスは1つもなかった。** 条件付きで候補になり得るのは以下の2つ。

1. **Streamlit Community Cloud**(条件付き○)
   - 満たす: 完全無料・カード不要、Python専用、スリープ復帰可、公開URLあり。
   - 懸念: メモリが「最大約2.7GB」だが保証値ではない(下限690MB、2024-02時点の公式記載値)。数百MBファイルのリポジトリ同梱はGitHub側の制限に依存(公式に上限記載なし)。Streamlitアプリ形式に限定され、Docker不可。
2. **Vercel Hobby(Python Functions / Large Functions)**(条件付き○)
   - 満たす: 課金経路が構造的に存在しない(超過時は課金でなく停止)、メモリ2GB、Large Functionsで最大5GBまでのバンドル同梱可、公開URLあり。
   - 懸念: メモリは上限ちょうど2GB(4GBはPro限定)。Active CPU 月4時間・1リクエスト300秒の制限。コールドスタート毎に埋め込みモデルの読込が走るため初回応答が遅い可能性。非商用・個人利用限定(fair use)。Docker不可。

Leapcell はメモリ4GB・イメージ10GBと仕様面は魅力だが、カード要否が公式一次情報で確認できず、コンピュート月3GB-hours(4GB RAMで実行時間換算ごく短い)のため「要確認」に留める。

## 各サービスの詳細

### 1. Hugging Face Spaces (CPU Basic)

- 無料枠/CC: 公式ドキュメントに「Static Spacesは全員無料。GradioおよびDocker Spacesの作成には有料プラン(個人はPRO $9/月)が必要。無料個人アカウントはZeroGPU上のGradio Spaceを2つまで」と明記。**無料アカウントではCPU BasicのGradio/Docker Spaceを新規作成できない**(CPU Basicの時間課金自体はFREE表記だが、作成に有料プランが必要)。CC登録要否そのものは記載なし。
- スペック: 2 vCPU / 16GB RAM / 50GBディスク(非永続)。
- スリープ: 無料ハードウェアは一定期間未使用でスリープ(具体時間・復帰時間は記載なし)。月間稼働上限: 記載なし。
- 無料枠縮小: **あり**。Gradio/Docker Spacesの無料作成廃止が公式ドキュメントに反映済み(告知記事単体URLは確認できず)。参考・非一次情報: 公式フォーラムで新規無料アカウントがCPU Basicを選択不可との報告(https://discuss.huggingface.co/t/new-free-accounts-cannot-create-cpu-basic-gradio-spaces-only-zerogpu-available/177629)。
- 公開URL: あり(`https://<subdomain>.hf.space`)。
- 出典: https://huggingface.co/pricing / https://huggingface.co/docs/hub/spaces-overview (確認日 2026-08-04)

### 2. Streamlit Community Cloud

- 無料枠/CC: 完全無料(公式に「Totally free」)。GitHubログインのみ、カード要求の記載なし。
- スペック(公式docs、2024-02時点の値): CPU 0.078〜最大2コア、メモリ690MB〜最大約2.7GB、ストレージ最大50GB。
- スリープ: 12時間トラフィックなしでスリープ。閲覧者がボタンクリックで復帰可能(復帰所要時間の数値は記載なし)。月間稼働上限: 記載なし。
- Docker: 記載なし(GitHubリポジトリ上のStreamlitアプリのデプロイのみ)。
- 無料枠縮小(直近1年): 公式発表は確認できず。
- 数百MBファイル同梱: リポジトリサイズ制限の明記なし(GitHub側制限に依存)。
- 公開URL: あり。
- 出典: https://streamlit.io/cloud / https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app / https://docs.streamlit.io/deploy/streamlit-community-cloud/status (確認日 2026-08-04)

### 3. Render (Free)

- 無料枠/CC: 無料枠あり、カード必須の明記なし(支払い方法未登録の場合、帯域等の超過時にサービス停止)。
- スペック: 512MB RAM / 0.1 CPU。永続ディスク非対応(エフェメラル、容量記載なし)。
- スリープ: 15分無トラフィックでスピンダウン、次リクエストで復帰(最大約1分)。月間稼働上限: ワークスペースごと月750時間(スピンダウン中は非カウント)。
- Docker: 可(Dockerfileビルド/プリビルトイメージ両対応)。
- 無料枠縮小(直近1年): 公式発表ベースで確認されず。
- 判定: メモリ512MBで最低2GB要件を満たさず ×。
- 出典: https://render.com/docs/free / https://render.com/docs/compute-plans / https://render.com/docs/docker (確認日 2026-08-04。https://render.com/pricing は動的ページで取得不可)

### 4. Fly.io

- 無料枠/CC: **新規顧客向け無料枠は存在しない**(従量課金のみ。無料枠は2024-10-07以前の旧プラン契約者に限り残存)。「有効なクレジットカードの登録がほぼ必須」と公式に明記。代替はクレジット前払い(最低$25)。無料トライアルの記載なし。
- Docker: 可(Dockerイメージベースのプラットフォーム)。
- 無料枠縮小(直近1年): 直近1年内の新たな変更の公式発表は確認されず(無料枠廃止自体はそれ以前)。
- 判定: ×。
- 出典: https://fly.io/docs/about/pricing/ / https://fly.io/docs/about/billing/ (確認日 2026-08-04)

### 5. Koyeb (Free instance)

- 無料枠/CC: 組織ごとに1つのFreeインスタンスをデプロイ可能だが、**カード登録必須**($29のプリオーソリ=即時取消の与信確保あり)。
- スペック: 512MB RAM / 0.1 vCPU / 2GB SSD。
- スリープ: 無トラフィック1時間でスケールtoゼロ(復帰時間の具体値は記載なし)。月間稼働上限: 記載なし。
- Docker: 可。
- 無料枠縮小(直近1年): 公式ページ上で廃止の記載なし($5.50無料クレジット廃止→Freeインスタンス移行は2024年頃)。
- 公開URL: あり(*.koyeb.app)。
- 判定: カード必須・メモリ512MBで ×。
- 出典: https://www.koyeb.com/pricing / https://www.koyeb.com/docs/faqs/pricing / https://www.koyeb.com/docs/reference/instances (確認日 2026-08-04)

### 6. PythonAnywhere (Beginner)

- 無料枠/CC: 無料Beginnerアカウントあり、カード不要。
- スペック: ディスク512MB、CPU 100秒/日(超過後は低優先度)。メモリはプロセスあたり3GB上限(全アカウント共通)。
- スリープ: 記載なし(料金ページに該当記載なし)。月間稼働上限: 記載なし。
- Docker: 不可(参考・非一次情報: 公式フォーラムでスタッフが提供予定なしと回答 https://www.pythonanywhere.com/forums/topic/33706/)。
- 無料枠縮小(直近1年): 公式発表の記載なし。
- 公開URL: あり(`username.pythonanywhere.com`)。
- 判定: ディスク512MBで数百MBファイル同梱が実質不可のため ×。
- 出典: https://www.pythonanywhere.com/pricing/ / https://help.pythonanywhere.com/pages/RAMLimit/ (確認日 2026-08-04)

### 7. Google Cloud Run (Always Free)

- 無料枠/CC: Always Free枠あり(月200万リクエスト、360,000 GiB秒メモリ、180,000 vCPU秒、北米発アウトバウンド1GB/月)。ただし公式に「Free Tierの利用には課金アカウントが必要」「登録時にクレジットカード等の支払い方法の提供が必要」と明記。**無料枠内利用でも支払い方法登録が必須**。
- スペック: メモリは構成可能(使用量課金)。ディスク永続なし(インメモリFS)。インスタンス上限の具体値は確認ページに記載なし。
- スリープ: アイドル時に0までスケール(コールドスタート。復帰時間の具体値は記載なし)。稼働上限は時間でなくvCPU秒/GiB秒管理。
- Docker: 可(コンテナデプロイが基本)。
- 無料枠縮小(直近1年): 公式ページ上、縮小・廃止の記載なし。
- 公開URL: あり(*.run.app)。
- 判定: 支払い方法登録が必須のため ×。
- 出典: https://cloud.google.com/run/pricing / https://docs.cloud.google.com/free/docs/free-cloud-features (確認日 2026-08-04)

### 8. Vercel (Hobby, Python Functions)【追加候補】

- 無料枠/CC: Hobbyプランは「free forever」。カード要否の明示記載なしだが、公式ドキュメントに「Hobbyには課金サイクルが存在せず、無料枠超過時は課金ではなく30日経過まで機能停止」と明記。**課金経路が構造的に存在しない**。カード入力はPro昇格時のみ。
- スペック: Functionsは最大2GBメモリ / 1vCPU(2GBがデフォルト)。Python関数の非圧縮バンドル上限500MB、Large Functions(新規プロジェクトでデフォルト有効)で最大5GB。ビルド環境は2vCPU/8GB/32GBディスク。
- スリープ: サーバーレス(アクセス時起動、コールドスタートあり。復帰時間の数値は記載なし)。
- 稼働上限: Active CPU 月4時間、Provisioned Memory 360 GB-hrs/月、呼び出し100万回/月、1リクエスト最大300秒。超過時は停止(課金なし)。
- Docker: 不可(ランタイム方式。コンテナデプロイの記載なし)。
- 無料枠縮小(直近1年): 確認した公式ページに縮小の発表なし(2026-06〜07更新のドキュメントで上記を確認)。
- 注意: fair use guidelinesにより非商用・個人利用限定。
- 判定: 条件付き○。
- 出典: https://vercel.com/pricing / https://vercel.com/docs/plans/hobby / https://vercel.com/docs/functions/limitations (確認日 2026-08-04)

### 9. Leapcell (Hobby/Free)【追加候補】

- 無料枠/CC: 無料Hobbyプランあり。カード要否は公式料金ページ・docsに**記載なし**(一次情報で未確認)。
- スペック: プロジェクトあたり最大3vCPU / 4GB RAM、20プロジェクトまで。ディスク記載なし。イメージサイズ上限10GB。
- スリープ: 記載なし(非稼働時停止のサーバーレス方式)。
- 稼働上限: サーバーレス呼び出し10万回/月、コンピュート3 GB-hours/月、ビルド60分/月、egress 2GB/月、リクエストタイムアウト15分。※4GB RAM構成では3 GB-hoursは実行時間換算でごく短く、常用には厳しい可能性が高い。
- Docker: 記載なし(ビルドパック方式の記載のみ)。
- 無料枠縮小(直近1年): 公式発表は確認できず。
- 判定: 要確認(CC要否・コンピュート上限)。
- 出典: https://leapcell.io/pricing / https://docs.leapcell.io/limit/ / https://docs.leapcell.io/fair-use/ (確認日 2026-08-04)

### 調査したが不採用とした候補

- **Modal**: 公式Billingドキュメントに「支払い方法の登録が必須」と明記($30/月の無料クレジットはあるがカード前提)。出典: https://modal.com/docs/guide/billing
- **Replit (Starter)**: カード不要だが、無料公開アプリは1つのみで「公開リンクは30日後に自動停止」と公式に明記。第三者の継続アクセス要件を満たさない。出典: https://docs.replit.com/billing/plans/starter-plan
- **Glitch**: 2025年7月8日にアプリホスティング自体を終了(公式発表)。出典: https://blog.glitch.com/post/changes-are-coming-to-glitch/
- **Deta Space**: 2024年にサービス終了済み(既知情報のため候補から除外)。

## 変更ログ

- 2026-08-04: 初版作成(Phase 0c CANONに基づく文書調査。9サービス+不採用4候補)
