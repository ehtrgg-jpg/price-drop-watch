# 自動マネタイズ：ランキング値下げウォッチ

設計書兼ルールブック。このリポジトリで作業するときは必ずここに従う。

## 1. 何を作るか

ショッピングモールの公式ランキングAPIを毎日取得し、**「前回より値下がりした商品」「順位が急上昇した商品」「観測期間内の最安値」**を自動検出して掲載する静的サイト。

- 価値の源泉：モール本体のランキングには無い「価格と順位の時系列差分」。日々蓄積する独自データで、生成AI不要。
- データ源：**Yahoo!ショッピング**（高評価トレンドランキングAPI）。楽天市場は管理画面がメンテナンス中（2026-11-09〜、復旧未定）のため保留。`config.json` の `source` で切り替える。
- 収益化ルート
  1. **Amazonアソシエイト**：JANコードがある商品に「Amazonで探す」（検索結果へのリンク）を付ける。公開初日から有効。
  2. **バリューコマース**（Yahoo!ショッピングのアフィリエイト）：サイト公開後に申請。承認後 `YAHOO_VC_AFFILIATE_URL` を設定すると、APIが返す商品URLがアフィリエイトURLに置き換わる。
  3. **楽天アフィリエイト**：管理画面の復旧後に追加。
  4. **Google AdSense**：`config.json` の `adsense_client` を設定すると全ページに挿入される。
- 顧客対応・在庫・発送：なし。
- ランニングコスト：0円（GitHub Actions + GitHub Pages の無料枠、APIは無料、LLM API不使用）。

## 2. アーキテクチャ

```
オーナーの PC（タスクスケジューラ「price-drop-watch daily」、毎日 06:10 JST）
  └─ scripts/run_daily.ps1
       └─ src/fetch.py   ランキングAPI → data/snapshots/YYYY-MM-DD.json
       └─ src/history.py スナップショット → data/price_history.json（商品ごとの直近90日の価格・順位）
       └─ src/watch.py   定番品（config.json の watchlist）の全店の新品最安値 → data/watch/ と data/watch_history.json（失敗してもランキングは公開する）
       └─ tests/         判定と履歴のテスト（失敗したら push しない）
       └─ data/ をコミットして push
GitHub Actions（build-and-deploy、data/snapshots への push で起動）
  └─ src/build.py   スナップショット群 → site/ (静的HTML, sitemap.xml, robots.txt)
  └─ site/ を GitHub Pages へデプロイ
```

取得を PC で行う理由：Yahoo!のAPIは GitHub のサーバー（海外）からの要求を 403 で拒む（2026-12-14 に確認。日本の回線からは 200）。
PC が消えていた日は、その日のスナップショットが抜けるだけ（`StartWhenAvailable` で次に起動したときに実行）。ログは `logs/`（コミットしない）。

- 言語：Python 3.10+、**標準ライブラリのみ**（依存ゼロ＝壊れにくい）。
- 状態はすべて `data/snapshots/*.json`（1日1ファイル）。DBなし。
- `site/` は生成物。コミットしない（.gitignore済み）。
- リポジトリ：`ehtrgg-jpg/price-drop-watch`（公開。2026-12-14 に `Monetization_261114`（ranking-watch）から分けた。元には影響させない）。公開URLは `config.json` の `base_url`。

### 生成されるページ

| ページ | 内容 |
|---|---|
| `watch-<JAN>.html` | 定番品の最安値の推移（毎日生成。価格が動くか7日たつまで noindex） |
| `index.html` | 全ジャンル横断の値下げ・急上昇・新着ランクイン |
| `genre-<ID>.html` | ジャンル別の値下げ商品とランキング |
| `item-<商品コード>.html` | 商品別の価格推移（グラフ＋観測記録の表）。**2日以上観測できた商品だけ**生成する（1日分だけの薄いページを出さない）。圏外になった商品も保持期間内は残し、「最終観測日」を明示する |

グラフは価格の単一系列のみ。順位は表で見せ、2軸グラフにはしない。

### ファイル

