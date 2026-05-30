# /// script
# requires-python = ">=3.11"
# dependencies = ["flet", "requests"]
# ///
"""Flet サンプル1: e-Stat API で統計表をキーワード検索する GUI アプリ。

appID（アプリケーションID）はアプリ起動後に画面上のテキスト欄へ入力する。
キーワードを入れて「検索」を押すと getStatsList を呼び、ヒットした統計表を
一覧（スクロール可能なリスト）に表示する。

このファイルは「デスクトップ実行」と「Web（ブラウザ）実行」の両対応:

- デスクトップ（flet run / uv run）: requests で直接 e-Stat API を叩く。
- Web（flet build web → ブラウザ）: Python は Pyodide 上で動くため raw ソケットや
  requests が使えず、さらに e-Stat API は CORS を許可しない。そこで
  pyodide.http.pyfetch（fetch ラッパ）で取得し、CORS プロキシを経由する。
  プロキシURLは画面の「CORS プロキシ」欄で変更できる（{url} が対象URLに置換される）。

実行:
    uv run flet_app1_search.py            # デスクトップウィンドウで起動
    flet run flet_app1_search.py          # 同上
    flet run --web flet_app1_search.py    # ブラウザで起動（開発用）
    flet build web ...                    # 静的サイトとしてビルド（GitHub Pages 等）

appID は https://www.e-stat.go.jp/api/ で取得（無料登録）。
"""
import asyncio
import sys
import urllib.parse

import flet as ft

BASE = "https://api.e-stat.go.jp/rest/3.0/app/json"

# Pyodide（ブラウザ）上で動いているか。emscripten プラットフォームで判定する。
IS_PYODIDE = sys.platform == "emscripten"

# Web 実行時に使う既定の CORS プロキシ。{url} がエンコード済み対象URLに置換される。
# 公開プロキシは可用性が変わるので、画面の入力欄で差し替え可能にしてある。
DEFAULT_CORS_PROXY = "https://api.allorigins.win/raw?url={url}"


def _text(x) -> str:
    """{'@...':.., '$':'本文'} 形式のことがある値を文字列に正規化する。"""
    return x["$"] if isinstance(x, dict) else ("" if x is None else str(x))


def _as_list(x) -> list:
    """要素1件だと配列にならない API 仕様への対策。"""
    return x if isinstance(x, list) else [x]


async def fetch_json(url: str, cors_proxy: str = "") -> dict:
    """URL を GET して JSON を返す。実行環境に応じて取得方法を切り替える。

    - Web（Pyodide）: pyodide.http.pyfetch を使い、cors_proxy があれば経由する。
    - デスクトップ: requests を別スレッドで実行して UI を固めない。
    """
    if IS_PYODIDE:
        target = url
        if cors_proxy:
            # {url} プレースホルダがあれば置換、無ければ末尾に連結する。
            encoded = urllib.parse.quote(url, safe="")
            target = (
                cors_proxy.replace("{url}", encoded)
                if "{url}" in cors_proxy
                else cors_proxy + encoded
            )
        from pyodide.http import pyfetch  # type: ignore

        resp = await pyfetch(target)
        if resp.status >= 400:
            raise RuntimeError(f"通信エラー: HTTP {resp.status}")
        return await resp.json()

    # --- デスクトップ ---
    import requests

    def _get() -> dict:
        res = requests.get(url, timeout=60)
        res.raise_for_status()
        return res.json()

    return await asyncio.to_thread(_get)


async def search_stats_list(
    app_id: str, word: str, limit: int, cors_proxy: str = ""
) -> tuple[str, list[dict]]:
    """getStatsList を呼ぶ。返り値は (ヒット総数の文字列, 統計表のリスト)。

    通信エラーや API エラーは例外で送出する。
    """
    params = {"appId": app_id, "searchWord": word, "limit": limit}
    url = f"{BASE}/getStatsList?" + urllib.parse.urlencode(params)
    data = await fetch_json(url, cors_proxy)
    body = data["GET_STATS_LIST"]
    if body["RESULT"]["STATUS"] != 0:
        raise RuntimeError(body["RESULT"]["ERROR_MSG"])
    info = body["DATALIST_INF"]
    total = str(info.get("NUMBER", "不明"))
    return total, _as_list(info.get("TABLE_INF", []))


