# /// script
# requires-python = ">=3.11"
# dependencies = ["flet", "requests", "matplotlib"]
# ///
"""Flet サンプル4: e-Stat の人口データを取得し推移を matplotlib で折れ線表示する GUI アプリ。

appID は画面上のテキスト欄に入力する。既定では「人口推計（都道府県，男女別人口）」の
統計表ID 0003448232 と全国コード cdArea=00000 が入っているので、appId を入れて
「取得して描画」を押すだけで日本の総人口の推移グラフが出る。

仕組み:
  1. getStatsData を呼び、コードを名称に直した tidy な行を作る（サンプル3と同じ要領）。
  2. 時間軸以外の次元（表章・男女・人口区分 など）の組み合わせごとに「系列」を作る。
  3. 「全国・男女計・総人口」のような総数系列を自動で選び、年次順に matplotlib で描画。
  4. ドロップダウンで別の系列（例: 男 / 女、日本人人口 など）に切り替えられる。

matplotlib の図は PNG にして base64 で ft.Image に表示する（追加コントロール不要）。
日本語ラベルは IPAexGothic 等の日本語フォントを使う。統計表IDはサンプル1で検索、
絞り込みコードはサンプル2のメタ情報ビューアで調べられる。

実行:
    uv run scripts/flet_app4_population_trend.py      # デフォルト＝ローカルの Web で起動（ブラウザが開く）
    flet run scripts/flet_app4_population_trend.py    # デスクトップウィンドウで起動
"""
import asyncio
import base64
import io

import flet as ft
import requests

import matplotlib
matplotlib.use("Agg")  # GUI を使わず PNG に書き出す
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker

BASE = "https://api.e-stat.go.jp/rest/3.0/app/json"

# 動作確認用の既定値（日本の総人口の推移が出る）。
DEFAULT_STATS_DATA_ID = "0003448232"  # 人口推計 都道府県，男女別人口－総人口，日本人人口
DEFAULT_CD_AREA = "00000"             # 全国（空欄にすると全地域を取得）

# 「総数」系列を自動選択するときに優先するキーワード。
TOTAL_HINTS = ("総人口", "男女計", "総数", "全国", "総計", "計", "総")


def _pick_japanese_font() -> str | None:
    """matplotlib が使える日本語フォント名を1つ返す（無ければ None）。"""
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("IPAexGothic", "IPAGothic", "Noto Sans CJK JP",
                 "BIZ UDGothic", "TakaoGothic", "VL Gothic"):
        if name in available:
            return name
    return None


_JP_FONT = _pick_japanese_font()
if _JP_FONT:
    plt.rcParams["font.family"] = _JP_FONT
plt.rcParams["axes.unicode_minus"] = False  # マイナス記号の豆腐化を防ぐ


def _as_list(x) -> list:
    """要素1件だと配列にならない API 仕様への対策。"""
    return x if isinstance(x, list) else [x]


def fetch_stats_data(app_id: str, sid: str, limit: int, cd_area: str) -> tuple[str, list[dict]]:
    """getStatsData を呼び (統計表タイトル, tidy な行のリスト) を返す。

    各行は {'value': float, 'unit': str, 'time_code': str, 'time_name': str,
            'dims': {次元表示名: 名称, ...}} の辞書。dims は時間軸を除いた次元。
    """
    params = {"appId": app_id, "statsDataId": sid, "limit": limit, "metaGetFlg": "Y"}
    if cd_area:
        params["cdArea"] = cd_area
    res = requests.get(f"{BASE}/getStatsData", params=params, timeout=120)
    res.raise_for_status()
    body = res.json()["GET_STATS_DATA"]
    if body["RESULT"]["STATUS"] != 0:
        raise RuntimeError(body["RESULT"]["ERROR_MSG"])
    sdata = body["STATISTICAL_DATA"]

    title = sdata.get("TABLE_INF", {}).get("TITLE", "")
    title = title["$"] if isinstance(title, dict) else str(title)

    # メタ（CLASS_OBJ）から「次元id → {コード: 名称}」と「次元id → 表示名」を作る
    objs = _as_list(sdata["CLASS_INF"]["CLASS_OBJ"])
    code2name = {o["@id"]: {c["@code"]: c["@name"] for c in _as_list(o["CLASS"])} for o in objs}
    id2label = {o["@id"]: o.get("@name", o["@id"]) for o in objs}

    rows = []
    for v in _as_list(sdata["DATA_INF"]["VALUE"]):
        try:
            value = float(v.get("$"))
        except (TypeError, ValueError):
            continue  # 「-」など数値化できない値は除外
        row = {"value": value, "unit": v.get("@unit", ""),
               "time_code": "", "time_name": "", "dims": {}}
        for key, code in v.items():
            if not key.startswith("@") or key == "@unit":
                continue
            dim = key[1:]                       # 例: '@cat01' → 'cat01'
            name = code2name.get(dim, {}).get(code, code)
            if dim == "time":
                row["time_code"] = code
                row["time_name"] = name
            else:
                row["dims"][id2label.get(dim, dim)] = name
        rows.append(row)
    return title, rows


