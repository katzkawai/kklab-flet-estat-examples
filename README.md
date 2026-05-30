# kklab-flet-estat-examples

政府統計の総合窓口 **e-Stat** の [API 機能（バージョン 3.0）](https://www.e-stat.go.jp/api/) を、
[Flet](https://flet.dev/) で作った **GUI アプリ**から呼び出すサンプル集です。
Python だけでデスクトップ／Web アプリが書けます。

アプリケーションID（**appId**）は、各アプリの起動後に**画面の入力欄に貼り付ける**方式です。
環境変数やソースへの直書きは不要なので、配布しても安全です。

> 元は [kklab-estats-tutorials](https://github.com/katzkawai/kklab-estats-tutorials)
> の付録として作成したものを、独立したリポジトリに切り出したものです。

---

## サンプル一覧

| ファイル | 内容 | 呼ぶ API |
|---|---|---|
| `flet_app1_search.py` | **統計表検索**。キーワードで統計表を探し、表題・統計表ID・調査年月をカード一覧で表示 | `getStatsList` |
| `flet_app2_metadata.py` | **メタ情報ビューア**。統計表IDを入れると分類事項（`CLASS_OBJ`）ごとに折りたたみパネル＋「コード↔名称」表を表示 | `getMetaInfo` |
| `flet_app3_ranking.py` | **ランキング表示**。統計データを取得し、最新時点で値の大きい順に横棒で上位表示 | `getStatsData` |
| `flet_app4_population_trend.py` | **人口の推移グラフ**。人口データを取得し、推移を matplotlib の折れ線グラフで表示（系列はドロップダウンで切替） | `getStatsData` |

前半3つは「**①表を探す → ②絞り込みコードを調べる → ③データを取って可視化する**」という
e-Stat 利用の典型的な流れに対応しています。アプリ1で見つけた統計表ID（`statsDataId`）を
アプリ2・3の入力欄にコピーして使うと便利です。

アプリ4は ③の発展形で、**人口の推移を折れ線グラフ化**します。既定で統計表ID
`0003448232`（人口推計 都道府県，男女別人口）と全国コード `cdArea=00000` が入っているので、
appId を入れて「取得して描画」を押すだけで日本の総人口の推移が出ます。グラフ描画には
`matplotlib` を使い（依存に追加）、日本語ラベルは IPAexGothic 等の日本語フォントで表示します。

---

## 必要なもの

- [uv](https://docs.astral.sh/uv/)（推奨）。各スクリプトは [PEP 723](https://peps.python.org/pep-0723/)
  のインラインメタデータを持つので、`uv run` だけで依存が自動的にそろいます
  （アプリ1〜3は `flet`, `requests`、アプリ4はこれに `matplotlib` を加えます）。
- e-Stat の **appId**。<https://www.e-stat.go.jp/api/> で無料登録すると取得できます。

---

## 実行方法

```bash
# デスクトップウィンドウで起動
uv run flet_app1_search.py

# flet を入れていれば flet コマンドでも起動できる
flet run flet_app1_search.py

# ブラウザで起動（ヘッドレス環境やリモートで便利）
flet run --web flet_app1_search.py
```

起動したら、画面上部の「アプリケーションID（appId）」欄に自分のIDを貼り付けてから操作します。
動作確認用の統計表IDの例：`0003448232`（人口推計 都道府県，男女別人口）。

Linux で画面が出にくい場合（Wayland 環境など）は X11 を強制すると安定することがあります:

```bash
GDK_BACKEND=x11 LIBGL_ALWAYS_SOFTWARE=1 uv run flet_app1_search.py
```

---

## 実装メモ

- エントリポイントは `ft.run(main)`。画面は `def main(page)` の中で組み立て、`page.add(...)` で配置。
- ボタン等のイベント処理は `async def`。`requests`（ブロッキング）は
  `await asyncio.to_thread(...)` で別スレッドに逃がし、通信中も UI が固まらないようにしています。
- 棒グラフは専用コントロールを使わず `Container` の幅で描画。依存は `flet` と `requests` だけです。
- 執筆時点の **Flet 0.85 系**の API に基づいています。

---

## 出典・ライセンス

- 本サンプルが取得・表示する統計データの出典は
  **「政府統計の総合窓口(e-Stat)」**（<https://www.e-stat.go.jp/>）です。
- API の利用にあたっては
  [e-Stat の利用規約](https://www.e-stat.go.jp/api/api-info/api-info) に従ってください。
  e-Stat API を用いたアプリケーション・成果物には、上記の出典表示（クレジット）が求められます。