async def main(page: ft.Page) -> None:
    page.title = "e-Stat 統計表検索"
    page.window.width = 760
    page.window.height = 760
    page.scroll = ft.ScrollMode.AUTO

    # --- 入力欄 ---
    app_id_field = ft.TextField(
        label="アプリケーションID（appId）",
        hint_text="e-Stat で取得した API キーを貼り付け",
        password=True,
        can_reveal_password=True,
    )
    proxy_field = ft.TextField(
        label="CORS プロキシ（Web実行時のみ使用 / {url} が対象URLに置換）",
        value=DEFAULT_CORS_PROXY,
        hint_text="例: https://api.allorigins.win/raw?url={url}",
    )
    proxy_note = ft.Text(
        "デスクトップ実行では無視されます。",
        size=11,
        color=ft.Colors.BLUE_GREY,
    )
    word_field = ft.TextField(label="検索キーワード", value="人口", expand=True)
    limit_field = ft.TextField(label="件数", value="20", width=90)

    status = ft.Text(color=ft.Colors.RED)
    spinner = ft.ProgressRing(visible=False, width=20, height=20)
    results = ft.ListView(expand=True, spacing=6, padding=4)

    async def on_search(e: ft.ControlEvent) -> None:
        status.color = ft.Colors.RED
        app_id = app_id_field.value.strip()
        word = word_field.value.strip()
        proxy = proxy_field.value.strip()
        if not app_id:
            status.value = "appId を入力してください。"
            page.update()
            return
        if not word:
            status.value = "キーワードを入力してください。"
            page.update()
            return
        try:
            limit = max(1, min(100, int(limit_field.value or "20")))
        except ValueError:
            status.value = "件数は整数で入力してください。"
            page.update()
            return

        # 検索中の表示にする
        status.value = ""
        results.controls.clear()
        spinner.visible = True
        search_btn.disabled = True
        page.update()

        try:
            total, tables = await search_stats_list(app_id, word, limit, proxy)
        except Exception as ex:  # 通信エラー・API エラー・プロキシ失敗など
            status.value = f"エラー: {ex}"
            status.color = ft.Colors.RED
        else:
            status.value = f"ヒット総数 {total} 件（先頭 {len(tables)} 件を表示）"
            status.color = ft.Colors.GREEN
            for t in tables:
                stat_name = _text(t.get("STAT_NAME"))
                title = _text(t.get("TITLE"))
                survey = _text(t.get("SURVEY_DATE"))
                results.controls.append(
                    ft.Card(
                        content=ft.Container(
                            padding=10,
                            content=ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text(title or "(表題なし)", weight=ft.FontWeight.BOLD),
                                    ft.Text(stat_name, size=12, color=ft.Colors.BLUE_GREY),
                                    ft.Text(
                                        f"統計表ID: {t.get('@id', '')}    調査年月: {survey or '-'}",
                                        size=11,
                                        selectable=True,
                                    ),
                                ],
                            ),
                        )
                    )
                )
        finally:
            spinner.visible = False
            search_btn.disabled = False
            page.update()

    search_btn = ft.Button("検索", icon=ft.Icons.SEARCH, on_click=on_search)
    word_field.on_submit = on_search

    page.add(
        ft.Text("e-Stat 統計表検索", size=22, weight=ft.FontWeight.BOLD),
        app_id_field,
        proxy_field,
        proxy_note,
        ft.Row([word_field, limit_field, search_btn], vertical_alignment=ft.CrossAxisAlignment.END),
        ft.Row([spinner, status]),
        ft.Divider(),
        ft.Container(content=results, expand=True, height=420),
    )


if __name__ == "__main__":
    ft.run(main)
