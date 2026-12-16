"""data/snapshots/*.json から差分（値下げ・順位変動・期間内最安）を計算し、site/ に静的サイトを生成する。"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from datetime import date as Date
from html import escape
from urllib.parse import quote
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP_DIR = ROOT / "data" / "snapshots"
SITE = ROOT / "site"
INDEX_MIN_DAYS = 7  # 価格が動いていない商品ページは、この日数の記録が溜まるまで noindex

CSS = """
:root{--bg:#f4f5f7;--card:#fff;--fg:#14171c;--muted:#5f6672;--line:#e3e6ea;--soft:#eef0f3;
--accent:#d11a3a;--accent-soft:#fdecef;--up:#0a7d4b;--up-soft:#e6f4ec;--warn:#9a5b00;--star:#f2a900;
--radius:14px;--shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08)}
@media(prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#191c22;--fg:#eceef1;--muted:#a0a7b2;--line:#2a2f37;--soft:#22262d;
--accent:#ff5f7a;--accent-soft:#3a1d24;--up:#4ade80;--up-soft:#173325;--warn:#f0b35a;--shadow:none}}
:root{color-scheme:light dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;line-height:1.55;-webkit-text-size-adjust:100%}
a{color:inherit}img{max-width:100%}
.wrap{max-width:1120px;margin:0 auto;padding:0 16px}
.top{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:saturate(1.4) blur(10px);-webkit-backdrop-filter:saturate(1.4) blur(10px);border-bottom:1px solid var(--line)}
.bar{display:flex;align-items:center;gap:10px;height:52px}
.logo{display:flex;align-items:center;gap:8px;font-weight:800;font-size:1.02rem;text-decoration:none;letter-spacing:.01em;min-width:0}
.logo svg{flex:none}.logo span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.favlink{margin-left:auto;display:flex;align-items:center;gap:4px;text-decoration:none;font-size:.85rem;font-weight:600;padding:8px 12px;border-radius:999px;background:var(--card);border:1px solid var(--line);min-height:40px}
.favlink b{min-width:1.2em;text-align:center;color:var(--accent)}.favlink svg{width:18px;height:18px;color:var(--star)}
nav.cats{display:flex;gap:6px;overflow-x:auto;padding:0 0 10px;scrollbar-width:none;mask-image:linear-gradient(90deg,#000 92%,transparent)}
nav.cats::-webkit-scrollbar{display:none}
nav.cats a{flex:none;white-space:nowrap;font-size:.84rem;padding:7px 14px;border:1px solid var(--line);border-radius:999px;text-decoration:none;background:var(--card);min-height:36px;display:flex;align-items:center}
nav.cats a.on{background:var(--fg);color:var(--bg);border-color:var(--fg);font-weight:600}
.pr{font-size:.72rem;color:var(--muted);margin:10px 0 0}
.hero{margin:14px 0 6px}
.hero h1{font-size:1.35rem;line-height:1.35;margin:0 0 6px;letter-spacing:.01em}@media(max-width:600px){.hero h1{font-size:1.15rem}.hero p{font-size:.8rem}}
.hero p{margin:0;color:var(--muted);font-size:.86rem}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:14px 0 4px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px 12px;box-shadow:var(--shadow)}
.kpi b{display:block;font-size:1.25rem;font-variant-numeric:tabular-nums;line-height:1.2}.kpi b.hot{color:var(--accent)}
.kpi span{font-size:.72rem;color:var(--muted)}
.notice{display:flex;gap:10px;align-items:center;background:var(--accent-soft);color:var(--fg);border:1px solid color-mix(in srgb,var(--accent) 35%,transparent);border-radius:12px;padding:10px 14px;margin:12px 0;text-decoration:none;font-size:.88rem;font-weight:600}
.notice[hidden]{display:none}
.tabs{display:flex;gap:4px;background:var(--soft);padding:4px;border-radius:12px;margin:16px 0 10px}
.tabs a{flex:1;text-align:center;padding:9px 6px;border-radius:9px;text-decoration:none;font-size:.88rem;font-weight:600;color:var(--muted);min-height:40px}
.tabs a[aria-selected=true]{background:var(--card);color:var(--fg);box-shadow:var(--shadow)}
.tabs small{font-weight:500;margin-left:3px;font-variant-numeric:tabular-nums}
.tools{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 12px}
.tools input[type=search],.tools select{font:inherit;font-size:16px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px;min-height:42px}
.tools input[type=search]{flex:1 1 100%;min-width:0}.tools select{flex:1 1 0;min-width:0;max-width:100%}@media(min-width:700px){.tools input[type=search]{flex:2 1 260px}}
.tools label.chk{display:flex;align-items:center;gap:6px;font-size:.85rem;padding:0 4px;min-height:42px;white-space:nowrap}.tools label.chk input{width:20px;height:20px;margin:0;accent-color:var(--accent)}
.count{font-size:.78rem;color:var(--muted);margin:-4px 0 10px}
h2{font-size:1.12rem;margin:26px 0 4px}.lead{color:var(--muted);font-size:.84rem;margin:0 0 12px}
section[hidden]{display:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
@media(max-width:600px){.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);display:flex;flex-direction:column;box-shadow:var(--shadow);overflow:hidden;transition:border-color .15s,transform .15s}
@media(hover:hover){.card:hover{border-color:color-mix(in srgb,var(--accent) 55%,var(--line));transform:translateY(-1px)}}
.card[hidden]{display:none}
.card a.main{display:flex;flex-direction:column;gap:6px;text-decoration:none;padding:10px 10px 0;flex:1}
.thumb{position:relative;border-radius:10px;overflow:hidden;background:#fff;aspect-ratio:1}
.thumb img,.thumb .noimg{width:100%;height:100%;object-fit:contain;display:block}
.noimg{background:var(--soft)}
.off{position:absolute;left:6px;bottom:6px;background:var(--accent);color:#fff;font-weight:800;font-size:.8rem;padding:3px 8px;border-radius:8px;font-variant-numeric:tabular-nums;letter-spacing:.02em}
.rk{position:absolute;left:6px;top:6px;min-width:28px;height:28px;padding:0 6px;border-radius:8px;background:rgba(20,23,28,.82);color:#fff;font-weight:800;font-size:.82rem;display:flex;align-items:center;justify-content:center;font-variant-numeric:tabular-nums}
.rk.t1{background:#c9a227}.rk.t2{background:#8f98a3}.rk.t3{background:#a8693c}
.fav{position:absolute;top:14px;right:14px;z-index:2;width:40px;height:40px;border-radius:50%;border:1px solid var(--line);background:color-mix(in srgb,var(--card) 92%,transparent);display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0;color:var(--muted)}
.fav svg{width:20px;height:20px}.fav[aria-pressed=true]{color:var(--star);border-color:var(--star)}
.fav[aria-pressed=true] path{fill:currentColor}
.name{font-size:.84rem;line-height:1.45;margin:2px 0 0;font-weight:500;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.price{display:flex;align-items:baseline;flex-wrap:wrap;gap:2px 6px}
.price b{font-size:1.18rem;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.price s{color:var(--muted);font-size:.8rem;font-variant-numeric:tabular-nums}
.save{font-size:.78rem;font-weight:700;color:var(--accent)}
.tags{display:flex;flex-wrap:wrap;gap:4px}.tag{font-size:.68rem;padding:1px 7px;border-radius:6px;background:var(--soft);color:var(--muted);font-weight:600}
.tag.up{background:var(--up-soft);color:var(--up)}.tag.low{background:var(--accent-soft);color:var(--accent)}
.meta{font-size:.72rem;color:var(--muted);display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.meta .st{color:var(--star)}
.foot{display:flex;align-items:center;gap:6px;padding:8px 10px 10px;margin-top:6px;border-top:1px dashed var(--line);font-size:.72rem;color:var(--muted);min-height:44px}
.foot a{text-decoration:none;display:flex;align-items:center;gap:6px;min-height:32px}
.foot .amz{margin-left:auto;white-space:nowrap;text-decoration:underline}
.spark{flex:none;width:44px;height:20px}.spark polyline{fill:none;stroke:var(--muted);stroke-width:1.6;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}
.spark.dn polyline{stroke:var(--accent)}.spark.upc polyline{stroke:var(--up)}.spark circle{fill:currentColor}
.vd{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.foot>a:first-child,.foot>span:first-child{min-width:0;overflow:hidden}.vd.good{color:var(--accent)}.vd.bad{color:var(--warn)}
.empty{color:var(--muted);padding:16px;background:var(--card);border:1px dashed var(--line);border-radius:12px;font-size:.88rem}
.item{display:grid;grid-template-columns:minmax(0,300px) minmax(0,1fr);gap:24px;align-items:start;margin-top:18px}
@media(max-width:680px){.item{grid-template-columns:1fr;gap:14px}}
.item .thumb{border:1px solid var(--line);max-width:300px}
@media(max-width:680px){.item .thumb{max-width:none;aspect-ratio:4/3}}
.item h1{margin:0 0 6px;font-size:1.08rem;line-height:1.5}
.bigprice{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 10px;margin:8px 0 2px}
.bigprice b{font-size:1.8rem;font-variant-numeric:tabular-nums;letter-spacing:-.01em}.bigprice s{color:var(--muted)}
.verdict{display:flex;gap:12px;align-items:center;border-radius:12px;padding:12px 14px;margin:12px 0;background:var(--soft);font-size:.88rem}
.verdict b{display:block;font-size:1rem}.verdict.good{background:var(--accent-soft)}.verdict.good b{color:var(--accent)}
.verdict.bad b{color:var(--warn)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin:12px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px}
.stat b{display:block;font-size:1.05rem;font-variant-numeric:tabular-nums}.stat span{font-size:.72rem;color:var(--muted)}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.cta{display:inline-flex;align-items:center;justify-content:center;gap:6px;background:var(--accent);color:#fff;font-weight:700;text-decoration:none;padding:12px 20px;border-radius:12px;min-height:48px;border:0;font:inherit;font-weight:700;cursor:pointer}
.cta.sub{background:var(--card);color:var(--fg);border:1px solid var(--line)}
.cta svg{width:20px;height:20px;flex:none}
@media(max-width:680px){.btns .cta{flex:1 1 100%}.btns .cta.sub{flex:1 1 0;padding:12px 6px;font-size:.84rem;white-space:nowrap}}
.chart{position:relative;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;--series:#2563eb;max-width:620px}
@media(prefers-color-scheme:dark){.chart{--series:#60a5fa}}
.chart svg{display:block;width:100%;height:auto}
.chart .grid-l{stroke:var(--line);stroke-width:1}.chart text{fill:var(--muted);font-size:12px}
.chart .line,.chart .grid-l,.chart .cross{vector-effect:non-scaling-stroke}
.chart .last{fill:var(--fg);font-weight:700}
.chart .line{fill:none;stroke:var(--series);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.chart .dot{fill:var(--series);stroke:var(--card);stroke-width:2}
.chart .cross{stroke:var(--muted);stroke-width:1;stroke-dasharray:3 3}.chart .hit{fill:transparent}
.tip{position:absolute;top:8px;transform:translateX(-50%);background:var(--fg);color:var(--bg);font-size:.78rem;padding:3px 9px;border-radius:6px;white-space:nowrap;pointer-events:none}
.tbl{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--card)}
table{width:100%;border-collapse:collapse;font-size:.84rem}
th,td{padding:8px 12px;border-bottom:1px solid var(--line);text-align:left}tr:last-child td{border-bottom:0}
th{color:var(--muted);font-weight:500;font-size:.74rem}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap}.down{color:var(--accent)}
.crumb{font-size:.78rem;color:var(--muted);margin:12px 0 0}.crumb a{color:var(--muted)}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--fg);color:var(--bg);padding:10px 16px;border-radius:12px;font-size:.85rem;z-index:50;max-width:calc(100% - 32px);box-shadow:0 6px 24px rgba(0,0,0,.2)}
.toast[hidden]{display:none}
.howto{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:28px 0 0;font-size:.84rem}
.howto summary{cursor:pointer;font-weight:700;min-height:32px;display:flex;align-items:center}.howto ul{margin:6px 0 4px;padding-left:1.2em}.howto li{margin:3px 0}
footer{color:var(--muted);font-size:.74rem;padding-top:28px;padding-bottom:12px}footer p{margin:4px 0}
.credit{padding-bottom:36px}.credit a{color:revert}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
"""

APP_JS = (ROOT / "src" / "app.js").read_text(encoding="utf-8")
ASSET_V = hashlib.sha1((CSS + APP_JS).encode("utf-8")).hexdigest()[:8]


def load_snapshots() -> list[dict]:
    snaps = []
    for path in sorted(SNAP_DIR.glob("*.json")):
        try:
            snaps.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            print(f"skip broken snapshot: {path.name}", file=sys.stderr)
    for snap in snaps:
        for items in snap.get("genres", {}).values():
            for it in items:
                it["code"] = item_key(it)
    return snaps


STORE_RE = re.compile(r"store\.shopping\.yahoo\.co\.jp(?:/|%2F)([A-Za-z0-9_-]+)(?:/|%2F)", re.I)


def item_key(it: dict) -> str:
    """商品番号は店ごとにしか一意でない（別の店が同じ番号を使う）。店IDを付けて区別する。"""
    code = str(it["code"])
    m = STORE_RE.search(it.get("url", ""))
    store = m.group(1) if m else it.get("shop", "")
    if not store or code.startswith(store + "_"):
        return code
    return f"{store}_{code}"


def analyze(snaps: list[dict]) -> dict[str, list[dict]]:
    """最新スナップショットの各商品に、過去との差分情報を付ける。"""
    today, past = snaps[-1], snaps[:-1]
    last_price: dict[str, int] = {}   # 直近で観測した価格
    min_price: dict[str, int] = {}    # 期間内の最安
    seen_days: dict[str, set] = {}
    for snap in past:
        for items in snap["genres"].values():
            for it in items:
                last_price[it["code"]] = it["price"]
                min_price[it["code"]] = min(it["price"], min_price.get(it["code"], it["price"]))
                seen_days.setdefault(it["code"], set()).add(snap["date"])
    prev_rank = {
        gid: {it["code"]: it["rank"] for it in items}
        for gid, items in (past[-1]["genres"].items() if past else [])
    }
    # 前日に取得した深さ（何位まで取ったか）。それより下の順位は「前日は圏外」と言えない
    prev_depth = {gid: max(r.values(), default=0) for gid, r in prev_rank.items()}

    out: dict[str, list[dict]] = {}
    for gid, items in today["genres"].items():
        rows = []
        for it in items:
            row = dict(it)
            code = it["code"]
            was = last_price.get(code)
            row["was"] = was if was and was != it["price"] else None
            row["drop_pct"] = round((was - it["price"]) / was * 100) if was and it["price"] < was else 0
            row["days"] = len(seen_days.get(code, ()))
            # 3日以上観測があり、過去の最安を下回った場合のみ「期間内最安」
            row["is_low"] = row["days"] >= 3 and it["price"] < min_price[code]
            pr = prev_rank.get(gid, {}).get(code)
            row["rank_up"] = pr - it["rank"] if pr else 0
            row["is_new"] = (bool(past) and gid in prev_rank and pr is None
                             and it["rank"] <= prev_depth.get(gid, 0))
            rows.append(row)
        out[gid] = rows
    return out


def yen(n: int) -> str:
    return f"{n:,}円"


# データ源ごとの表記。クレジットは各社指定のHTMLをそのまま使う（改変禁止）
SOURCES = {
    "yahoo": {
        "mall": "Yahoo!ショッピング",
        "disclaimer": "当サイトはLINEヤフー株式会社の公式サイトではありません。",
        "credit": ('<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->\n'
                   '<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">'
                   'Webサービス by Yahoo! JAPAN</a></span>\n'
                   '<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->'),
    },
    "rakuten": {
        "mall": "楽天市場",
        "disclaimer": "当サイトは楽天グループ株式会社の公式サイトではありません。",
        "credit": ('Supported by <a href="https://webservice.rakuten.co.jp/" target="_blank" '
                   'rel="nofollow noopener">Rakuten Developers</a>'),
    },
}
CTX = {"amazon_tag": "", "source": SOURCES["yahoo"]}  # main() で設定する


def amazon_url(it: dict) -> str:
    """JANコードでのAmazon検索リンク。Amazonの価格は取得・表示しない（APIなしでの掲載は規約違反）。"""
    if not (CTX["amazon_tag"] and it.get("jan")):
        return ""
    return f'https://www.amazon.co.jp/s?k={quote(it["jan"])}&tag={quote(CTX["amazon_tag"])}'


STAR = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9 '
        '6.8 19.6l1-5.8L3.6 9.7l5.8-.8z" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linejoin="round"/></svg>')


def sparkline(prices: list[int]) -> str:
    """カード用の小さな価格推移。2日分以上あるときだけ描く。"""
    if len(prices) < 2:
        return ""
    W, H, P = 64, 22, 3
    lo, hi = min(prices), max(prices)
    rng = (hi - lo) or 1
    n = len(prices) - 1
    pts = [(round(P + i / n * (W - 2 * P), 1),
            round(H / 2 if hi == lo else P + (hi - p) / rng * (H - 2 * P), 1)) for i, p in enumerate(prices)]
    cls = "dn" if prices[-1] < prices[-2] else "upc" if prices[-1] > prices[-2] else ""
    x, y = pts[-1]
    return (f'<svg class="spark {cls}" viewBox="0 0 {W} {H}" aria-hidden="true">'
            f'<polyline points="{" ".join(f"{a},{b}" for a, b in pts)}"/>'
            f'<circle cx="{x}" cy="{y}" r="2.4"/></svg>')


def verdict(it: dict) -> tuple[str, str, str]:
    """観測した範囲だけで言える「今の値段の位置」。(短い表示, 説明, 種類)。断定や最安保証はしない。"""
    prices = it.get("obs") or [it["price"]]
    n, p, lo, hi = len(prices), it["price"], min(prices), max(prices)
    if n < 3:
        return (f"観測{n}日目", f"まだ{n}日分の記録しかないため、高い・安いの判断はできません。", "")
    if lo == hi:
        return (f"{n}日間 変動なし", f"観測した{n}日間、価格は{yen(p)}のままです。", "")
    if p <= lo:
        return (f"{n}日間で最安", f"観測した{n}日間で一番安い価格です（最高は{yen(hi)}）。", "good")
    if p <= lo * 1.03:
        return ("最安に近い", f"観測した{n}日間の最安{yen(lo)}との差は{yen(p - lo)}です。", "good")
    if p >= hi:
        return (f"{n}日間で最高値", f"観測した{n}日間で一番高い価格です（最安は{yen(lo)}）。", "bad")
    return ("平均的な価格", f"観測した{n}日間の最安は{yen(lo)}、最高は{yen(hi)}です。", "")


def card(it: dict, show_rank: bool = True) -> str:
    drop = it["drop_pct"] if it["was"] else 0
    off_yen = (it["was"] - it["price"]) if drop else 0
    tags = []
    if it["is_low"]:
        tags.append('<span class="tag low">観測期間で最安</span>')
    if it["rank_up"] >= 3:
        tags.append(f'<span class="tag up">▲{it["rank_up"]}位</span>')
    if it["is_new"]:
        tags.append('<span class="tag up">NEW</span>')
    if it.get("regular"):
        tags.append('<span class="tag">セール中</span>')
    img = (f'<img src="{escape(it["image"])}" alt="" loading="lazy" decoding="async" width="300" height="300">'
           if it["image"] else '<span class="noimg"></span>')
    rk = ""
    if show_rank:
        t = f' t{it["rank"]}' if it["rank"] <= 3 else ""
        rk = f'<span class="rk{t}">{it["rank"]}</span>'
    off = f'<span class="off">-{drop}%</span>' if drop else ""
    was = f'<s>{yen(it["was"])}</s>' if drop else ""
    save = f'<span class="save">{yen(off_yen)}お得（前回比）</span>' if drop else ""
    review = (f' ・ <span class="st">★</span>{it["review_avg"]}（{it["review_count"]:,}）'
              if it.get("review_count") else "")
    label, _, kind = verdict(it)
    vd = f'<span class="vd {kind}">{escape(label)}</span>'
    left = (f'<a href="{it["page"]}" aria-label="価格推移を見る">{sparkline(it.get("obs") or [])}{vd}</a>'
            if it.get("page") else f'<span>{vd}</span>')
    amz = amazon_url(it)
    amz = (f'<a class="amz" href="{escape(amz)}" target="_blank" rel="sponsored nofollow noopener">Amazon</a>'
           if amz else "")
    attrs = (f'data-code="{escape(it["code"])}" data-drop="{drop}" data-off="{off_yen}" data-rank="{it["rank"]}" '
             f'data-up="{it["rank_up"]}" data-price="{it["price"]}" data-rev="{it.get("review_count") or 0}" '
             f'data-g="{escape(it.get("g", ""))}" data-q="{escape((it["name"] + " " + it["shop"]).lower())}"')
    fav = (f'<button class="fav" type="button" aria-pressed="false" aria-label="お気に入りに追加" '
           f'data-code="{escape(it["code"])}" data-name="{escape(it["name"][:80])}" data-img="{escape(it["image"])}" '
           f'data-url="{escape(it["url"])}" data-page="{escape(it.get("page") or "")}" data-price="{it["price"]}">'
           f'{STAR}</button>')
    return (
        f'<article class="card" {attrs}>{fav}'
        f'<a class="main" href="{escape(it["url"])}" target="_blank" rel="sponsored nofollow noopener">'
        f'<span class="thumb">{img}{rk}{off}</span>'
        f'<span class="name">{escape(it["name"])}</span>'
        f'<span class="price"><b>{yen(it["price"])}</b>{was}</span>{save}'
        f'{f"""<span class="tags">{"".join(tags)}</span>""" if tags else ""}'
        f'<span class="meta">{escape(it["shop"])}{review}</span></a>'
        f'<div class="foot">{left}{amz}</div></article>'
    )


def build_history(snaps: list[dict]) -> dict[str, dict]:
    """商品コードごとの観測履歴。obs は日付順の {日付: {price, ranks{ジャンルID: 順位}}}。"""
    hist: dict[str, dict] = {}
    for snap in snaps:
        for gid, items in snap["genres"].items():
            for it in items:
                h = hist.setdefault(it["code"], {"obs": {}})
                h["info"], h["last_date"] = it, snap["date"]
                o = h["obs"].setdefault(snap["date"], {"price": it["price"], "ranks": {}})
                o["ranks"][gid] = it["rank"]
    return hist


def item_filename(code: str) -> str:
    return "item-" + re.sub(r"[^A-Za-z0-9_-]", "-", code) + ".html"


def price_chart(obs: list[tuple[str, int]]) -> str:
    """価格の折れ線（単一系列）。点は実際に観測した日だけに打つ。"""
    # viewBox はスマホ幅とほぼ等倍になる大きさにする（縮小で文字が読めなくなるのを防ぐ）
    W, H, L, R, T, B = 360, 210, 62, 70, 34, 30
    days = [Date.fromisoformat(d).toordinal() for d, _ in obs]
    prices = [p for _, p in obs]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.15 or hi * 0.05 or 1
    y0, y1 = lo - pad, hi + pad
    span = (days[-1] - days[0]) or 1

    def X(d: int) -> float:
        return round(L + (d - days[0]) / span * (W - L - R), 1)

    def Y(p: float) -> float:
        return round(T + (y1 - p) / (y1 - y0) * (H - T - B), 1)

    pts = [(X(d), Y(p)) for d, p in zip(days, prices)]
    grid = "".join(
        f'<line class="grid-l" x1="{L}" x2="{W - R}" y1="{Y(v)}" y2="{Y(v)}"/>'
        f'<text x="{L - 8}" y="{Y(v) + 4}" text-anchor="end">{v:,}円</text>'
        for v in sorted({lo, hi}))
    hits = []
    for i, (x, _) in enumerate(pts):
        left = (pts[i - 1][0] + x) / 2 if i else 0
        right = (pts[i + 1][0] + x) / 2 if i < len(pts) - 1 else W
        hits.append(f'<rect class="hit" x="{left}" y="0" width="{round(right - left, 1)}" height="{H}" '
                    f'data-x="{x}" data-t="{obs[i][0]}　{yen(prices[i])}"/>')
    lx, ly = pts[-1]
    return (
        f'<div class="chart"><div class="tip" hidden></div>'
        f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="価格推移グラフ。詳細は下の表を参照">'
        f'{grid}'
        f'<text x="{L}" y="{H - 8}">{obs[0][0][5:].replace("-", "/")}</text>'
        f'<text x="{W - R}" y="{H - 8}" text-anchor="end">{obs[-1][0][5:].replace("-", "/")}</text>'
        f'<line class="cross" y1="{T - 10}" y2="{H - B}" style="display:none"/>'
        f'<polyline class="line" points="{" ".join(f"{x},{y}" for x, y in pts)}"/>'
        f'{"".join(f"""<circle class="dot" cx="{x}" cy="{y}" r="4"/>""" for x, y in pts)}'
        f'<text class="last" x="{lx + 9}" y="{ly + 4}">{prices[-1]:,}円</text>'
        f'{"".join(hits)}</svg></div>'
    )


CHART_JS = """<script>
document.querySelectorAll('.chart').forEach(function(c){
  var tip=c.querySelector('.tip'),cross=c.querySelector('.cross'),w=c.querySelector('svg').viewBox.baseVal.width;
  c.querySelectorAll('.hit').forEach(function(h){h.addEventListener('pointerenter',function(){
    var x=h.dataset.x;tip.textContent=h.dataset.t;tip.hidden=false;
    tip.style.left=Math.min(84,Math.max(16,x/w*100))+'%';
    cross.setAttribute('x1',x);cross.setAttribute('x2',x);cross.style.display='';});});
  c.addEventListener('pointerleave',function(){tip.hidden=true;cross.style.display='none';});
});
</script>"""


def item_page_body(h: dict, today: str, names: dict[str, str], it_today: dict | None, related: list[dict]) -> str:
    it = h["info"]
    obs = [(d, o["price"]) for d, o in h["obs"].items()]
    prices = [p for _, p in obs]
    current = h["last_date"] == today
    img = (f'<img src="{escape(it["image"])}" alt="{escape(it["name"][:60])}" width="300" height="300">'
           if it["image"] else '<span class="noimg"></span>')
    row = dict(it_today or it, obs=prices)
    label, expl, kind = verdict(row)
    drop = row.get("drop_pct") if current and it_today else 0
    was = f'<s>{yen(it_today["was"])}</s>' if drop else ""
    save = (f'<p class="save">前回の観測より{yen(it_today["was"] - it_today["price"])}安くなっています（{drop}%値下げ）</p>'
            if drop else "")
    stats = [
        ("観測期間内の最安", yen(min(prices))),
        ("観測期間内の最高", yen(max(prices))),
        ("ランクイン日数", f"{len(obs)}日"),
    ]
    if it.get("regular") and current:
        stats.insert(0, ("通常価格（セール中）", yen(it["regular"])))
    if it.get("review_count"):
        stats.append(("レビュー", f'★{it["review_avg"]}（{it["review_count"]:,}件）'))
    amz = amazon_url(it)
    amz = (f'<a class="cta sub" href="{escape(amz)}" target="_blank" rel="sponsored nofollow noopener">Amazonで探す</a>'
           if amz else "")
    note = "" if current else (
        f'<p class="empty">この商品は現在ランキング圏外です。表示は {h["last_date"]} 時点の情報です。</p>')
    rows = []
    for i in range(len(obs) - 1, -1, -1):
        d, p = obs[i]
        diff = p - obs[i - 1][1] if i else 0
        diff_s = (f'<span class="down">▼{-diff:,}円</span>' if diff < 0
                  else f"▲{diff:,}円" if diff > 0 else "—")
        ranks = "、".join(f"{names.get(g, g)} {r}位" for g, r in h["obs"][d]["ranks"].items())
        rows.append(f'<tr><td class="num">{d}</td><td class="num">{yen(p)}</td>'
                    f'<td class="num">{diff_s}</td><td>{escape(ranks)}</td></tr>')
    fav = (f'<button class="cta sub fav-inline" type="button" data-favbtn>{STAR}<span>お気に入り</span></button>')
    favdata = (f'<button class="fav" hidden type="button" aria-pressed="false" data-code="{escape(it["code"])}" '
               f'data-name="{escape(it["name"][:80])}" data-img="{escape(it["image"])}" data-url="{escape(it["url"])}" '
               f'data-page="{item_filename(it["code"])}" data-price="{prices[-1]}"></button>')
    gid = next(iter(h["obs"][obs[-1][0]]["ranks"]), "")
    crumb = (f'<p class="crumb"><a href="index.html">トップ</a> › '
             f'<a href="genre-{escape(gid)}.html">{escape(names.get(gid, gid))}</a> › 価格推移</p>' if gid else "")
    rel = ""
    if related:
        rel = (f'<h2>同じジャンルの値下げ・人気商品</h2><p class="lead">{escape(names.get(gid, gid))}</p>'
               f'<div class="grid">{"".join(card(r, False) for r in related)}</div>')
    return (
        f'{crumb}<div class="item"><span class="thumb">{img}</span><div>'
        f'<h1>{escape(it["name"])}</h1><p class="meta">{escape(it["shop"])}</p>{note}'
        f'<div class="bigprice"><b>{yen(prices[-1])}</b>{was}</div>{save}'
        f'<div class="verdict {kind}"><div><b>{escape(label)}</b>{escape(expl)}</div></div>'
        f'<div class="stats">{"".join(f"<div class=stat><b>{v}</b><span>{escape(k)}</span></div>" for k, v in stats)}</div>'
        f'<div class="btns"><a class="cta" href="{escape(it["url"])}" target="_blank" rel="sponsored nofollow noopener">'
        f'{CTX["source"]["mall"]}で最新価格を見る</a>{amz}{fav}'
        f'<button class="cta sub" type="button" data-share>共有</button>{favdata}</div></div></div>'
        f'<h2>価格の推移</h2><p class="lead">ランキング入りした日に観測した価格（1日1回）。圏外の日は観測していません。</p>'
        f'{price_chart(obs)}'
        f'<h2>観測記録</h2><p class="lead">新しい順</p>'
        f'<div class="tbl"><table><thead><tr><th>日付</th><th>価格</th><th>前回比</th><th>順位</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>{rel}{CHART_JS}{FAVBTN_JS}'
    )


FAVBTN_JS = """<script>
(function(){var b=document.querySelector('[data-favbtn]'),f=document.querySelector('.fav[hidden]');if(!b||!f)return;
function s(){var on=f.getAttribute('aria-pressed')==='true';b.querySelector('span').textContent=on?'お気に入り済み':'お気に入り';
b.querySelector('svg').style.color=on?'var(--star)':'';var p=b.querySelector('path');if(p)p.style.fill=on?'currentColor':'none';}
b.addEventListener('click',function(e){e.preventDefault();f.click();setTimeout(s,0);});setTimeout(s,0);})();
</script>"""


def grid(items: list[dict], show_rank: bool, empty: str) -> str:
    cards = "".join(card(i, show_rank) for i in items)
    if not items:
        return f'<p class="empty">{escape(empty)}</p>'
    return (f'<div class="grid" data-sortable>{cards}</div>'
            f'<p class="empty none" hidden>条件に合う商品がありません。</p>')


def section(title: str, lead: str, items: list[dict], empty: str, show_rank: bool = True,
            sid: str = "", tab: bool = False) -> str:
    attrs = f' id="{sid}"' if sid else ""
    if tab:
        attrs += ' data-tab="1"'
    return (f'<section{attrs}><h2>{escape(title)}</h2><p class="lead">{escape(lead)}</p>'
            f'{grid(items, show_rank, empty)}</section>')


def tools(sorts: list[tuple[str, str]], genres: list[tuple[str, str]] | None = None, drop_toggle: bool = False) -> str:
    opts = "".join(f'<option value="{v}">{escape(t)}</option>' for v, t in sorts)
    g = ""
    if genres:
        g = ('<select name="g" aria-label="ジャンルで絞り込む"><option value="">すべてのジャンル</option>'
             + "".join(f'<option value="{escape(v)}">{escape(t)}</option>' for v, t in genres) + "</select>")
    d = ('<label class="chk"><input type="checkbox" name="drop">値下げのみ</label>' if drop_toggle else "")
    return (f'<div class="tools" role="search"><input type="search" name="q" placeholder="商品名・ショップで絞り込む" '
            f'aria-label="商品名・ショップで絞り込む" autocomplete="off">'
            f'<select name="sort" aria-label="並べ替え">{opts}</select>{g}{d}</div><p class="count" aria-live="polite"></p>')


LOGO = ('<svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" '
        'fill="#d11a3a"/><path d="M8 10l7 8 4-4 5 7" fill="none" stroke="#fff" stroke-width="3" '
        'stroke-linecap="round" stroke-linejoin="round"/><path d="M24 15v6h-6" fill="none" stroke="#fff" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')
FAVICON = ("data:image/svg+xml," + quote(LOGO.replace(' aria-hidden="true"', ' xmlns="http://www.w3.org/2000/svg"')
                                           .replace('width="26" height="26" ', '')))


def page(config: dict, snap: dict, path: str, title: str, description: str, body: str, active: str,
         noindex: bool = False, image: str = "") -> str:
    links = ['<a href="{}"{}>値下げ・急上昇</a>'.format("index.html", ' class="on" aria-current="page"' if active == "index" else "")]
    for gid, name in CTX["names"].items():
        if gid in snap["genres"]:
            on = ' class="on" aria-current="page"' if active == gid else ""
            links.append(f'<a href="genre-{gid}.html"{on}>{escape(name)}</a>')
    amazon_note = ("<p>Amazonのアソシエイトとして、当サイトは適格販売により収入を得ています。"
                   "「Amazon」はAmazonの検索結果へのリンクで、同一商品が見つからない場合があります。</p>"
                   if CTX["amazon_tag"] else "")
    ads = ""
    if config.get("adsense_client"):
        ads = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
               f'?client={escape(config["adsense_client"])}" crossorigin="anonymous"></script>')
    sample = '<p class="empty">これはサンプルデータによるテスト表示です。</p>' if snap.get("sample") else ""
    url = f'{config["base_url"].rstrip("/")}/{path}'
    og_img = f'<meta property="og:image" content="{escape(image)}">' if image else ""
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{escape(url)}">{'<meta name="robots" content="noindex,follow">' if noindex else ''}
<meta name="theme-color" content="#f4f5f7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1115" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website"><meta property="og:site_name" content="{escape(config["site_name"])}">
<meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{escape(url)}">{og_img}<meta name="twitter:card" content="summary">
<link rel="icon" href="{FAVICON}">
<link rel="stylesheet" href="style.css?v={ASSET_V}">{ads}
<script src="app.js?v={ASSET_V}" defer></script>
</head><body>
<header class="top"><div class="wrap">
<div class="bar"><a class="logo" href="index.html">{LOGO}<span>{escape(config["site_name"])}</span></a>
<a class="favlink" href="favorites.html" aria-label="お気に入り">{STAR}<b data-favcount>0</b></a></div>
<nav class="cats" aria-label="ジャンル">{"".join(links)}</nav></div></header>
<main class="wrap">
<p class="pr">PR：当サイトはアフィリエイト広告を利用しています ・ {escape(snap["fetched_at"])} 時点のデータ</p>
{sample}{body}</main>
<footer class="wrap">
<p>価格・順位は {escape(snap["fetched_at"])}（日本時間）の取得時点のものです。最新の価格・在庫・送料は必ずリンク先でご確認ください。</p>
<p>「値下げ」「最安」は当サイトが毎日1回、同じショップの同じ商品を観測した範囲での比較であり、実際の最安値を保証するものではありません。</p>
<p>{CTX["source"]["disclaimer"]}商品リンクにはアフィリエイトリンクを含みます。</p>
{amazon_note}
</footer>
<div class="credit wrap">
{CTX["source"]["credit"]}
</div></body></html>
"""


HOWTO = """<details class="howto"><summary>このサイトの見方</summary><ul>
<li>毎朝、通販サイトの人気ランキングに入った商品の価格と順位を記録しています。</li>
<li>「-20%」は、<b>同じショップの同じ商品</b>の前回の記録と比べた値下げ率です。</li>
<li>カード下の小さな線は、これまでの価格の動きです。「〇日間で最安」なども、記録した日数の範囲での判定です。</li>
<li>☆を押すとお気に入りに入ります（この端末のブラウザだけに保存）。次に開いたとき、値下がりしていればお知らせします。</li>
</ul></details>"""


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    snaps = load_snapshots()
    if not snaps:
        print("スナップショットがありません。先に fetch.py を実行してください。", file=sys.stderr)
        return 1
    snap = snaps[-1]
    if not snap.get("sample"):  # 本番データにテスト用ダミーを混ぜない
        snaps = [s for s in snaps if not s.get("sample")]
    source = snap.get("source", "rakuten")
    snaps = [s for s in snaps if s.get("source", "rakuten") == source]  # 別モールの履歴とは比較しない
    data = analyze(snaps)
    names = {g["id"]: g["name"] for g in config["genres"][source]}
    names.update(snap.get("genre_names") or {})  # APIが返した正式なカテゴリ名を優先
    CTX.update(amazon_tag=config.get("amazon_tag", ""), source=SOURCES[source], names=names)

    all_hist = build_history(snaps)
    # 2日以上観測できた商品だけ価格推移ページを作る（1日分だけの薄いページを出さない）
    history = {c: h for c, h in all_hist.items() if len(h["obs"]) >= 2}
    first_g: dict[str, str] = {}
    for gid, rows in data.items():
        for it in rows:
            it["page"] = item_filename(it["code"]) if it["code"] in history else None
            it["obs"] = [o["price"] for o in all_hist[it["code"]]["obs"].values()]
            if first_g.get(it["code"], "0") == "0":  # 「総合」より具体的なジャンルを優先
                first_g[it["code"]] = gid
    for rows in data.values():
        for it in rows:
            it["g"] = first_g.get(it["code"], "")

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)
    (SITE / "style.css").write_text(CSS, encoding="utf-8")
    (SITE / "app.js").write_text(APP_JS, encoding="utf-8")

    # 全ジャンル横断（同一商品は重複排除）
    unique: dict[str, dict] = {}
    for rows in data.values():
        for it in rows:
            unique.setdefault(it["code"], it)
    drops = sorted((i for i in unique.values() if i["drop_pct"] >= 3),
                   key=lambda i: (-i["drop_pct"], i["rank"]))[:60]
    movers = sorted((i for i in unique.values() if i["rank_up"] >= 5),
                    key=lambda i: -i["rank_up"])[:40]
    newcomers = sorted((i for i in unique.values() if i["is_new"]), key=lambda i: i["rank"])[:40]

    first_day = len(snaps) == 1
    wait = "比較には2日分以上のデータが必要です。明日以降に表示されます。" if first_day else None
    used_g = sorted({i["g"] for i in drops + movers + newcomers if i["g"]}, key=lambda g: list(names).index(g)
                    if g in names else 999)
    max_drop = max((i["drop_pct"] for i in drops), default=0)
    kpis = (f'<div class="kpis"><div class="kpi"><b class="hot">{len(drops)}</b><span>本日の値下げ</span></div>'
            f'<div class="kpi"><b class="hot">{f"-{max_drop}%" if max_drop else "—"}</b><span>最大の値下げ率</span></div>'
            f'<div class="kpi"><b>{len(unique):,}</b><span>毎朝チェックする商品</span></div></div>')
    tabs = (f'<nav class="tabs" aria-label="一覧の切り替え">'
            f'<a href="#drops" aria-selected="true">値下げ<small>{len(drops)}</small></a>'
            f'<a href="#movers" aria-selected="false">急上昇<small>{len(movers)}</small></a>'
            f'<a href="#new" aria-selected="false">新着<small>{len(newcomers)}</small></a></nav>')
    notice = ('<a class="notice" href="favorites.html" data-favnotice hidden>★<span></span></a>')
    body = "".join([
        f'<div class="hero"><h1>人気ランキングの値下げを毎朝チェック</h1>'
        f'<p>{escape(CTX["source"]["mall"])}の人気ランキングから、前日より安くなった商品・順位が急上昇した商品を自動で見つけます。</p></div>',
        kpis, notice, tabs,
        tools([("i", "おすすめ順"), ("drop", "値下げ率が大きい順"), ("off", "値下げ額が大きい順"),
               ("rank", "ランキング順位順"), ("cheap", "価格が安い順"), ("rev", "レビュー件数が多い順")],
              [(g, names.get(g, g)) for g in used_g]),
        section("本日の値下げ商品", "ランキング入り商品のうち、同じショップ・同じ商品の前回の記録より安くなったもの",
                drops, wait or "本日は値下げされた商品が見つかりませんでした。", show_rank=False, sid="drops", tab=True),
        section("順位が急上昇", "前日から5位以上ランクアップした商品",
                movers, wait or "本日は急上昇した商品がありません。", show_rank=False, sid="movers", tab=True),
        section("新着ランクイン", "前日は圏外で、本日ランキングに入った商品",
                newcomers, wait or "本日の新着ランクインはありません。", show_rank=False, sid="new", tab=True),
        HOWTO,
    ])
    pages = ["index.html"]
    hero_img = next((i["image"] for i in drops if i["image"]), "")
    (SITE / "index.html").write_text(page(
        config, snap, "index.html",
        f'{config["site_name"]}｜人気ランキングの値下げ・急上昇を毎日チェック',
        config["site_description"], body, "index", image=hero_img), encoding="utf-8")

    for gid, rows in data.items():
        name = names.get(gid, gid)
        fname = f"genre-{gid}.html"
        ndrop = sum(1 for i in rows if i["drop_pct"])
        body = (f'<div class="hero"><h1>{escape(name)} 人気ランキング TOP{len(rows)}</h1>'
                f'<p>{escape(snap["date"])} 時点。本日の値下げ {ndrop}件。☆でお気に入りに入れると、値下がりをお知らせします。</p></div>'
                + tools([("rank", "ランキング順位順"), ("drop", "値下げ率が大きい順"), ("off", "値下げ額が大きい順"),
                         ("cheap", "価格が安い順"), ("exp", "価格が高い順"), ("rev", "レビュー件数が多い順")],
                        drop_toggle=True)
                + grid(rows, True, "データがありません。") + HOWTO)
        (SITE / fname).write_text(page(
            config, snap, fname,
            f'{name}の人気ランキングと値下げ情報（{snap["date"]}）｜{config["site_name"]}',
            f'{name}ジャンルの人気ランキングTOP{len(rows)}と、値下げ・順位変動を毎日更新。',
            body, gid, image=next((i["image"] for i in rows if i["image"]), "")), encoding="utf-8")
        pages.append(fname)

    for code, h in history.items():
        fname = item_filename(code)
        short = h["info"]["name"][:40]
        prices = [o["price"] for o in h["obs"].values()]
        # 検索に出すのは中身のある商品ページだけ（価格が動いた、または7日以上の記録がある）
        thin = len(set(prices)) < 2 and len(prices) < INDEX_MIN_DAYS
        today_it = unique.get(code) if h["last_date"] == snap["date"] else None
        g = (today_it or {}).get("g") or next(iter(h["obs"][h["last_date"]]["ranks"]), "")
        rel_pool = [i for i in data.get(g, []) if i["code"] != code]
        related = (sorted([i for i in rel_pool if i["drop_pct"]], key=lambda i: -i["drop_pct"])
                   + [i for i in rel_pool if not i["drop_pct"]])[:4]
        (SITE / fname).write_text(page(
            config, snap, fname,
            f'{short} の価格推移｜{config["site_name"]}',
            f'{short} の価格推移。観測{len(prices)}日間の最安は{yen(min(prices))}、最高は{yen(max(prices))}。',
            item_page_body(h, snap["date"], names, today_it, related), "", noindex=thin,
            image=h["info"].get("image", "")), encoding="utf-8")
        if not thin:
            pages.append(fname)

    # お気に入り（端末のブラウザに保存）。検索には出さない
    (SITE / "favorites.html").write_text(page(
        config, snap, "favorites.html", f'お気に入り｜{config["site_name"]}',
        "お気に入りに入れた商品の、今日の価格と値下がり。",
        '<div class="hero"><h1>お気に入り</h1><p>登録したときの価格と、<span data-updated></span>の朝の価格を比べています。'
        'お気に入りはこの端末のブラウザだけに保存され、当サイトには送られません。</p></div>'
        '<p class="empty" id="favempty" hidden>まだお気に入りがありません。商品カードの☆を押すと、ここに入ります。</p>'
        '<div class="grid" id="favlist"></div>'
        f'<template id="star-tpl">{STAR}</template>', "", noindex=True), encoding="utf-8")
    # お気に入りの値下がり判定用：商品番号 → [今日の価格, 推移ページ]
    (SITE / "items.json").write_text(json.dumps(
        {"date": snap["date"], "items": {c: [i["price"], i.get("page") or ""] for c, i in unique.items()}},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    base = config["base_url"].rstrip("/")
    urls = "".join(f"<url><loc>{base}/{p}</loc><lastmod>{snap['date']}</lastmod></url>" for p in pages)
    (SITE / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
        encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    # 所有権の確認ファイルなど、そのまま公開するもの（Search Console 等。削除しない）
    static = ROOT / "static"
    if static.is_dir():
        for f in static.iterdir():
            if f.is_file():
                shutil.copy2(f, SITE / f.name)

    print(f"built {len(pages)} pages from {len(snaps)} snapshot(s): "
          f"{len(drops)} drops, {len(movers)} movers, {len(newcomers)} new")
    return 0


if __name__ == "__main__":
    sys.exit(main())