| パス | 役割 |
|---|---|
| `config.json` | サイト名、公開URL、データ源、ジャンル、AmazonのトラッキングID、AdSense ID、保持日数 |
| `src/fetch.py` | 取得。`--sample` でAPIキー無しのダミーデータ生成、`--date` で日付指定 |
| `src/build.py` | 判定結果の組み立てとHTML生成 |
| `src/history.py` | 価格の履歴（`data/price_history.json`、90日分、1商品1行）。何度実行しても同じ結果 |
| `src/watch.py` | 定番品の最安値。公式の商品検索API（V3 itemSearch）を JAN コードで1品1回。訳あり・保証開始済み・中古・バラ売り・箱不良と、中央値の8割より安い出品は除く |
| `src/truedrop.py` | 「本当の値下げ」の判定（下の7番） |
| `tests/test_truedrop.py` | 判定・履歴・外部リンクのテスト（`python -m unittest discover -s tests`） |
| `DESIGN.md` | 画面のデザインの決まり |
| `.github/workflows/daily.yml` | 定期実行とデプロイ |

### コマンド

```bash
python src/fetch.py --sample --date 2026-11-13   # ダミーデータ（テスト用）
python src/fetch.py                              # 本番取得（環境変数が必要）
python src/build.py                              # site/ を生成
python -m http.server 8000 --directory site      # ローカル確認
```

### 環境変数（GitHub では Secrets）

| 名前 | 必須 | 内容 |
|---|---|---|
| `YAHOO_APP_ID` | ○ | Yahoo!デベロッパーネットワークの Client ID（PC のユーザー環境変数。GitHub の Secrets にもあるが Actions では使わない） |
| `YAHOO_VC_AFFILIATE_URL` | △ | バリューコマースの referral URL（`...referral?sid=...&pid=...&vc_url=` の形、URLエンコード前）。未設定なら通常リンク |
| `RAKUTEN_APP_ID` / `RAKUTEN_AFFILIATE_ID` / `RAKUTEN_ACCESS_KEY` / `RAKUTEN_API_URL` | △ | `source` を `rakuten` にする場合のみ |

AmazonのトラッキングIDはリンクに含まれる公開情報なので `config.json` の `amazon_tag` に置く。

**Amazon の規約の危険（2026-12-18 確認、オーナーが承知のうえで残す決定）**：参加要件 第6条(y) は「甲が別途合意しない限り」サイトに価格の記録や通知の機能を禁じ、第6条(z) は Amazon 以外の店の商品の宣伝に Amazon の仕組みを使うことを禁じている。このサイトは両方に当たりうる。Amazon の未払い報酬が月3,000円を超えたら、外すか Amazon に確かめるかをオーナーに決め直してもらう。詳しくは `../docs/monetization_options_2026-12.md`。
バリューコマース（2026-12 から NAINS AFFILIATE に改名）の紹介リンクも公開情報なので、承認後に `config.json` の `vc_referral`（`https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=..&pid=..&vc_url=` の形）に置く。設定すると `build.py` の `mall_url()` が全ページの Yahoo! へのリンク（古い記録のものも含む）を紹介リンクで包む。空なら何も変わらない。2026-12-17 にオーナーが申し込み済み、審査待ち（サイトID 3793309、Yahoo!ショッピング（プログラム 2136156）とは提携済み、MyLink の pid 892779069）。入れる値は `https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=3793309&pid=892779069&vc_url=`。**2026-12-20 に審査が通り、設定済み**（商品ページに `sc_e=afvc_shp_3793309` 付きで着くことを確認）。審査中はこの値で NAINS AFFILIATE の宣伝ページに飛んでいた。

## 3. 絶対ルール