def build_series(rows: list[dict]) -> dict[tuple, dict]:
    """時間軸以外の次元の組み合わせごとに系列をまとめる。

    返り値: { 次元名タプル: {'label': 表示名, 'unit': 単位,
                            'points': [(time_code, time_name, value), ...]} }
    """
    series: dict[tuple, dict] = {}
    for r in rows:
        key = tuple(sorted(r["dims"].items()))
        s = series.get(key)
        if s is None:
            label = " / ".join(name for _, name in key) or "(系列)"
            s = series[key] = {"label": label, "unit": r["unit"], "points": []}
        s["points"].append((r["time_code"], r["time_name"], r["value"]))
    # 各系列を時点順（time コードの昇順）に整える
    for s in series.values():
        s["points"].sort(key=lambda p: p[0])
    return series


def _total_score(key: tuple) -> int:
    """系列キーに『総数』らしさのスコアを付ける（大きいほど総数寄り）。"""
    text = " ".join(name for _, name in key)
    return sum(text.count(h) for h in TOTAL_HINTS)


def render_chart_base64(s: dict, table_title: str) -> str:
    """1系列分の推移を折れ線グラフにして PNG の base64 文字列を返す。"""
    points = s["points"]
    labels = [name or code for code, name, _ in points]
    values = [val for _, _, val in points]

    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    ax.plot(range(len(values)), values, marker="o", color="#00838F", linewidth=2)
    ax.set_xticks(range(len(values)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    ax.set_title(f"{table_title}\n{s['label']} の推移", fontsize=12)
    ax.set_xlabel("時点")
    ax.set_ylabel(f"値（単位: {s['unit'] or '-'}）")
    ax.grid(True, axis="y", alpha=0.3)
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    if not _JP_FONT:
        ax.text(0.5, 0.5, "(日本語フォント未検出)", transform=ax.transAxes,
                ha="center", color="gray")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


async def main(page: ft.Page) -> None:
    page.title = "e-Stat 人口の推移"
    page.window.width = 900
    page.window.height = 860
    page.scroll = ft.ScrollMode.AUTO

    app_id_field = ft.TextField(
        label="アプリケーションID（appId）",
        hint_text="e-Stat で取得した API キーを貼り付け",
        password=True,
        can_reveal_password=True,
    )
    sid_field = ft.TextField(
        label="統計表ID（statsDataId）", value=DEFAULT_STATS_DATA_ID, expand=True,
    )
    area_field = ft.TextField(
        label="地域コード（cdArea）", value=DEFAULT_CD_AREA, width=160,
        hint_text="全国=00000 / 空欄=全地域",
    )
    limit_field = ft.TextField(label="取得件数", value="10000", width=110)

    status = ft.Text(color=ft.Colors.RED)
    spinner = ft.ProgressRing(visible=False, width=20, height=20)
    series_dd = ft.Dropdown(label="系列を選択", visible=False, expand=True)
    chart = ft.Image(src="", visible=False, fit=ft.BoxFit.CONTAIN)

    # 直近の取得結果（総数スコア順に並べた系列リスト）を保持して再描画に使う。
    # Dropdown の value/key は文字列なので、系列はリストの添字（"0","1",…）で参照する。
    state: dict = {"ordered": [], "title": ""}

    def draw_selected() -> None:
        ordered = state["ordered"]
        try:
            idx = int(series_dd.value)
        except (TypeError, ValueError):
            return
        if not (0 <= idx < len(ordered)):
            return
        chart.src = render_chart_base64(ordered[idx][1], state["title"])  # base64 を直接渡せる
        chart.visible = True
        page.update()

    def on_series_change(e: ft.ControlEvent) -> None:
        draw_selected()

    series_dd.on_change = on_series_change

    async def on_fetch(e: ft.ControlEvent) -> None:
        app_id = app_id_field.value.strip()
        sid = sid_field.value.strip()
        cd_area = area_field.value.strip()
        if not app_id or not sid:
            status.value = "appId と統計表ID の両方を入力してください。"
            status.color = ft.Colors.RED
            page.update()
            return
        try:
            limit = max(1, min(100_000, int(limit_field.value or "10000")))
        except ValueError:
            status.value = "取得件数は整数で入力してください。"
            status.color = ft.Colors.RED
            page.update()
            return

        status.value = ""
        chart.visible = False
        series_dd.visible = False
        spinner.visible = True
        fetch_btn.disabled = True
        page.update()

        try:
            title, rows = await asyncio.to_thread(
                fetch_stats_data, app_id, sid, limit, cd_area
            )
        except requests.HTTPError as ex:
            status.value = f"通信エラー: {ex}"
            status.color = ft.Colors.RED
        except Exception as ex:  # API エラー含む
            status.value = f"エラー: {ex}"
            status.color = ft.Colors.RED
        else:
            series = build_series(rows)
            state["title"] = title
            if not series:
                state["ordered"] = []
                status.value = "数値データが見つかりませんでした。"
                status.color = ft.Colors.RED
            else:
                # 系列を総数スコア順に並べ、添字（文字列）でドロップダウンに載せる
                ordered = sorted(
                    series.items(),
                    key=lambda kv: (_total_score(kv[0]), len(kv[1]["points"])),
                    reverse=True,
                )
                state["ordered"] = ordered
                series_dd.options = [
                    ft.dropdown.Option(key=str(i), text=f"{s['label']}（{len(s['points'])}点）")
                    for i, (_, s) in enumerate(ordered)
                ]
                # 総数スコア順の先頭（＝総数系列と推定）を既定表示にする
                series_dd.value = "0"
                series_dd.visible = True
                status.value = (
                    f"{len(rows)} 件取得・{len(series)} 系列。"
                    f"既定系列を表示中（ドロップダウンで切替）。"
                )
                status.color = ft.Colors.GREEN
                draw_selected()
        finally:
            spinner.visible = False
            fetch_btn.disabled = False
            page.update()

    fetch_btn = ft.Button("取得して描画", icon=ft.Icons.SHOW_CHART, on_click=on_fetch)
    sid_field.on_submit = on_fetch

    page.add(
        ft.Text("e-Stat 人口の推移", size=22, weight=ft.FontWeight.BOLD),
        ft.Text("appId を入れて「取得して描画」を押すと、日本の総人口の推移が出ます。",
                size=12, color=ft.Colors.BLUE_GREY),
        app_id_field,
        ft.Row([sid_field, area_field, limit_field, fetch_btn],
               vertical_alignment=ft.CrossAxisAlignment.END),
        ft.Row([spinner, status]),
        ft.Divider(),
        series_dd,
        chart,
    )


if __name__ == "__main__":
    # デフォルトはローカルの Web インターフェイス（既定ブラウザが自動で開く）。
    # デスクトップウィンドウで起動したい場合は view=ft.AppView.FLET_APP に変更する。
    ft.run(main, view=ft.AppView.WEB_BROWSER)