1. **スクレイピング禁止**。データ取得は公式APIのみ。レート制限は1リクエスト/秒以下を守る。
2. **取得失敗時は公開しない**。全ジャンル失敗なら `fetch.py` は非ゼロ終了し、ワークフローを止める（空サイトを出さない）。
3. **広告表記を消さない**。全ページに「PR／アフィリエイト広告を利用」の表記（ステマ規制対応）、Amazonアソシエイトの表記、「モール公式ではない」旨の注記を必ず残す。アフィリエイトリンクは `rel="sponsored nofollow"`。
4. **APIクレジットを改変しない**。Yahoo!のクレジットは指定HTMLをそのまま、ページ最下部に置く。CSSで色やサイズを変えない（`build.py` の `SOURCES` と `.credit`）。
5. **Amazonの価格・在庫・評価を掲載しない**。Amazonの商品APIを使えるようになるまで、Amazonへは「探す」リンクだけを出す。Amazonのページからの自動取得もしない。
6. **価格は取得時点のものと明示**。各ページに取得日時を表示し、「最新価格はリンク先で確認」と書く。
7. **嘘の煽りを書かない**。「最安値」は「当サイト観測期間内の最安」とだけ表現する。値下げ率は実測差分のみ。
   「本日の値下げ」に載せるのは `truedrop.py` の条件をすべて満たす商品だけ：直近30日の観測7日以上（記録が7日分たまるまでは暫定で3日以上）、今日の価格が過去30日の最安以下（1%以内まで可）、過去30日の中央値（平常価格）より3%以上かつ100円以上安い。平常価格より高ければ前日比で下がっていても載せない。打ち消し線は前日の価格ではなく平常価格。
   価格.com・Keepa へのリンクは出さない（2026-12-17 オーナー決定：紹介料にならない出口で、Keepa は Amazon の紹介料を上書きしうるため）。向こうの価格も取得・掲載しない。
   Amazon へは全商品に検索リンクを出す（JANコード、なければ商品名の先頭の語句）。楽天へも同じ形で検索リンクを出す（`config.json` の `rakuten_id`、楽天アフィリエイト。2026-12-18 追加、サイト登録済み）。外へ出るリンクは、紹介料が付くもの（Amazon、楽天、承認後の Yahoo!）だけにする。
8. **商品名・画像はAPIが返したものをそのまま使用**し、改変やレビュー文の転載はしない。
9. **LLMで量産記事を作らない**（Googleのスケールドコンテンツ・スパムポリシー回避）。ページの独自性はデータ差分で担保する。
10. APIキーなどの秘密情報をリポジトリにコミットしない。
11. 依存パッケージを追加しない。必要になったらこのファイルに理由を書いてから。
12. `data/snapshots/` にサンプルデータ（`"sample": true`）をコミットしない。
13. 外部のスクリプトは Cloudflare Web Analytics の計測コードだけ（2026-12-17 オーナー決定。Cookie なし、無料。`config.json` の `cf_beacon_token` は公開情報）。来た人数と、そのうち Amazon を押した割合を測るため。ほかの解析・トラッキングは足さない。

## 4. 要確認事項

- Yahoo!のジャンルカテゴリID（`config.json`）は 2026-12-14 にAPIの応答と照合済み（2505 家電、2502 スマホ・PC、2498 食品、2501 コスメ、2508 キッチン、2506 家具、2513 アウトドア）。
- Yahoo!のランキングAPIの応答形式は、ドキュメントの項目定義から実装した。初回の本番取得で件数と中身を確認する。
- LINEヤフー共通利用規約・Yahoo!デベロッパーネットワークのガイドラインのうち、取得データ（価格）の保存期間に関する条項。制限がある場合は `keep_days` を短くする。
- 楽天：新API基盤（accessKey、許可ドメイン）の要否、価格データの保存期間。

## 5. ロードマップ

- [x] MVP：取得 → 差分 → 静的サイト → 定期実行
- [x] 商品別の価格推移ページ（ロングテールSEO）
- [x] Yahoo!ショッピング対応、Amazon検索リンク
- [x] `YAHOO_APP_ID` で初回の本番取得とPages公開（2026-12-14）
- [ ] バリューコマース申請 → `YAHOO_VC_AFFILIATE_URL` 設定（オーナーは未登録。2026-12-15 に「後でやる」と決定。記録が1〜2週間溜まってから新規登録→申請）
- [x] Search Console 登録、sitemap送信（2026-12-15。確認ファイル `static/googlee456a0e518adf01e.html` は消さない）
- [x] Amazonアソシエイトのサイト一覧に公開URLを追加（2026-12-15）
- [ ] 楽天の復旧後、2つ目のデータ源として併載
- [ ] 観測日数が貯まったら AdSense 申請
- [ ] X / Bluesky への「本日の値下げTOP3」自動投稿（各APIの無料枠内）
