"""data/snapshots/*.json から差分（値下げ・順位変動・期間内最安）を計算し、site/ に静的サイトを生成する。"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from datetime import date as Date
from html import escape, unescape
from urllib.parse import urlparse, quote
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history  # noqa: E402
import truedrop  # noqa: E402
import watch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SNAP_DIR = ROOT / "data" / "snapshots"
SITE = ROOT / "site"
INDEX_MIN_DAYS = 7    # 推移ページは、この日数の記録が溜まるまで noindex
INDEX_FLAT_DAYS = 14  # 価格が一度も動いていない推移ページは、この日数まで noindex


def indexable(prices: list[int]) -> bool:
    """推移ページを検索に出すか。記録が7日以上あり、価格が動いた（または14日以上同じ価格が続いた）ものだけ。"""
    return len(prices) >= INDEX_MIN_DAYS and (len(set(prices)) >= 2 or len(prices) >= INDEX_FLAT_DAYS)

CSS = """
:root{--bg:#FAFAFA;--card:#FFFFFF;--fg:#111827;--fg2:#374151;--muted:#6B7280;--line:#E5E7EB;--soft:#F4F4F5;
--drop:#059669;--drop-soft:#ECFDF5;--surge:#2563EB;--surge-soft:#EFF6FF;--warn:#B45309;--star:#111827;
--r:12px;--top:56px;--font:"Inter","Noto Sans JP",system-ui,-apple-system,"Hiragino Sans","Yu Gothic UI",sans-serif}
@media(prefers-color-scheme:dark){:root{--bg:#0B0D10;--card:#14171B;--fg:#E5E7EB;--fg2:#D1D5DB;--muted:#9CA3AF;--line:#262A30;--soft:#1C2026;
--drop:#34D399;--drop-soft:#0F2A22;--surge:#60A5FA;--surge-soft:#132238;--warn:#FBBF24;--star:#E5E7EB}}
:root{color-scheme:light dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:140px}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--font);font-size:14px;line-height:1.6;font-feature-settings:"palt" 1}
a{color:inherit}img{max-width:100%}
.num,.price,.figs,.badge,.kpi b,.stat b,td.num,.status,.rk,.count,.tabs small{font-variant-numeric:tabular-nums;font-feature-settings:"tnum" 1}
.wrap{max-width:1240px;margin:0 auto;padding:0 16px}
@media(min-width:900px){.wrap{padding:0 24px}}

/* ヘッダー */
.top{position:sticky;top:0;z-index:30;background:color-mix(in srgb,var(--bg) 92%,transparent);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}
.bar{display:flex;align-items:center;gap:12px;height:56px}
.logo{display:flex;align-items:center;gap:8px;font-weight:700;font-size:15px;text-decoration:none;letter-spacing:-.01em;min-width:0}
.logo svg{flex:none}.logo span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.status{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--fg2);border:1px solid var(--line);background:var(--card);border-radius:999px;padding:3px 10px 3px 8px;white-space:nowrap}
.status i{width:7px;height:7px;border-radius:50%;background:var(--drop);box-shadow:0 0 0 3px var(--drop-soft)}
.prl{font-size:11px;font-weight:600;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:0 5px;line-height:18px}
.hdr-meta{display:flex;align-items:center;gap:8px;margin-left:auto}
@media(max-width:560px){.hdr-meta .status{display:none}}
.favlink{display:flex;align-items:center;gap:5px;text-decoration:none;font-size:13px;font-weight:600;padding:0 12px;border-radius:999px;border:1px solid var(--line);background:var(--card);height:36px}
.favlink svg{width:16px;height:16px}
nav.cats{display:flex;gap:6px;padding:0 0 10px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;scroll-snap-type:x proximity}
nav.cats::-webkit-scrollbar{display:none}
nav.cats a{flex:none;scroll-snap-align:start;white-space:nowrap;font-size:13px;padding:0 12px;height:32px;display:flex;align-items:center;border:1px solid var(--line);border-radius:999px;text-decoration:none;background:var(--card);color:var(--fg2)}
nav.cats a:hover{border-color:var(--fg2)}
nav.cats a.on{background:var(--fg);border-color:var(--fg);color:var(--bg);font-weight:600}
@media(min-width:900px){nav.cats{flex-wrap:wrap;overflow:visible;mask-image:none}}
@media(min-width:900px){.top{position:relative;background:var(--bg)}}
@media(max-width:899px){nav.cats{mask-image:linear-gradient(90deg,#000 90%,transparent)}}
.substatus{display:none;font-size:12px;color:var(--muted);margin:12px 0 0;align-items:center;gap:8px}
@media(max-width:560px){.substatus{display:flex}}

/* 見出しと数字 */
.hero{margin:20px 0 0}
.hero h1{font-size:20px;line-height:1.4;margin:0;letter-spacing:-.01em;word-break:auto-phrase;text-wrap:balance}
.hero p{margin:4px 0 0;color:var(--muted);font-size:13px}.hero p b{color:var(--fg);font-weight:600}
@media(min-width:900px){.hero h1{font-size:28px}}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:var(--r);background:var(--card);margin:16px 0 0;overflow:hidden}
.kpi{padding:10px 14px;border-left:1px solid var(--line);text-decoration:none;display:block}.kpi:first-child{border-left:0}
.kpi span{display:block;font-size:11px;color:var(--muted);letter-spacing:.02em}
.kpi b{display:block;font-size:20px;font-weight:600;line-height:1.3;letter-spacing:-.02em}
.kpi b.d{color:var(--drop)}.kpi b.s{color:var(--surge)}
@media(max-width:560px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi:nth-child(3){border-left:0}.kpi:nth-child(n+3){border-top:1px solid var(--line)}}
.notice{display:flex;gap:8px;align-items:center;background:var(--drop-soft);border:1px solid color-mix(in srgb,var(--drop) 30%,transparent);color:var(--fg);border-radius:var(--r);padding:10px 14px;margin:12px 0 0;text-decoration:none;font-size:13px;font-weight:600}
.notice[hidden]{display:none}.notice svg{width:16px;height:16px;color:var(--drop);flex:none}

/* 道具バー */
.tools{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 0}
.tools input[type=search],.tools select{font:inherit;font-size:16px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:0 12px;height:40px}
.tools input[type=search]{flex:1 1 100%;min-width:0}
.tools select{flex:1 1 0;min-width:0}
@media(min-width:760px){.tools input[type=search]{flex:2 1 280px}.tools select{flex:0 1 200px}}
.tools label.chk{display:flex;align-items:center;gap:6px;font-size:13px;height:40px;white-space:nowrap;color:var(--fg2)}
.tools label.chk input{width:18px;height:18px;margin:0;accent-color:var(--drop)}
.seg{display:flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;height:40px;flex:none;background:var(--card)}
.seg button{border:0;background:none;color:var(--muted);width:42px;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
.seg button+button{border-left:1px solid var(--line)}
.seg button[aria-pressed=true]{background:var(--fg);color:var(--bg)}
.seg svg{width:18px;height:18px}
.count{font-size:12px;color:var(--muted);margin:8px 0 0}
.jump{display:flex;gap:6px;margin:12px 0 0;overflow-x:auto;scrollbar-width:none}
.jump::-webkit-scrollbar{display:none}
.jump a{flex:none;display:flex;align-items:center;gap:6px;font-size:13px;text-decoration:none;padding:0 12px;height:32px;border-radius:8px;background:var(--card);border:1px solid var(--line);color:var(--fg2)}
.jump a b{font-weight:600}.jump .d b{color:var(--drop)}.jump .s b{color:var(--surge)}

/* セクション */
section{margin-top:24px}
.sh{position:sticky;top:var(--top);z-index:10;background:var(--bg);display:flex;align-items:center;gap:10px;padding:10px 0;border-bottom:1px solid var(--line);margin-bottom:12px}
.sh .ic{width:28px;height:28px;border-radius:8px;display:flex;align-items:center;justify-content:center;flex:none;background:var(--soft);color:var(--fg2)}
.sh .ic svg{width:16px;height:16px}
.sh.d .ic{background:var(--drop-soft);color:var(--drop)}.sh.s .ic{background:var(--surge-soft);color:var(--surge)}
.sh h2{font-size:16px;margin:0;line-height:1.3;letter-spacing:-.01em}
.sh>div{min-width:0}.sh p{margin:0;font-size:12px;color:var(--muted);line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sh .n{margin-left:auto;font-size:12px;color:var(--muted);white-space:nowrap}
section[hidden]{display:none}

/* グリッド表示 */
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(228px,1fr));gap:12px}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:var(--r);display:flex;flex-direction:column;transition:border-color .15s}
@media(hover:hover){.card:hover{border-color:#A3A3A3}}
.card[hidden]{display:none}
.media{position:relative;aspect-ratio:1;background:var(--soft);border-radius:calc(var(--r) - 1px) calc(var(--r) - 1px) 0 0;overflow:hidden}
.media img{width:100%;height:100%;object-fit:contain;display:block;mix-blend-mode:multiply;padding:10px}
@media(prefers-color-scheme:dark){.media{background:#fff}.media img{mix-blend-mode:normal}}
.media .noimg{display:block;width:100%;height:100%}
.rk{position:absolute;left:8px;top:8px;min-width:24px;height:24px;padding:0 6px;border-radius:6px;background:var(--card);border:1px solid var(--line);color:var(--fg);font-weight:600;font-size:12px;display:flex;align-items:center;justify-content:center}
.body{display:flex;flex-direction:column;gap:6px;padding:12px;flex:1}
.badges{display:flex;flex-wrap:wrap;gap:4px;min-height:22px}
.badge{display:inline-flex;align-items:center;height:22px;padding:0 7px;border-radius:6px;font-size:12px;font-weight:600;background:var(--soft);color:var(--fg2);white-space:nowrap}
.badge.d{background:var(--drop-soft);color:var(--drop)}.badge.s{background:var(--surge-soft);color:var(--surge)}
.badge.o{background:none;border:1px solid var(--line);color:var(--muted);font-weight:500}
.badge.dl{background:none;border:1px solid color-mix(in srgb,var(--drop) 45%,transparent);color:var(--drop)}
.was{font-size:12px;color:var(--muted)}.was s{color:var(--muted)}
.mode{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;font-size:12px;color:var(--fg2);border:1px solid var(--line);border-left:3px solid var(--surge);background:var(--card);border-radius:8px;padding:8px 12px;margin:12px 0 0}.mode b{color:var(--surge)}
.ext{margin-top:16px;padding-top:12px;border-top:1px solid var(--line)}.ext p{margin:0 0 8px;font-size:12px;color:var(--muted)}
.extbtns{display:flex;flex-wrap:wrap;gap:8px}.extbtns .btn{height:36px;font-size:13px}
.title{margin:0;font-size:13px;font-weight:500;line-height:1.5;height:3em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:break-all}
.title a{text-decoration:none}
.title a::after{content:"";position:absolute;inset:0;z-index:1;border-radius:var(--r)}
.title a:focus-visible{outline:none}.card:has(.title a:focus-visible){outline:2px solid var(--surge);outline-offset:2px}
.shop{font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.shop .rv{color:var(--fg2)}
.figs{display:flex;align-items:baseline;flex-wrap:wrap;gap:0 8px;margin-top:2px}
.price{font-size:20px;font-weight:700;letter-spacing:-.02em;line-height:1.2}
.price small{font-size:12px;font-weight:600;margin-left:1px}

.save{font-size:12px;font-weight:600;color:var(--drop);margin-left:auto}
.trend{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted);min-height:22px}
.spark{flex:none;width:56px;height:20px}
.spark polyline{fill:none;stroke:var(--muted);stroke-width:1.5;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}
.spark circle{fill:var(--muted)}
.spark.dn polyline{stroke:var(--drop)}.spark.dn circle{fill:var(--drop)}
.spark.upc polyline{stroke:var(--fg2)}
.vd{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:500}
.vd.good{color:var(--drop)}.vd.bad{color:var(--warn)}
.actions{position:relative;z-index:2;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px;margin-top:auto;padding-top:6px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:4px;height:36px;padding:0 12px;border-radius:8px;font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap;border:1px solid transparent;cursor:pointer;font-family:inherit}
.btn.p{background:var(--fg);color:var(--bg)}.btn.p:hover{opacity:.88}
.btn.s{background:var(--card);border-color:var(--line);color:var(--fg)}.btn.s:hover{border-color:var(--fg2)}
.btn.only{grid-column:1/-1}
.fav{position:absolute;top:8px;right:8px;z-index:3;width:36px;height:36px;border-radius:8px;border:1px solid var(--line);background:var(--card);display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0;color:var(--muted)}
.fav svg{width:18px;height:18px}.fav[aria-pressed=true]{color:var(--star);border-color:var(--star)}
.fav[aria-pressed=true] path{fill:currentColor}

/* リスト表示（スマホの標準） */
.list .grid,.grid.list{grid-template-columns:minmax(0,1fr);gap:0;border:1px solid var(--line);border-radius:var(--r);background:var(--card);overflow:hidden}
.list .card{flex-direction:row;border:0;border-radius:0;border-top:1px solid var(--line);gap:12px;padding:12px 12px 12px 12px}
.list .card:first-child{border-top:0}
.list .media{flex:none;width:84px;height:84px;aspect-ratio:auto;border-radius:8px}
.list .media img{padding:4px}
.list .rk{left:4px;top:4px;height:20px;min-width:20px;font-size:11px;padding:0 4px}
.list .body{padding:0;gap:4px;min-width:0}
.list .title{height:auto;max-height:3em;padding-right:40px}
.list .badges{min-height:0;padding-right:40px}.list .badges:empty{display:none}
.list .price{font-size:18px}
.list .trend{min-height:0}
.list .actions{grid-template-columns:repeat(2,minmax(0,1fr));padding-top:4px}
.list .btn{height:32px;font-size:12px}
.list .fav{top:10px;right:10px;width:32px;height:32px}
.list .title a::after{border-radius:0}
@media(min-width:900px){.list .grid{grid-template-columns:repeat(2,minmax(0,1fr))}.list .card:nth-child(2){border-top:0}.list .card:nth-child(even){border-left:1px solid var(--line)}}

.gl{margin-top:12px}
.empty{color:var(--muted);padding:16px;background:var(--card);border:1px dashed var(--line);border-radius:var(--r);font-size:13px}

/* 商品ページ */
.crumb{font-size:12px;color:var(--muted);margin:16px 0 0}.crumb a{color:var(--muted)}
.item{display:grid;grid-template-columns:minmax(0,320px) minmax(0,1fr);gap:28px;align-items:start;margin-top:16px}
@media(max-width:720px){.item{grid-template-columns:1fr;gap:16px}}
.item .media{border:1px solid var(--line);border-radius:var(--r)}
@media(max-width:720px){.item .media{aspect-ratio:4/3}}
.item h1{margin:0 0 4px;font-size:17px;line-height:1.5;letter-spacing:-.01em}
.bigprice{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 12px;margin:14px 0 0}
.bigprice .price{font-size:32px}.bigprice s{color:var(--muted);font-size:14px}
.bigprice .save{margin-left:0;font-size:14px}
.verdict{border:1px solid var(--line);border-left:3px solid var(--muted);border-radius:8px;padding:10px 14px;margin:14px 0 0;font-size:13px;background:var(--card)}
.verdict b{display:block;font-size:14px}
.verdict.good{border-left-color:var(--drop)}.verdict.good b{color:var(--drop)}
.verdict.bad{border-left-color:var(--warn)}.verdict.bad b{color:var(--warn)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));border:1px solid var(--line);border-radius:var(--r);background:var(--card);margin:14px 0 0;overflow:hidden}
.stat{padding:10px 14px;border-right:1px solid var(--line);border-bottom:1px solid var(--line);margin:0 -1px -1px 0}
.stat b{display:block;font-size:16px;font-weight:600}.stat span{font-size:11px;color:var(--muted)}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.btns .btn{height:44px;padding:0 18px;font-size:14px}
.btns .btn svg{width:18px;height:18px}
@media(max-width:720px){.btns .btn.p{flex:1 1 100%}.btns .btn.s{flex:1 1 0;padding:0 8px}}
h2.sec{font-size:16px;margin:32px 0 4px}.lead{color:var(--muted);font-size:12px;margin:0 0 12px}
.chart{position:relative;background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:12px;--series:var(--fg);max-width:680px}
.chart svg{display:block;width:100%;height:auto}
.chart .grid-l{stroke:var(--line);stroke-width:1}.chart text{fill:var(--muted);font-size:12px;font-family:var(--font);font-variant-numeric:tabular-nums}
.chart .line,.chart .grid-l,.chart .cross{vector-effect:non-scaling-stroke}
.chart .last{fill:var(--fg);font-weight:700}
.chart .line{fill:none;stroke:var(--series);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.chart .dot{fill:var(--series);stroke:var(--card);stroke-width:2}
.chart .cross{stroke:var(--muted);stroke-width:1;stroke-dasharray:3 3}.chart .hit{fill:transparent}
.tip{position:absolute;top:8px;transform:translateX(-50%);background:var(--fg);color:var(--bg);font-size:12px;padding:3px 9px;border-radius:6px;white-space:nowrap;pointer-events:none;font-variant-numeric:tabular-nums}
.tbl{overflow-x:auto;border:1px solid var(--line);border-radius:var(--r);background:var(--card)}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:9px 14px;border-bottom:1px solid var(--line);text-align:left}tr:last-child td{border-bottom:0}
th{color:var(--muted);font-weight:500;font-size:11px;letter-spacing:.02em}
td.num{white-space:nowrap}td.r,th.r{text-align:right}.down{color:var(--drop);font-weight:600}

.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--fg);color:var(--bg);padding:10px 16px;border-radius:10px;font-size:13px;z-index:50;max-width:calc(100% - 32px)}
.toast[hidden]{display:none}
.howto{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:4px 16px;margin:32px 0 0;font-size:13px;color:var(--fg2)}
.howto summary{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center}
.howto ul{margin:0 0 12px;padding-left:1.2em}.howto li{margin:4px 0}
.read{margin:8px 0 0;padding-left:1.2em;font-size:14px;line-height:1.8;color:var(--fg2);max-width:720px}.read li{margin:2px 0}
.flinks a{color:inherit}
.doc{max-width:720px;font-size:14px;line-height:1.85;color:var(--fg2)}.doc h2{font-size:17px;color:var(--fg);margin:28px 0 6px}
.doc ol,.doc ul{padding-left:1.3em}.doc li{margin:4px 0}
.rtbl td,.rtbl th{white-space:nowrap}

footer{border-top:1px solid var(--line);margin-top:40px;padding-top:20px;padding-bottom:8px;color:var(--muted);font-size:12px;line-height:1.7}
footer .fh{display:flex;flex-wrap:wrap;align-items:center;gap:8px;color:var(--fg2);font-weight:600;margin-bottom:8px}
footer p{margin:4px 0;max-width:72em}
.credit{padding-bottom:36px}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}

/* ---- v3（2026）：仕上げ ---- */
@view-transition{navigation:auto}
::view-transition-old(root),::view-transition-new(root){animation-duration:.18s}
main{overflow-x:clip}
p,li{text-wrap:pretty}
.hero{margin:24px 0 0}
.eyebrow{margin:0 0 6px!important;font-size:12px!important;font-weight:600;color:var(--drop)!important;letter-spacing:.02em}
.hero h1{font-size:24px;line-height:1.35;font-weight:700;letter-spacing:-.02em}
@media(min-width:900px){.hero h1{font-size:34px}}
.hero p{font-size:13px;line-height:1.7;max-width:46em;color:var(--fg2)}
.kpis{display:flex;gap:0;margin:18px 0 0;border-radius:12px}
.kpi{flex:1 1 0;min-width:0;padding:10px 12px;border-left:1px solid var(--line)}
.kpi.main{flex:1.4 1 0}
.kpi span{font-size:12px;color:var(--fg2)}
.kpi b{font-size:20px;color:var(--fg)}.kpi b small{font-size:12px;font-weight:600;margin-left:2px;color:var(--muted)}
.kpi.main b{color:var(--drop)}
@media(max-width:560px){.kpis{grid-template-columns:none}.kpi:nth-child(n+3){border-top:0}.kpi:nth-child(3){border-left:1px solid var(--line)}
 .kpi{padding:8px 10px}.kpi b{font-size:17px}.kpi:nth-child(4){display:none}}
.mode{border-left:1px solid var(--line);background:var(--soft);border-color:var(--line);color:var(--fg2);border-radius:8px}
.mode b{color:var(--fg)}
.sh p{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;line-clamp:2;-webkit-box-orient:vertical}
.sh h2{font-size:15px}
.badge,.rk{border-radius:8px}.prl{border-radius:6px}
/* カード：1カード1リンク。主ボタンなし、副リンク1つ */
.card{transition:transform .2s cubic-bezier(.2,.8,.2,1),box-shadow .2s,border-color .2s}
@media(hover:hover){.card:hover{transform:translateY(-1px);border-color:var(--line);box-shadow:0 1px 2px rgb(0 0 0/.04),0 8px 24px -12px rgb(0 0 0/.14)}}
.card:active{transform:scale(.99)}
.body,.list .card>.body{min-width:0;flex:1 1 auto}
.title{font-size:13.5px;line-height:1.5;height:auto;min-height:3em;line-clamp:2;word-break:normal;overflow-wrap:anywhere}
.list .title{min-height:0}
.price{font-size:22px}.list .price{font-size:20px}
.actions{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-top:8px;margin-top:auto}
.hint{display:inline-flex;align-items:center;gap:2px;font-size:12px;font-weight:600;color:var(--fg2)}
.hint svg{width:14px;height:14px}
.lk{position:relative;z-index:2;display:inline-flex;align-items:center;gap:4px;height:30px;padding:0 10px;border:1px solid var(--line);border-radius:999px;font-size:12px;font-weight:600;text-decoration:none;color:var(--fg);background:var(--card);white-space:nowrap}
.lk svg{width:12px;height:12px;color:var(--muted)}
.lk:hover{border-color:var(--fg2)}
.fav{border:0;width:32px;height:32px;border-radius:999px;background:color-mix(in srgb,var(--card) 82%,transparent);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
.list .fav{top:8px;right:8px}
.list .media{width:88px;height:88px}
@media(prefers-color-scheme:dark){.media{background:color-mix(in srgb,#fff 90%,var(--card))}.media img{border-radius:6px}.list .media img{padding:6px}}
#new .nb{display:none}
.badges:empty{display:none}
/* 折りたたみ */
.clip .grid>.card:nth-child(n+7){display:none}
.more{display:flex;align-items:center;justify-content:center;gap:6px;width:100%;height:44px;margin-top:10px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--fg);font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.more .num{color:var(--muted);font-weight:500}.more svg{width:14px;height:14px;transform:rotate(90deg);color:var(--muted)}
.more[hidden]{display:none}
/* 商品ページ */
.item h1{font-size:16px}
.bigprice{margin:8px 0 0}.item .shop{margin:8px 0 0}
@media(max-width:720px){.item .media{aspect-ratio:auto;width:min(220px,56vw);height:min(220px,56vw)}}
.wait{font-size:13px;color:var(--fg2);background:var(--soft);border-radius:12px;padding:12px 14px;margin:0;max-width:680px}

/* PC：値下げが少ない日は、見出しの右に値下げを並べる（空白を作らない） */
@media(min-width:1100px){.lead-grid.few{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:40px;align-items:start}
 .lead-grid.few #drops{margin-top:24px}.lead-grid.few #drops .grid{grid-template-columns:minmax(0,1fr)}
 .lead-grid.few #drops .card{flex-direction:row}.lead-grid.few #drops .media{width:180px;flex:none;aspect-ratio:1;border-radius:11px 0 0 11px}}
@media(min-width:900px){nav.cats{flex-wrap:nowrap;overflow-x:auto;mask-image:linear-gradient(90deg,#000 92%,transparent)}}

/* ---- v3.1 ---- */
.actions{justify-content:flex-end;padding-top:6px}
.lk{height:auto;padding:4px 0;border:0;background:none;color:var(--muted);font-weight:500}
.lk:hover{color:var(--fg)}
.sh{display:block;padding:12px 0 10px}
.shr{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.sh h2{display:flex;align-items:center;gap:7px;font-size:17px;font-weight:700}
.sh .ic{width:auto;height:auto;background:none!important;border-radius:0}.sh .ic svg{width:16px;height:16px}
.sh p{margin-top:2px;font-size:12.5px}
.sh .n{margin-left:0}
.tools{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;align-items:center}
.tools input[type=search]{grid-column:1/-1}
@media(min-width:760px){.tools{grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr) auto}.tools input[type=search]{grid-column:auto}}
.tools select{appearance:none;-webkit-appearance:none;text-overflow:ellipsis;white-space:nowrap;padding-right:32px;width:100%;
 background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%236B7280' stroke-width='2' stroke-linecap='round'%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3C/svg%3E");
 background-repeat:no-repeat;background-position:right 10px center;background-size:16px}
.tools label.chk{grid-column:auto}
.findh{font-size:17px;font-weight:700;margin:36px 0 0;letter-spacing:-.01em}
@media(prefers-color-scheme:dark){.media{background:#E6E7EA}.media img{filter:brightness(.9)}}
@media(min-width:1100px){.lead-grid.few{align-items:center}}
.card{container-type:inline-size}
body:not(.list) .grid:not(.list) .body>:first-child{padding-right:36px}
th{white-space:nowrap}td.ell{max-width:11em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media(max-width:720px){.item .media{width:100%;max-width:300px;height:auto;aspect-ratio:1;margin-inline:auto}}
.day1{margin-top:14px}

/* ---- v3.2 ---- */
.meta{display:flex;align-items:baseline;justify-content:space-between;gap:10px;min-width:0}
.meta .shop{min-width:0;flex:1 1 auto}
.meta .lk{flex:none;padding:0}
body:not(.list) .grid:not(.list) .media{aspect-ratio:4/3}
body:not(.list) .grid:not(.list) .media img{padding:16px}
body:not(.list) .grid:not(.list) .body>:first-child{padding-right:0}
body:not(.list) .grid:not(.list) .title,body:not(.list) .grid:not(.list) .badges{padding-right:36px}
.title{overflow:hidden;text-overflow:ellipsis}
.modes{display:flex;align-items:center;gap:8px;margin:10px 0 0;font-size:12px;color:var(--muted)}
.modes i{width:6px;height:6px;border-radius:50%;background:var(--muted);flex:none}
.eyebrow{color:var(--fg2)!important}.kpi.main b{color:var(--fg)}
.crumb a{text-decoration:none}.crumb a:hover{text-decoration:underline}
a.prl{text-decoration:none}
.btns .btn.ico{width:44px;padding:0;flex:none}.btns .btn.ico svg{width:18px;height:18px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media(max-width:720px){.btns .btn.s:not(.ico){flex:1 1 0}.item .media{margin-inline:0}}
.tl{display:inline-flex;align-items:center;gap:3px;font-size:13px;color:var(--fg2);text-decoration:none}
.tl svg{width:12px;height:12px;color:var(--muted)}.tl:hover{color:var(--fg)}
.extbtns{gap:16px}
.navwrap{position:relative}
.navnext{display:none}
@media(min-width:900px){.navnext{display:flex;position:absolute;right:0;top:0;width:32px;height:32px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--fg2);align-items:center;justify-content:center;cursor:pointer;padding:0}
 .navnext svg{width:16px;height:16px}.navnext[hidden]{display:none}nav.cats{padding-right:40px}}
body:not(.list) .grid:not(.list) .meta{flex-direction:column;align-items:stretch;gap:2px}
body:not(.list) .grid:not(.list) .meta .lk{align-self:flex-end;margin-top:4px}

/* ---- v3.3 ---- */
.lk{font-size:11.5px;gap:2px}
footer.wrap{margin-top:48px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}

@media(min-width:1100px){.lead-grid.few{align-items:start}.lead-grid.few #drops{margin-top:24px}.lead-grid.few .hero{margin-top:24px}}
.modes{align-items:flex-start}.modes i{margin-top:.55em}
.badge.s{background:var(--soft);color:var(--fg)}
@media(prefers-color-scheme:dark){.media{outline:1px solid rgb(255 255 255/.06);outline-offset:-1px}}

.list .card .body{container-type:inline-size}
@media(max-width:720px){.item .media{width:100%;max-width:none;height:auto;aspect-ratio:4/3}}
.bigprice .price{font-size:32px;font-weight:700;letter-spacing:-.02em}.bigprice .price small{font-size:16px}

/* ---- v3.4 ---- */
.body{position:relative}
.fav,.list .fav{top:0;right:0}
body:not(.list) .grid:not(.list) .fav{top:-6px;right:-6px}
@media(min-width:1100px){.lead-grid.few{padding-top:32px}}
.lead-grid.few #drops .fav{top:0;right:0}
body:not(.list) .grid:not(.list) .meta{flex-direction:row;align-items:baseline}
body:not(.list) .grid:not(.list) .meta .lk{align-self:auto;margin-top:0}
.meta .shop{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.trend{display:flex;align-items:center;gap:8px}.trend .lk{margin-left:auto;flex:none}
.lk{position:relative}.lk::after{content:"";position:absolute;inset:-12px -8px}
.lk:hover{text-decoration:underline;text-underline-offset:3px}
.lks{display:inline-flex;align-items:center;gap:12px;flex:none;margin-left:auto}.trend .lks .lk{margin-left:0}
.lks .lk:has(+.lk) .lt,.lks .lk+.lk .lt{display:none}
.prt{font-size:12px;color:var(--muted)}
@media(max-width:560px){.prt{display:none}.hero .eyebrow{display:none}}
.item h1{font-size:20px;font-weight:700;line-height:1.35;text-wrap:balance;margin-bottom:4px}
.bigprice{margin-bottom:8px}
@media(min-width:1100px){.lead-grid.few #drops .sh{padding-top:0}.lead-grid.few .hero{margin-top:0}.lead-grid.few #drops{margin-top:0}}

/* ---- v3.5 ---- */
.src{display:inline-block;font-size:10.5px;line-height:1.5;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:0 4px;margin-right:5px;vertical-align:1px}
.meta,.trend{gap:12px}
.lk{color:var(--fg2)}
@media(hover:hover) and (pointer:fine){.tools input[type=search],.tools select{font-size:14px;height:38px}}
@media(min-width:1100px){.lead-grid.few{align-items:stretch}.lead-grid.few .lead-l{display:flex;flex-direction:column}.lead-grid.few .modes{margin-top:auto}}
body:not(.list) .grid:not(.list) .fav{top:6px;right:4px}
@media(max-width:560px){.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.kpi:nth-child(4){display:block}
 .kpi:nth-child(3){border-left:0}.kpi:nth-child(n+3){border-top:1px solid var(--line)}}

/* ---- v3.6 ---- */
@media(min-width:1100px){.lead-grid.few .kpis{margin-top:auto}.lead-grid.few .modes{margin-top:10px}}
.figl{display:none}
body:not(.list) .grid:not(.list) .figl{display:inline-flex;margin-left:auto;align-self:center}
body:not(.list) .grid:not(.list) .meta .lk{display:none}
.figs{display:flex;align-items:baseline;gap:8px}
.src2{font-size:13px;color:var(--fg2);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
@media(max-width:560px){table td:nth-child(3),table th:nth-child(3){width:3.5em}}
.item p.shop{margin-top:6px}.item .src2{margin-top:8px;padding-top:8px;border-top:1px solid var(--line)}
.lk .lt{display:none}.list .lk .lt{display:inline;margin-left:-4px}
.ml{display:contents}
nav.cats,nav.cats.fl.fr{mask-image:none}
nav.cats.fr{mask-image:linear-gradient(90deg,#000 82%,transparent)}
nav.cats.fl{mask-image:linear-gradient(90deg,transparent,#000 18%)}
nav.cats.fl.fr{mask-image:linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)}

/* ---- v4 usability ---- */
.hs{display:none}
@media(max-width:560px){.hero p:not(.hs):not(.eyebrow){display:none}.hero .hs{display:block;margin-top:6px}
 .hero h1{font-size:24px}
 .kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))!important;margin-top:12px}
 .kpi{padding:8px 10px!important;border-top:0!important;border-left:1px solid var(--line)!important}.kpi:first-child{border-left:0!important}
 .kpi span{font-size:10px}.kpi b{font-size:15px}.kpi:nth-child(4){display:block}
 .item{display:grid;grid-template-columns:96px minmax(0,1fr);column-gap:14px;align-items:start}
 .item>div:not(.media){display:contents}
 .item>div:not(.media)>*{grid-column:1/-1}
 .item .media{grid-column:1;grid-row:1;width:96px!important;height:96px!important;aspect-ratio:1!important;max-width:none!important;margin:0!important}
 .item h1{grid-column:2!important;grid-row:1;align-self:center;font-size:16px!important;margin:0!important;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
 .item .bigprice{margin-top:14px}
 .item .btns .btn.p{flex:1 1 100%;height:48px}
 td.ell{white-space:normal;max-width:9em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
}
#drops .vd.good{display:none}
.vd.good{color:var(--fg2);font-weight:500}
.fav::before{content:"";position:absolute;inset:-6px}
nav.cats a{height:40px}
.lk::after{inset:-14px -10px}
.crumb a,.tl{display:inline-flex;align-items:center;min-height:44px}
.extbtns{display:flex;gap:16px;flex-wrap:wrap}
.toast{bottom:calc(20px + env(safe-area-inset-bottom));display:flex;align-items:center;gap:12px}
.toast button{min-height:44px;padding:0 4px;border:0;background:none;color:inherit;font:inherit;font-weight:700;text-decoration:underline;cursor:pointer}
.toast[hidden]{display:none}
:where(a,button,summary,input,select):focus-visible{outline:2px solid var(--surge);outline-offset:2px}
nav.cats{scroll-padding-inline:16px}
nav.cats.fr{mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent)}
nav.cats.fl{mask-image:linear-gradient(90deg,transparent,#000 28px)}
nav.cats.fl.fr{mask-image:linear-gradient(90deg,transparent,#000 28px,#000 calc(100% - 28px),transparent)}
@keyframes bump{50%{transform:scale(1.15)}}
.favlink.bump .num{display:inline-block;animation:bump .15s ease}
@media(prefers-reduced-motion:reduce){.favlink.bump .num{animation:none}}

/* ---- v4.1 ---- */
.lk .lt,.list .lk .lt{display:inline;margin-left:-4px}
.lk{font-size:13px;font-weight:600;color:var(--fg2)}
.sl{flex:none;font-size:10px;color:var(--muted);margin-right:-4px}
.trend .vd{min-width:0}
.item .bigprice{margin-top:16px}
.item .shop{margin:4px 0 0;font-size:13px;color:var(--fg2)}
.item .lead.src2{margin-top:2px;border-top:0;padding-top:0}
.adn{margin:6px 0 0;font-size:11px;color:var(--muted)}
.same{margin:8px 0 0;padding:12px 14px;border:1px solid var(--line);border-radius:10px;background:var(--card);font-size:13px;color:var(--fg2)}
.same b{color:var(--fg);font-variant-numeric:tabular-nums;margin-left:4px}
td.ell{white-space:nowrap!important;display:table-cell!important;max-width:9em;overflow:hidden;text-overflow:ellipsis}
.fav::before{inset:-12px}
.verdict,.verdict.good,.verdict.bad{border-left-width:1px;border-left-color:var(--line);border-radius:10px}
@media(min-width:900px){.lead-grid:not(.few) .kpis{max-width:760px}}
.item{row-gap:0}.item .bigprice{margin-top:16px!important}.item .shop{margin-top:2px!important}.item .lead.src2{margin:2px 0 0!important}.item .btns{margin-top:14px}

/* ---- v4.2 ---- */
.wr{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-top:2px}
.wr .save{margin-left:auto}
.lk{font-weight:500;color:var(--fg2)}.lk:hover,.lk:focus-visible{color:var(--fg);text-decoration:underline}
.sh p{word-break:auto-phrase;text-wrap:pretty}
@media(max-width:560px){.hero h1{font-size:20px!important;line-height:1.35}.hero h1 br{display:none}.hero .hs{display:none!important}}
.figl{display:none!important}
body:not(.list) .grid:not(.list) .meta .lk{display:inline-flex}
.verdict b{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.dots{display:inline-flex;align-items:center;gap:4px;font-weight:500;font-size:11px;color:var(--muted)}
.dots i{width:6px;height:6px;border-radius:50%;background:var(--line)}.dots i.on{background:var(--fg)}
.dots span{margin-left:4px;font-variant-numeric:tabular-nums}

/* ---- v4.3 ---- */
body:not(.list) .grid:not(.list) .meta{display:flex;flex-direction:column;align-items:stretch;gap:2px}
body:not(.list) .grid:not(.list) .meta .shop{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
body:not(.list) .grid:not(.list) .meta .lk{align-self:flex-end;margin-top:2px}
.item .media img{view-transition-name:pimg}
::view-transition-group(pimg){animation-duration:.2s}

/* ---- v4.4 5段のカード ---- */
.card .title{padding-right:36px;margin-top:0}
.figs .badges{display:inline-flex;flex-wrap:nowrap;gap:4px;min-height:0;margin-left:auto;align-self:center}
.figs{flex-wrap:nowrap;align-items:center}
.figs .price{flex:none}

/* ---- v4.5 ---- */
.vsame{display:block;margin-top:8px;padding-top:8px;border-top:1px solid var(--line);color:var(--fg2)}
.verdict .vsame b{display:inline;font-size:inherit;color:var(--fg);margin-left:4px;font-variant-numeric:tabular-nums}
.wr,.save,.was{font-variant-numeric:tabular-nums}
.card{transition:transform .12s ease}.card:active{transform:scale(.99)}
@media(prefers-reduced-motion:reduce){.card,.card:active{transition:none;transform:none}}

/* ---- v4.6 星 ---- */
.shop{display:flex;align-items:center;gap:6px;min-width:0}
.sn{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rvs{display:inline-flex;align-items:center;gap:3px;flex:none;white-space:nowrap}
.stars{position:relative;display:inline-block;font-size:11px;line-height:1;letter-spacing:1px;color:color-mix(in srgb,var(--muted) 35%,transparent)}
.stars::before{content:"★★★★★";position:absolute;left:0;top:0;width:var(--r);overflow:hidden;white-space:nowrap;color:#F59E0B}
.rn{font-size:12px;font-weight:600;color:var(--fg2);font-variant-numeric:tabular-nums}
.rc{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}
.stat .rvs .stars{font-size:14px}.stat .rvs .rn{font-size:15px}

/* ---- v4.7 スマホのジャンルは開く一覧 ---- */
.catdd{display:none}
@media(max-width:720px){
 .navwrap{display:none}
 .catdd{display:block;position:relative;padding:0 0 10px}
 .catdd summary{list-style:none;display:flex;align-items:center;gap:8px;height:44px;padding:0 14px;border:1px solid var(--line);border-radius:12px;background:var(--card);cursor:pointer;font-size:14px}
 .catdd summary::-webkit-details-marker{display:none}
 .cdl{font-size:12px;color:var(--muted)}
 .cdv{font-weight:600;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .catdd summary svg{width:16px;height:16px;color:var(--muted);transform:rotate(90deg);transition:transform .15s}
 .catdd[open] summary svg{transform:rotate(-90deg)}
 .cdlist{position:absolute;left:0;right:0;top:50px;z-index:40;display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:10px;max-height:min(70vh,520px);overflow:auto;border:1px solid var(--line);border-radius:12px;background:var(--card);box-shadow:0 12px 32px rgb(0 0 0/.14)}
 .cdlist a{display:flex;align-items:center;min-height:44px;padding:0 12px;border-radius:8px;text-decoration:none;color:var(--fg);font-size:13px;background:var(--bg)}
 .cdlist a.on{background:var(--fg);color:var(--bg);font-weight:600}
}
@media(max-width:720px) and (prefers-reduced-motion:reduce){.catdd summary svg{transition:none}}
.revlink{display:flex;align-items:center;gap:8px;min-height:44px;margin-top:10px;padding:0 14px;border:1px solid var(--line);border-radius:10px;background:var(--card);text-decoration:none;color:var(--fg)}
.revlink .stars{font-size:14px}.revlink .rn{font-size:14px}
.revlink .rvt{margin-left:auto;font-size:12px;color:var(--fg2);white-space:nowrap}.revlink svg{width:12px;height:12px;color:var(--muted);flex:none}
.revlink:hover .rvt{color:var(--fg);text-decoration:underline}
.rvl{position:relative;z-index:2;display:inline-flex;flex:none;text-decoration:none;color:inherit;border-radius:4px}
.rvl::after{content:"";position:absolute;inset:-14px -6px}
.rvl:hover .rn{text-decoration:underline}
.fav[hidden]{display:none!important}
html,body{overflow-x:clip}
@media(prefers-reduced-motion:reduce){::view-transition-old(root),::view-transition-new(root){animation:none}.card:hover,.card:active{transform:none}}
"""

APP_JS = (ROOT / "src" / "app.js").read_text(encoding="utf-8")
ASSET_V = hashlib.sha1((CSS + APP_JS).encode("utf-8")).hexdigest()[:8]


def analyze(snaps: list[dict], hist: dict, provisional: bool) -> dict[str, list[dict]]:
    """最新スナップショットの各商品に、平常価格との比較（本当の値下げ）と順位の変動を付ける。"""
    today, past = snaps[-1], snaps[:-1]
    prev_rank = {
        gid: {it["code"]: it["rank"] for it in items}
        for gid, items in (past[-1]["genres"].items() if past else [])
    }
    # 前日に取得した深さ（何位まで取ったか）。それより下の順位は「前日は圏外」と言えない
    prev_depth = {gid: max(r.values(), default=0) for gid, r in prev_rank.items()}
    day = today["date"]
    out: dict[str, list[dict]] = {}
    for gid, items in today["genres"].items():
        rows = []
        for it in items:
            row = dict(it)
            obs = (hist["items"].get(it["code"]) or {}).get("obs", [])
            j = truedrop.judge(obs, day, it["price"], provisional)
            row["judge"] = j
            row["normal"] = j["normal"]
            row["was"] = j["normal"] if j["drop"] else None      # 打ち消し線は「平常価格」
            row["drop_pct"] = j["pct"] if j["drop"] else 0
            row["off"] = j["off"] if j["drop"] else 0
            row["days"] = j["days"]
            row["is_low"] = j["new_low"]
            if not row["jan"] and (hist["items"].get(it["code"]) or {}).get("jan"):
                row["jan"] = hist["items"][it["code"]]["jan"]
            pr = prev_rank.get(gid, {}).get(it["code"])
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


NOISE_RE = re.compile(r"【[^】]*】|\[[^\]]*\]|［[^］]*］|（[^）]*）|\([^)]*\)|「[^」]*」|<[^>]*>|＜[^＞]*＞")


def search_words(name: str, n: int = 4) -> str:
    """長い商品名から、外部サイトで検索するための短い語句を作る（宣伝文句の括弧を除き、先頭の数語）。"""
    words = [w for w in re.split(r"[\s　/|｜・,、]+", NOISE_RE.sub(" ", name)) if w]
    return " ".join(words[:n]) or name[:30]


def mall_url(url: str) -> str:
    """Yahoo!ショッピングへのリンクを、バリューコマース（NAINS AFFILIATE）の紹介リンクで包む。
    config.json の vc_referral（...referral?sid=..&pid=..&vc_url= の形）が空なら、そのまま返す。"""
    base = CTX.get("vc_referral", "")
    if not base or not url or "valuecommerce" in url:
        return url
    host = urlparse(url).netloc
    if not host.endswith("shopping.yahoo.co.jp"):
        return url
    return base + quote(url, safe="")


def amazon_url(it: dict) -> str:
    """Amazonの検索リンク。JANコードがあれば JAN、なければ商品名の先頭の語句で探す。
    Amazonの価格は取得・表示しない（APIなしでの掲載は規約違反）。"""
    if not CTX["amazon_tag"]:  # 2026-12-27 から空（規約 第6条(y)(z) のため外した。CLAUDE.md 参照）
        return ""
    q = it.get("jan") or search_words(it.get("name", ""))
    if not q:
        return ""
    return f'https://www.amazon.co.jp/s?k={quote(q)}&tag={quote(CTX["amazon_tag"])}'


def rakuten_url(it: dict) -> str:
    """楽天市場の検索リンク（楽天アフィリエイト）。JANコードがあれば JAN、なければ商品名の先頭の語句で探す。"""
    rid = CTX.get("rakuten_id", "")
    if not rid:
        return ""
    q = it.get("jan") or search_words(it.get("name", ""))
    if not q:
        return ""
    target = f"https://search.rakuten.co.jp/search/mall/{quote(q, safe='')}/"
    return f"https://hb.afl.rakuten.co.jp/hgc/{rid}/?pc={quote(target, safe='')}&link_type=text"


STAR = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9 '
        '6.8 19.6l1-5.8L3.6 9.7l5.8-.8z" fill="none" stroke="currentColor" stroke-width="1.8" '
        'stroke-linejoin="round"/></svg>')
ICON = {
    "share": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" '
              'stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12M8 7l4-4 4 4"/><path d="M5 12v7a2 2 0 002 2h10a2 2 0 002-2v-7"/></svg>'),
    "out": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M7 17L17 7M9 7h8v8"/></svg>'),
    "chev": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>'),
    "drop": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M3 7l7 7 4-4 7 7"/><path d="M21 11v6h-6"/></svg>'),
    "surge": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" '
              'stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l7-7 4 4 7-7"/><path d="M21 13V7h-6"/></svg>'),
    "new": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5'
            'M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6"/></svg>'),
    "bell": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 1112 0c0 7 3 9 3 9H3s3-2 3-9"/>'
             '<path d="M10.3 21a1.9 1.9 0 003.4 0"/></svg>'),
    "grid": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2">'
             '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
             '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/></svg>'),
    "list": ('<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" '
             'stroke-linecap="round"><rect x="4" y="5" width="5" height="5" rx="1.2"/><rect x="4" y="14" width="5" '
             'height="5" rx="1.2"/><path d="M12 7h8M12 16h8"/></svg>'),
}


def sparkline(prices: list[int]) -> str:
    """カード用の小さな価格推移。2日分以上あるときだけ描く。"""
    if len(prices) < 2:
        return ""
    W, H, P = 56, 20, 3
    lo, hi = min(prices), max(prices)
    rng = (hi - lo) or 1
    n = len(prices) - 1
    pts = [(round(P + i / n * (W - 2 * P), 1),
            round(H / 2 if hi == lo else P + (hi - p) / rng * (H - 2 * P), 1)) for i, p in enumerate(prices)]
    cls = "dn" if prices[-1] < prices[-2] else "upc" if prices[-1] > prices[-2] else ""
    x, y = pts[-1]
    return (f'<svg class="spark {cls}" viewBox="0 0 {W} {H}" aria-hidden="true">'
            f'<polyline points="{" ".join(f"{a},{b}" for a, b in pts)}"/>'
            f'<circle cx="{x}" cy="{y}" r="2.2"/></svg>')


def verdict(it: dict) -> tuple[str, str, str]:
    """観測した範囲だけで言える「今の値段の位置」。(短い表示, 説明, 種類)。断定や最安保証はしない。"""
    j = it.get("judge") or {}
    p, normal, days = it["price"], j.get("normal"), j.get("days", len(it.get("obs") or [1]))
    if j.get("drop"):
        return ("最安を更新",
                f"過去30日の平常価格（中央値）{yen(normal)}より{yen(j['off'])}安く、30日の最安も更新しています。", "good")
    if normal is None:
        return (f"観測{days}日目", "まだ比べられる記録がありません。", "")
    if days < truedrop.MIN_DAYS:
        return (f"観測{days}日・判定待ち",
                f"記録が{truedrop.MIN_DAYS}日分たまると、平常価格と比べて判定します（いまの平常価格の目安は{yen(normal)}）。", "")
    if p > normal * 1.03:
        return ("平常より高め", f"過去30日の平常価格（中央値）は{yen(normal)}です。", "bad")
    if p < normal:
        return ("平常よりやや安い", f"過去30日の平常価格（中央値）{yen(normal)}より少し安いですが、値下げの条件には届いていません。", "")
    return ("平常どおり", f"過去30日の平常価格（中央値）は{yen(normal)}です。", "")


def stars(avg: float, count: int) -> str:
    pct = max(0.0, min(100.0, avg / 5 * 100))
    return (f'<span class="rvs" role="img" aria-label="レビュー平均{avg:g}（{count:,}件）">'
            f'<span class="stars" style="--r:{pct:.0f}%" aria-hidden="true">★★★★★</span>'
            f'<span class="rn" aria-hidden="true">{avg:g}</span><span class="rc" aria-hidden="true">({count:,})</span></span>')


def num_yen(n: int) -> str:
    return f'{n:,}<small>円</small>'


def card(it: dict, show_rank: bool = True) -> str:
    drop = it["drop_pct"]
    off_yen = it.get("off", 0)
    badges = []
    if drop:
        badges.append(f'<span class="badge d">−{drop}%</span>')
    if it["is_low"]:
        badges.append('<span class="badge dl">30日最安更新</span>')
    if it["rank_up"] >= 3:
        badges.append(f'<span class="badge s">▲{it["rank_up"]}位</span>')
    if it["is_new"]:
        badges.append('<span class="badge s nb">NEW</span>')
    img = (f'<img src="{escape(it["image"])}" alt="" loading="lazy" decoding="async" width="300" height="300">'
           if it["image"] else '<span class="noimg"></span>')
    rk = f'<span class="rk">{it["rank"]}</span>' if show_rank else ""
    was = f'<span class="was">平常 <s>{yen(it["was"])}</s></span>' if drop else ""
    save = f'<span class="save">−{yen(off_yen)}</span>' if drop else ""
    review = (f'<a class="rvl" href="{escape(mall_url(it["url"]))}" target="_blank" rel="sponsored nofollow noopener" '
              f'aria-label="{escape(CTX["source"]["mall"])}でレビューを読む（平均{it["review_avg"]:g}、{it["review_count"]:,}件）" '
              f'title="{escape(CTX["source"]["mall"])}でレビューを読む">{stars(it["review_avg"], it["review_count"])}</a>'
              if it.get("review_count") else "")
    label, _, kind = verdict(it)
    amz = amazon_url(it)
    mall = CTX["source"]["mall"].replace("ショッピング", "")
    ext = ' target="_blank" rel="sponsored nofollow noopener"'
    # カード全体のタップ先：推移ページがあればそこ、なければ商品ページ（外部）
    main_href, main_attr = (it["page"], "") if it.get("page") else (mall_url(it["url"]), ext)
    links = []
    if amz:
        links.append(f'<a class="lk" href="{escape(amz)}"{ext} aria-label="Amazonで探す" title="Amazonで探す">Amazon<span class="lt">で探す</span>{ICON["out"]}</a>')
    rkt = rakuten_url(it)
    if rkt:
        links.append(f'<a class="lk" href="{escape(rkt)}"{ext} aria-label="楽天で探す" title="楽天で探す">楽天<span class="lt">で探す</span>{ICON["out"]}</a>')
    if not links and it.get("page"):
        links.append(f'<a class="lk" href="{escape(mall_url(it["url"]))}"{ext} aria-label="{escape(mall)}で見る" title="{escape(mall)}で見る">{escape(mall)}<span class="lt">で見る</span>{ICON["out"]}</a>')
    lks = f'<span class="lks">{"".join(links)}</span>' if links else ""
    hint = "価格推移" if it.get("page") else f"{mall}で見る"
    prices = it.get("obs") or []
    show_trend = (len(prices) >= 3 and len(set(prices)) > 1) or kind in ("good", "bad")
    trend = (f'<div class="trend"><span class="sl">{len(prices)}日</span>{sparkline(prices)}<span class="vd {kind}">{escape(label)}</span>@@LINKS@@</div>'
             if show_trend else "")
    attrs = (f'data-code="{escape(it["code"])}" data-drop="{drop}" data-off="{off_yen}" data-rank="{it["rank"]}" '
             f'data-up="{it["rank_up"]}" data-price="{it["price"]}" data-rev="{it.get("review_count") or 0}" '
             f'data-g="{escape(it.get("g", ""))}" data-q="{escape((it["name"] + " " + it["shop"]).lower())}"')
    fav = (f'<button class="fav" type="button" aria-pressed="false" aria-label="お気に入りに追加" '
           f'data-code="{escape(it["code"])}" data-name="{escape(it["name"][:80])}" data-img="{escape(it["image"])}" '
           f'data-url="{escape(mall_url(it["url"]))}" data-page="{escape(it.get("page") or "")}" data-price="{it["price"]}">'
           f'{STAR}</button>')
    srcb = ("" if "件の出品から最安" in it["shop"] else f'<span class="src">{escape(CTX["source"]["mall"].replace("ショッピング", ""))}</span>')
    return (
        f'<article class="card" {attrs}>'
        f'<div class="media"><a class="ml" href="{escape(main_href)}"{main_attr} tabindex="-1" aria-hidden="true">{img}</a>{rk}</div>'
        f'<div class="body">{fav}'
        f'<h3 class="title"><a href="{escape(main_href)}"{main_attr}>{escape(it["name"])}</a></h3>'
        f'<div class="figs"><span class="price">{num_yen(it["price"])}</span>'
        f'{"<span class=badges>" + "".join(badges) + "</span>" if badges else ""}'
        f'{"" if trend or not links else "<span class=figl>" + lks + "</span>"}</div>{"<div class=wr>" + was + save + "</div>" if was else ""}'
        + (f'<div class="meta"><span class="shop">{srcb}{review}<span class="sn">{escape(it["shop"])}</span></span></div>{trend.replace("@@LINKS@@", lks)}'
           if trend else f'<div class="meta"><span class="shop">{srcb}{review}<span class="sn">{escape(it["shop"])}</span></span>{lks}</div>') +
        f'</div></article>'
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
    var cw=c.clientWidth,tw=tip.offsetWidth,px=x/w*cw;
    tip.style.left=Math.min(cw-tw/2-6,Math.max(tw/2+6,px))+'px';
    cross.setAttribute('x1',x);cross.setAttribute('x2',x);cross.style.display='';});});
  c.addEventListener('pointerleave',function(){tip.hidden=true;cross.style.display='none';});
});
</script>"""


def md(d: str) -> str:
    return f"{int(d[5:7])}/{int(d[8:10])}"


def reading(obs: list[tuple[str, int]]) -> list[str]:
    """観測記録から決まった計算で出す読み取り（AIは使わない）。3日以上の記録があるときだけ。"""
    if len(obs) < 3:
        return []
    prices = [p for _, p in obs]
    n, cur, lo, hi = len(prices), prices[-1], min(prices), max(prices)
    out = []
    if lo == hi:
        out.append(f"観測した{n}日間、価格は{yen(cur)}のまま変わっていません。")
        return out
    if cur == lo:
        out.append(f"今の{yen(cur)}は、観測した{n}日間で最も安い価格です（最高値より{yen(hi - cur)}安い）。")
    elif cur == hi:
        out.append(f"今の{yen(cur)}は、観測した{n}日間で最も高い価格です（最安より{yen(cur - lo)}高い）。")
    else:
        out.append(f"今の{yen(cur)}は、観測した{n}日間の最安より{yen(cur - lo)}高く、最高値より{yen(hi - cur)}安い位置です。")
    changes = [(obs[i][0], prices[i] - prices[i - 1]) for i in range(1, n) if prices[i] != prices[i - 1]]
    d, diff = changes[-1]
    out.append(f"価格が変わったのは{len(changes)}回で、最後は{md(d)}の"
               + (f"{yen(-diff)}の値下がり" if diff < 0 else f"{yen(diff)}の値上がり") + "でした。")
    out.append(f"最安の{yen(lo)}だった日は、{n}日のうち{prices.count(lo)}日です。")
    prior = prices[:-1][-truedrop.WINDOW_DAYS:]
    normal = round(median(prior))
    if cur < prices[-2] and cur > normal:
        out.append(f"前回より{yen(prices[-2] - cur)}下がりましたが、それまでの中央値（{yen(normal)}）より高いため、"
                   "当サイトでは値下げとみなしていません（値上げのあとの値下げの可能性）。")
    return out


def item_page_body(h: dict, today: str, names: dict[str, str], it_today: dict | None, related: list[dict]) -> str:
    it = h["info"]
    is_watch = it["code"].startswith("jan_")  # 定番品（全店の最安値）
    obs = [(d, o["price"]) for d, o in h["obs"].items()]
    prices = [p for _, p in obs]
    current = h["last_date"] == today
    img = (f'<img src="{escape(it["image"])}" alt="{escape(it["name"][:60])}" width="300" height="300">'
           if it["image"] else '<span class="noimg"></span>')
    row = dict(it_today or it, obs=prices)
    label, expl, kind = verdict(row)
    row_has_verdict = bool(kind) or bool((it_today or {}).get("normal"))
    drop = it_today["drop_pct"] if current and it_today else 0
    was = f'<span class="was">平常 <s>{yen(it_today["was"])}</s></span>' if drop else ""
    save = f'<span class="save">−{yen(it_today["off"])}（−{drop}%）</span>' if drop else ""
    ext_it = dict(it, jan=(it_today or {}).get("jan") or it.get("jan", ""))
    ext = ""
    normal = (it_today or {}).get("normal")
    stats = [
        ("平常価格（30日の中央値）", yen(normal) if normal else "記録待ち"),
        ("観測期間内の最安", yen(min(prices))),
        ("観測期間内の最高", yen(max(prices))),
        ("観測日数" if is_watch else "ランクイン日数", f"{len(obs)}日"),
    ]
    if it.get("regular") and current:
        stats.insert(0, ("通常価格（セール中）", yen(it["regular"])))
    revlink = (f'<a class="revlink" href="{escape(mall_url(it["url"]))}" target="_blank" rel="sponsored nofollow noopener">'
               f'{stars(it["review_avg"], it["review_count"])}<span class="rvt">レビューを読む</span>{ICON["out"]}</a>'
               if it.get("review_count") else "")
    amz = amazon_url(ext_it)
    amz = (f'<a class="btn s" href="{escape(amz)}" target="_blank" rel="sponsored nofollow noopener">Amazonで探す</a>'
           if amz else "")
    rkt = rakuten_url(ext_it)
    if rkt:
        amz += f'<a class="btn s" href="{escape(rkt)}" target="_blank" rel="sponsored nofollow noopener">楽天で探す</a>'
    watch_src = (f'<p class="lead src2">いま最安の出品：{escape(it.get("listing", ""))}</p>' if is_watch else "")
    note = "" if current else (
        f'<p class="empty">この商品は現在ランキング圏外です。表示は {h["last_date"]} 時点の情報です。</p>')
    rows = []
    for i in range(len(obs) - 1, -1, -1):
        d, p = obs[i]
        diff = p - obs[i - 1][1] if i else 0
        diff_s = (f'<span class="down">−{-diff:,}円</span>' if diff < 0
                  else f"+{diff:,}円" if diff > 0 else "—")
        ranks = (h["obs"][d].get("shop", "") if is_watch
                 else "、".join(f"{names.get(g, g)} {r}位" for g, r in h["obs"][d]["ranks"].items()))
        rows.append(f'<tr><td class="num">{int(d[5:7])}/{int(d[8:10])}</td><td class="num r">{yen(p)}</td>'
                    f'<td class="num r">{diff_s}</td><td class="ell" title="{escape(ranks)}">{escape(ranks)}</td></tr>')
    fav = f'<button class="btn s ico" type="button" data-favbtn aria-label="お気に入り">{STAR}<span class="vh">お気に入り</span></button>'
    favdata = (f'<button class="fav" hidden type="button" aria-pressed="false" data-code="{escape(it["code"])}" '
               f'data-name="{escape(it["name"][:80])}" data-img="{escape(it["image"])}" data-url="{escape(mall_url(it["url"]))}" '
               f'data-page="{item_filename(it["code"])}" data-price="{prices[-1]}"></button>')
    gid = "" if is_watch else (it_today or {}).get("g") or next(iter(h["obs"][obs[-1][0]]["ranks"]), "")
    crumb = ('<p class="crumb"><a href="index.html">トップ</a> › <a href="index.html#watch">定番品の最安値</a> › 価格推移</p>'
             if is_watch else "") or (f'<p class="crumb"><a href="index.html">トップ</a> › '
             f'<a href="genre-{escape(gid)}.html">{escape(names.get(gid, gid))}</a> › 価格推移</p>' if gid else "")
    rel = ""
    if related and is_watch:
        rel = (f'<h2 class="sec">ほかの定番品</h2><p class="lead">新品の最安値を毎朝チェックしています</p>'
               f'<div class="grid">{"".join(card(r, False) for r in related)}</div>')
    elif related:
        rel = (f'<h2 class="sec">同じジャンルの値下げ・人気商品</h2><p class="lead">{escape(names.get(gid, gid))}</p>'
               f'<div class="grid">{"".join(card(r, False) for r in related)}</div>')
    same = len(obs) >= 2 and min(prices) == max(prices)
    same_txt = (f'{int(obs[0][0][5:7])}/{int(obs[0][0][8:10])}〜{int(obs[-1][0][5:7])}/{int(obs[-1][0][8:10])}'
                f' ずっと<b>{yen(prices[-1])}</b>（{len(obs)}日）') if same else ""
    merged = same and row_has_verdict
    return (
        f'{crumb}<div class="item"><div class="media">{img}</div><div>'
        f'<h1>{escape(it["name"])}</h1>'
        f'<div class="bigprice"><span class="price">{num_yen(prices[-1])}</span>{was}{save}</div>'
        f'<p class="shop">{escape(it["shop"])}</p>{watch_src}'
        f'<div class="btns"><a class="btn p" href="{escape(mall_url(it["url"]))}" target="_blank" rel="sponsored nofollow noopener">'
        f'{CTX["source"]["mall"]}で最新価格を見る</a>{amz}{fav}'
        f'<button class="btn s ico" type="button" data-share aria-label="共有">{ICON["share"]}</button>{favdata}</div>'
        f'{"<p class=adn>楽天へのボタンは紹介リンク（広告）です。楽天市場の価格は当サイトでは表示していません。</p>" if amz else ""}{revlink}{note}'
        + (f'<div class="verdict {kind}"><b>{escape(label)}'
           + (f'<span class="dots" role="img" aria-label="{min(len(obs), truedrop.MIN_DAYS)}/{truedrop.MIN_DAYS}日">'
              + "".join(f'<i{" class=on" if k < len(obs) else ""}></i>' for k in range(truedrop.MIN_DAYS))
              + f'<span>{min(len(obs), truedrop.MIN_DAYS)}/{truedrop.MIN_DAYS}日</span></span>'
              if "判定待ち" in label else "")
           + f'</b>{escape(expl)}' + (f'<span class="vsame">{same_txt}</span>' if merged else "") + '</div>'
           if row_has_verdict else "")
        + (f'<div class="stats">{"".join(f"<div class=stat><b>{v}</b><span>{escape(k)}</span></div>" for k, v in stats)}</div>'
           if len(obs) >= 2 and min(prices) != max(prices) else
           ("" if row_has_verdict else f'<p class="wait day1"><b>観測{len(obs)}日・価格の変動なし</b> この間ずっと{yen(prices[-1])}でした。</p>')
           if len(obs) >= 2 else
           f'<p class="wait day1"><b>観測{len(obs)}日目</b> 平常価格・最安・最高は、2日目から表示します。</p>') +
        f'{ext}</div></div>'
        + (f'<h2 class="sec">記録から分かること</h2><ul class="read">{"".join(f"<li>{escape(t)}</li>" for t in reading(obs))}</ul>'
           if reading(obs) else "")
        + ((f'<h2 class="sec">価格の推移</h2><p class="lead">'
            + ("Yahoo!ショッピング全体での、新品・在庫ありの最安値（毎朝1回）。訳あり・保証開始済み・中古などは除いています。"
               if is_watch else "ランキング入りした日に観測した価格（1日1回）。圏外の日は観測していません。") + '</p>'
            + price_chart(obs)) if len(obs) >= 3 and min(prices) != max(prices) else "") +
        ("" if merged else f'<h2 class="sec">観測記録</h2>{"<p class=lead>新しい順</p>" if len(obs) >= 2 and min(prices) != max(prices) else ""}'
        + (f'<p class="same">{same_txt}</p>' if same else
        f'<div class="tbl"><table><thead><tr><th>日付</th><th class="r">価格</th><th class="r">前回比</th><th>{"最安のお店" if is_watch else "順位"}</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>')) + f'{rel}{CHART_JS}{FAVBTN_JS}'
    )


FAVBTN_JS = """<script>
(function(){var b=document.querySelector('[data-favbtn]'),f=document.querySelector('.fav[hidden]');if(!b||!f)return;
function s(){var on=f.getAttribute('aria-pressed')==='true';b.querySelector('span').textContent=on?'お気に入り済み':'お気に入り';
var p=b.querySelector('path');if(p)p.style.fill=on?'currentColor':'none';}
b.addEventListener('click',function(e){e.preventDefault();f.click();setTimeout(s,0);});setTimeout(s,0);})();
</script>"""


def grid(items: list[dict], show_rank: bool, empty: str) -> str:
    if not items:
        return f'<p class="empty">{escape(empty)}</p>'
    return (f'<div class="grid" data-sortable>{"".join(card(i, show_rank) for i in items)}</div>'
            f'<p class="empty none" hidden>条件に合う商品がありません。</p>')


def section(title: str, lead: str, items: list[dict], empty: str, show_rank: bool = True,
            sid: str = "", kind: str = "", icon: str = "", limit: int = 0) -> str:
    clip = limit and len(items) > limit
    attrs = (f' id="{sid}"' if sid else "") + (' class="clip"' if clip else "")
    more = (f'<button class="more" type="button" data-more>すべて表示<span class="num">{len(items)}件</span>'
            f'{ICON["chev"]}</button>' if clip else "")
    ic = f'<span class="ic">{ICON[icon]}</span>' if icon else ""
    return (f'<section{attrs}><div class="sh {kind}"><div class="shr"><h2>{ic}{escape(title)}</h2>'
            f'<span class="n num">{len(items)}件</span></div><p>{escape(lead)}</p></div>'
            f'{grid(items, show_rank, empty)}{more}</section>')


def tools(sorts: list[tuple[str, str]], genres: list[tuple[str, str]] | None = None, drop_toggle: bool = False) -> str:
    opts = "".join(f'<option value="{v}">{escape(t)}</option>' for v, t in sorts)
    g = ""
    if genres:
        g = ('<select name="g" aria-label="ジャンルで絞り込む"><option value="">全ジャンル</option>'
             + "".join(f'<option value="{escape(v)}">{escape(t)}</option>' for v, t in genres) + "</select>")
    d = ('<label class="chk"><input type="checkbox" name="drop">値下げのみ</label>' if drop_toggle else "")
    seg = ('<div class="seg" role="group" aria-label="表示の切り替え">'
           f'<button type="button" data-view="list" aria-pressed="false" aria-label="リスト表示">{ICON["list"]}</button>'
           f'<button type="button" data-view="grid" aria-pressed="false" aria-label="グリッド表示">{ICON["grid"]}</button></div>')
    return (f'<div class="tools" role="search"><input type="search" name="q" placeholder="商品名・ショップで絞り込む" '
            f'aria-label="商品名・ショップで絞り込む" autocomplete="off">'
            f'<select name="sort" aria-label="並べ替え">{opts}</select>{g}{d}{seg}</div>'
            f'<p class="count" aria-live="polite"></p>')


LOGO = ('<svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" '
        'fill="#111827"/><path d="M7 10l7.5 8 4-4L25 21" fill="none" stroke="#34D399" stroke-width="3" '
        'stroke-linecap="round" stroke-linejoin="round"/><path d="M25 15v6h-6" fill="none" stroke="#34D399" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')
FAVICON = ("data:image/svg+xml," + quote(LOGO.replace(' aria-hidden="true"', ' xmlns="http://www.w3.org/2000/svg"')
                                           .replace('width="24" height="24" ', '')))
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700'
         '&family=Noto+Sans+JP:wght@400;500;700&display=swap">')


def stamp(fetched_at: str) -> str:
    """'2026-12-16 06:10' → '12/16 06:10'"""
    try:
        d, t = fetched_at.split(" ")[:2]
        return f"{int(d[5:7])}/{int(d[8:10])} {t}"
    except (ValueError, IndexError):
        return fetched_at


def page(config: dict, snap: dict, path: str, title: str, description: str, body: str, active: str,
         noindex: bool = False, image: str = "") -> str:
    links = ['<a href="{}"{}>値下げ・急上昇</a>'.format("index.html", ' class="on" aria-current="page"' if active == "index" else "")]
    for gid, name in CTX["names"].items():
        if gid in snap["genres"]:
            on = ' class="on" aria-current="page"' if active == gid else ""
            links.append(f'<a href="genre-{gid}.html"{on}>{escape(name)}</a>')
    cur = "値下げ・急上昇" if active == "index" else CTX["names"].get(active, "ジャンルを選ぶ")
    catdd = (f'<details class="catdd"><summary><span class="cdl">ジャンル</span><span class="cdv">{escape(cur)}</span>'
             f'{ICON["chev"]}</summary><nav class="cdlist" aria-label="ジャンル">{"".join(links)}</nav></details>')
    amazon_note = ("<p>Amazonのアソシエイトとして、当サイトは適格販売により収入を得ています。"
                   "「Amazon」のボタンはAmazonの検索結果へのリンクで、同一商品が見つからない場合があります。"
                   "Amazonの価格は当サイトでは取得・表示していません。</p>"
                   if CTX["amazon_tag"] else "")
    if CTX.get("rakuten_id"):
        amazon_note += ("<p>当サイトは楽天アフィリエイトを利用しています。「楽天」のボタンは楽天市場の検索結果へのリンクで、"
                        "同一商品が見つからない場合があります。</p>")
    ads = ""
    if config.get("adsense_client"):
        ads = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
               f'?client={escape(config["adsense_client"])}" crossorigin="anonymous"></script>')
    beacon, beacon_note = "", ""
    if config.get("cf_beacon_token"):
        beacon = ("<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
                  f"data-cf-beacon='{{\"token\": \"{escape(config['cf_beacon_token'])}\"}}'></script>")
        beacon_note = ("<p>アクセス数の把握に Cloudflare Web Analytics を使っています。"
                       "Cookie は使わず、個人を特定する情報は集めていません。</p>")
    sample = '<p class="empty">これはサンプルデータによるテスト表示です。</p>' if snap.get("sample") else ""
    url = f'{config["base_url"].rstrip("/")}/{path}'
    og_img = f'<meta property="og:image" content="{escape(image)}">' if image else ""
    st = escape(stamp(snap["fetched_at"]))
    status = (f'<span class="status" title="データ取得：{escape(snap["fetched_at"])}（日本時間）">'
              f'<i aria-hidden="true"></i>{st} 時点</span>')
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{escape(url)}">{'<meta name="robots" content="noindex,follow">' if noindex else ''}
<meta name="theme-color" content="#FAFAFA" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0B0D10" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website"><meta property="og:site_name" content="{escape(config["site_name"])}">
<meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{escape(url)}">{og_img}<meta name="twitter:card" content="summary">
<link rel="icon" href="{FAVICON}">{FONTS}
<link rel="stylesheet" href="style.css?v={ASSET_V}">{ads}
<script src="app.js?v={ASSET_V}" defer></script>
</head><body>
<header class="top"><div class="wrap">
<div class="bar"><a class="logo" href="index.html">{LOGO}<span>{escape(config["site_name"])}</span></a>
<div class="hdr-meta">{status}<a class="prl" href="#pr" title="当サイトはアフィリエイト広告を利用しています">PR</a><span class="prt">アフィリエイト広告を含みます</span>
<a class="favlink" href="favorites.html" aria-label="お気に入り">{STAR}<span class="num" data-favcount>0</span></a></div></div>
{catdd}<div class="navwrap"><nav class="cats" aria-label="ジャンル">{"".join(links)}</nav><button class="navnext" type="button" aria-label="ほかのジャンルを表示" hidden>{ICON["chev"]}</button></div></div></header>
<main class="wrap">
<p class="substatus">{status}<span>毎朝6時更新 ・ 広告を含みます</span></p>
{sample}{body}</main>
<footer class="wrap">
<div class="fh" id="pr"><span class="prl">PR</span>当サイトはアフィリエイト広告を利用しています</div>
<p>価格・順位は {escape(snap["fetched_at"])}（日本時間）の取得時点のものです。最新の価格・在庫・送料は必ずリンク先でご確認ください。</p>
<p>「値下げ」「最安」は当サイトが毎日1回、同じショップの同じ商品を観測した範囲での比較であり、実際の最安値を保証するものではありません。</p>
<p>{CTX["source"]["disclaimer"]}商品リンクにはアフィリエイトリンクを含みます。</p>
{amazon_note}
{beacon_note}
<p class="flinks"><a href="report.html">直近7日の値下げレポート</a> ・ <a href="method.html">判定の方法と運営について</a></p>
</footer>
<div class="credit wrap">
{CTX["source"]["credit"]}
</div>{beacon}</body></html>
"""


HOWTO = """<details class="howto"><summary>このサイトの見方</summary><ul>
<li>毎朝、通販サイトの人気ランキングに入った商品の価格と順位を記録しています。</li>
<li>緑の「−20%」は、<b>同じショップの同じ商品</b>の過去30日の平常価格（中央値）と比べた値下げ率です。青の「▲30位」は前日からの順位の上昇です。</li>
<li>判定の条件は<a href="method.html">判定の方法</a>に、直近7日の集計は<a href="report.html">値下げレポート</a>にまとめています。</li>
<li>小さな線は、これまでの価格の動きです。「〇日間で最安」なども、記録した日数の範囲での判定です。</li>
<li>☆を押すとお気に入りに入ります（この端末のブラウザだけに保存）。次に開いたとき、値下がりしていればお知らせします。</li>
</ul></details>"""


def report_body(snaps: list[dict], hist: dict, names: dict[str, str], data: dict) -> str:
    """直近7日の集計。各日、前日より下がった商品を「本当の値下げ」「見せかけ」「差が小さい等」に分けて数える。"""
    recent = snaps[-7:]
    rows, best = [], {}
    gcount: dict[str, int] = {}
    for k, sn in enumerate(recent):
        d = sn["date"]
        prov = truedrop.site_days(hist, d) < truedrop.MIN_DAYS
        seen: dict[str, tuple[dict, str]] = {}
        for gid, items in sn["genres"].items():
            for it in items:
                if it["code"] not in seen or seen[it["code"]][1] == "0":
                    seen[it["code"]] = (it, gid)
        down = true = fake = other = 0
        for code, (it, gid) in seen.items():
            obs = (hist["items"].get(code) or {}).get("obs", [])
            prev = [o for o in obs if o["date"] < d]
            if not prev or it["price"] >= prev[-1]["price"]:
                continue
            down += 1
            j = truedrop.judge(obs, d, it["price"], prov)
            if j["drop"]:
                true += 1
                gcount[gid] = gcount.get(gid, 0) + 1
                b = best.get(code)
                if not b or j["pct"] > b["pct"]:
                    best[code] = {"pct": j["pct"], "off": j["off"], "name": it["name"], "price": it["price"],
                                  "normal": j["normal"], "date": d, "gid": gid}
            elif j["normal"] is not None and it["price"] > j["normal"]:
                fake += 1
            else:
                other += 1
        rows.append((d, len(seen), down, true, fake, other, prov))
    tot = [sum(r[i] for r in rows) for i in range(2, 6)]
    prov_any = any(r[6] for r in rows)
    trs = "".join(f'<tr><td class="num">{md(d)}</td><td class="num r">{n:,}</td><td class="num r">{dn}</td>'
                  f'<td class="num r"><b>{t}</b></td><td class="num r">{f}</td><td class="num r">{o}</td></tr>'
                  for d, n, dn, t, f, o, _ in reversed(rows))
    pages = {it["code"]: it.get("page") for rows_ in data.values() for it in rows_}
    top = sorted(best.items(), key=lambda kv: -kv[1]["pct"])[:10]
    tops = "".join(
        f'<tr><td class="ell">' + (f'<a href="{escape(pages[c])}">{escape(b["name"][:60])}</a>' if pages.get(c)
                                   else escape(b["name"][:60]))
        + f'</td><td class="num r">−{b["pct"]}%</td><td class="num r">{yen(b["normal"])}→{yen(b["price"])}</td>'
          f'<td class="num">{md(b["date"])}</td></tr>' for c, b in top)
    gl = "".join(f"<li>{escape(names.get(g, g))}：{n}件</li>"
                 for g, n in sorted(gcount.items(), key=lambda kv: -kv[1]))
    share = f"{tot[1] / tot[0] * 100:.0f}%" if tot[0] else "—"
    return (
        '<div class="hero"><h1>直近7日の値下げレポート</h1>'
        f'<p>{md(recent[0]["date"])}〜{md(recent[-1]["date"])}の{len(recent)}日分。人気ランキングの商品を毎日記録し、'
        '前日より値下がりした商品を、当サイトの基準で分けて数えています。</p></div>'
        '<div class="doc">'
        f'<p>この期間に前日より値下がりした商品は延べ<b>{tot[0]:,}件</b>。そのうち、平常価格（過去30日の中央値）より'
        f'本当に安くなったと判定したのは<b>{tot[1]:,}件（{share}）</b>、値下がりしても平常価格より高かった'
        f'「見せかけの値下げ」の疑いは<b>{tot[2]:,}件</b>でした。</p>'
        + ('<p>記録がまだ7日分たまっていないため、判定は暫定です（3日以上の記録で判定）。</p>' if prov_any else '')
        + '</div><h2 class="sec">日ごとの内訳</h2>'
        '<p class="lead">記録＝その日に記録した商品数、値下がり＝前日より下がった数、本当＝本当の値下げ、見せかけ＝見せかけの疑い</p>'
        '<div class="tbl rtbl"><table><thead><tr><th>日付</th><th class="r">記録</th><th class="r">値下がり</th>'
        '<th class="r">本当</th><th class="r">見せかけ</th><th class="r">その他</th></tr></thead>'
        f'<tbody>{trs}</tbody></table></div>'
        + (f'<h2 class="sec">値下げ率が大きかった商品</h2><div class="tbl rtbl"><table><thead><tr><th>商品</th>'
           f'<th class="r">値下げ率</th><th class="r">平常→その日</th><th>日付</th></tr></thead><tbody>{tops}</tbody></table></div>'
           if tops else '')
        + (f'<h2 class="sec">ジャンル別の件数</h2><ul class="read">{gl}</ul>' if gl else '')
        + '<div class="doc"><p>「見せかけの疑い」は、前日より下がっていても、平常価格より高い商品です。'
          'いったん値上げしてから下げた可能性があります。「差が小さい等」は、平常価格との差が3%未満または100円未満、'
          'または30日の最安を更新していない商品です。条件の詳細は<a href="method.html">判定の方法</a>をご覧ください。</p></div>'
    )


def method_body(config: dict) -> str:
    T = truedrop
    return (
        '<div class="hero"><h1>判定の方法と運営について</h1>'
        '<p>このサイトが「本当の値下げ」を選ぶ条件と、データの出どころをまとめています。</p></div><div class="doc">'
        '<h2>データの集め方</h2><ul>'
        f'<li>毎朝6時ごろ、{escape(CTX["source"]["mall"])}の公式API（Webサービス）で、ジャンル別の人気ランキングと、'
        '一部の定番品の新品最安値を取得しています。</li>'
        '<li>価格は1日1回の記録です。ランキングに入っていない日は記録がありません。</li>'
        f'<li>記録は{config.get("keep_days", 90)}日分まで保存しています。</li></ul>'
        '<h2>「本当の値下げ」の条件</h2><p>次をすべて満たす商品だけを「本日の値下げ」に載せています。</p><ol>'
        f'<li>直近{T.WINDOW_DAYS}日の記録が{T.MIN_DAYS}日分以上ある（サイト全体の記録が{T.MIN_DAYS}日分たまるまでは、'
        f'{T.PROVISIONAL_MIN_DAYS}日分以上で暫定的に判定）。</li>'
        f'<li>今日の価格が、過去{T.WINDOW_DAYS}日（今日を除く）の最安以下、または最安との差が1%以内。</li>'
        f'<li>過去{T.WINDOW_DAYS}日（今日を除く）の価格の中央値を「平常価格」とし、今日の価格が平常価格より'
        f'{T.MIN_PCT:g}%以上、かつ{T.MIN_YEN}円以上安い。</li>'
        '<li>前日より下がっていても、平常価格より高い商品は載せません（値上げしてから下げた「見せかけの値下げ」を除くため）。</li></ol>'
        '<p>判定は決まった計算だけで行い、人の手やAIによる選別はしていません。同じ記録からは、いつも同じ結果になります。</p>'
        '<h2>載せないもの</h2><ul>'
        '<li>楽天市場の価格は取得も表示もしていません。楽天へのボタンは、同じ商品を探すための検索リンクです。</li>'
        '<li>レビューの本文は載せていません（件数と平均の評価だけ）。</li></ul>'
        '<h2>広告について</h2><p>当サイトは、Yahoo!ショッピング・楽天市場のアフィリエイトプログラムに参加しています。'
        'リンク先で商品が購入されると、当サイトに紹介料が入ることがあります。紹介料の有無は、掲載する商品の選び方には影響しません。</p>'
        '<h2>運営について</h2><p>個人が運営している、非公式のサイトです。各通販サイトの運営会社とは関係ありません。'
        '価格・在庫・送料は変わることがあるため、購入の前に必ずリンク先でご確認ください。</p></div>'
    )


def unescape_names(snaps: list[dict]) -> None:
    """API が返す商品名・店名の HTML 実体参照（&amp; など）を文字に戻す。表示のときに改めてエスケープする。"""
    for sn in snaps:
        for items in (sn.get("genres") or {}).values():
            for it in items:
                for k in ("name", "shop", "label"):
                    if isinstance(it.get(k), str):
                        it[k] = unescape(it[k])
        for it in sn.get("items") or []:
            for k in ("name", "shop", "label"):
                if isinstance(it.get(k), str):
                    it[k] = unescape(it[k])


def build_watch(keep: int) -> tuple[list[dict], dict[str, dict]]:
    """定番品：最新の取得分に本当の値下げの判定を付けたカード用の行と、推移ページ用の履歴。"""
    wsnaps = [s for s in watch.load_snapshots() if not s.get("sample")]
    if not wsnaps:
        return [], {}
    unescape_names(wsnaps)
    wsnap = wsnaps[-1]
    whist = history.load(watch.WATCH_HISTORY)
    if not whist or whist.get("updated", "") < wsnap["date"]:
        whist = history.rebuild(wsnaps, watch.SOURCE, keep)
    day = wsnap["date"]
    prov = truedrop.site_days(whist, day) < truedrop.MIN_DAYS
    allh = build_history(wsnaps)
    for s in wsnaps:  # 推移の表に「その日の最安のお店」を出す
        for it in s["genres"][watch.GENRE]:
            allh[it["code"]]["obs"][s["date"]]["shop"] = it["shop"]
    rows = []
    for it in wsnap["genres"][watch.GENRE]:
        obs = (whist["items"].get(it["code"]) or {}).get("obs", [])
        j = truedrop.judge(obs, day, it["price"], prov)
        page_name = f'watch-{it["jan"]}.html'
        row = dict(it, name=it["label"], listing=it["name"], shop=f'{CTX["source"]["mall"]}の{it["offers"]}件の出品から最安',
                   judge=j, normal=j["normal"], was=j["normal"] if j["drop"] else None,
                   drop_pct=j["pct"] if j["drop"] else 0, off=j["off"] if j["drop"] else 0, days=j["days"],
                   is_low=j["new_low"], rank_up=0, is_new=False, review_count=0, g="", page=page_name,
                   obs=[o["price"] for o in allh[it["code"]]["obs"].values()])
        rows.append(row)
        h = allh[it["code"]]
        h["info"] = dict(row)
    pages = {c: h for c, h in allh.items() if h["last_date"] == day}
    return rows, pages


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    snaps = history.load_snapshots()
    if not snaps:
        print("スナップショットがありません。先に fetch.py を実行してください。", file=sys.stderr)
        return 1
    snap = snaps[-1]
    if not snap.get("sample"):  # 本番データにテスト用ダミーを混ぜない
        snaps = [s for s in snaps if not s.get("sample")]
    source = snap.get("source", "rakuten")
    snaps = [s for s in snaps if s.get("source", "rakuten") == source]  # 別モールの履歴とは比較しない
    unescape_names(snaps)
    keep = int(config.get("keep_days", 90))
    hist = history.load()
    if not hist or hist.get("source") != source or hist.get("updated", "") < snap["date"] or snap.get("sample"):
        # PC が履歴を更新していない日でも、スナップショットから同じものを作り直せる
        hist = history.rebuild(snaps, source, keep, None if snap.get("sample") else hist)
    days_logged = truedrop.site_days(hist, snap["date"])
    provisional = days_logged < truedrop.MIN_DAYS
    data = analyze(snaps, hist, provisional)
    names = {g["id"]: g["name"] for g in config["genres"][source]}
    names.update(snap.get("genre_names") or {})  # APIが返した正式なカテゴリ名を優先
    CTX.update(amazon_tag=config.get("amazon_tag", ""), vc_referral=config.get("vc_referral", ""), rakuten_id=config.get("rakuten_id", ""), source=SOURCES[source], names=names)

    all_hist = build_history(snaps)
    # 2日以上観測できた商品だけ価格推移ページを作る（1日分だけの薄いページを出さない）
    pages_hist = {c: h for c, h in all_hist.items() if len(h["obs"]) >= 2}
    first_g: dict[str, str] = {}
    for gid, rows in data.items():
        for it in rows:
            it["page"] = item_filename(it["code"]) if it["code"] in pages_hist else None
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
    drops = sorted((i for i in unique.values() if i["drop_pct"]),
                   key=lambda i: (-i["drop_pct"], i["rank"]))[:60]
    movers = sorted((i for i in unique.values() if i["rank_up"] >= 5),
                    key=lambda i: -i["rank_up"])[:40]
    newcomers = sorted((i for i in unique.values() if i["is_new"]), key=lambda i: i["rank"])[:40]

    wrows, whist_pages = build_watch(keep)
    drops = sorted(drops + [w for w in wrows if w["drop_pct"]], key=lambda i: (-i["drop_pct"], i["rank"]))[:60]

    first_day = len(snaps) == 1
    wait = "比較には2日分以上のデータが必要です。明日以降に表示されます。" if first_day else None
    used_g = sorted({i["g"] for i in drops + movers + newcomers if i["g"]}, key=lambda g: list(names).index(g)
                    if g in names else 999)
    max_drop = max((i["drop_pct"] for i in drops), default=0)
    kpis = (f'<div class="kpis">'
            f'<a class="kpi main" href="#drops"><span>本日の値下げ</span><b class="d num">{len(drops)}<small>件</small></b></a>'
            f'<a class="kpi" href="#drops"><span>最大</span><b class="num">{f"−{max_drop}%" if max_drop else "—"}</b></a>'
            f'<a class="kpi" href="#watch"><span>定番品</span><b class="num">{len(wrows)}<small>品</small></b></a>'
            f'<div class="kpi"><span>毎朝チェック</span><b class="num">{len(unique) + len(wrows):,}<small>品</small></b></div></div>')
    notice = f'<a class="notice" href="favorites.html" data-favnotice hidden>{ICON["bell"]}<span></span></a>'
    mode_note = ""
    if provisional:
        mode_note = f'（暫定判定・あと{truedrop.MIN_DAYS - days_logged}日）'
    body = "".join([
        f'<div class="lead-grid{" few" if 0 < len(drops) <= 2 else ""}"><div class="lead-l">'
        f'<div class="hero"><p class="eyebrow">{escape(CTX["source"]["mall"])} ・ 毎朝6時に更新</p>'
        f'<h1>本当に安くなった商品だけを、毎朝。</h1>'
        f'<p>人気ランキングと定番品の価格を毎日記録し、<b>過去30日の平常価格より安くなった商品だけ</b>を選んでいます。'
        f'値上げしてから下げた「見せかけの値下げ」は載せません。</p>'
        f'<p class="hs">過去30日の平常価格より本当に安い商品だけ。見せかけの値下げは載せません。</p></div>',
        kpis, notice, '</div><div class="lead-r">',
        section("本日の値下げ", "平常価格（30日の中央値）より3%以上安く、30日の最安を更新" + mode_note,
                drops, wait or ("記録を集めています。本当の値下げと言える商品は、まだ見つかっていません。" if provisional
                                else "本日は、条件を満たす値下げはありませんでした。"), show_rank=False,
                sid="drops", kind="d", icon="drop"),
        '</div></div>',
        (section("定番品の最安値", "Apple製品やゲーム機など、ランキングに入らない定番品の、Yahoo!ショッピング全体での新品の最安値",
                 wrows, "", show_rank=False, sid="watch", icon="grid") if wrows else ""),
        '<h2 class="findh">ランキングから探す</h2>',
        tools([("i", "おすすめ順"), ("drop", "値下げ率が大きい順"), ("off", "値下げ額が大きい順"),
               ("rank", "順位順"), ("cheap", "価格が安い順"), ("rev", "レビュー件数が多い順")],
              [(g, names.get(g, g)) for g in used_g]),
        section("順位が急上昇", "前日から5位以上ランクアップした商品",
                movers, wait or "本日は急上昇した商品がありません。", show_rank=False,
                sid="movers", kind="s", icon="surge", limit=6),
        section("新着ランクイン", "前日は圏外で、本日ランキングに入った商品",
                newcomers, wait or "本日の新着ランクインはありません。", show_rank=False, sid="new", icon="new", limit=6),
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
                f'<p>{escape(snap["date"])} 時点 ・ 本日の値下げ {ndrop}件'
                f'{"（暫定判定）" if any(i["drop_pct"] and i["judge"].get("provisional") for i in rows) else ""}'
                f' ・ ☆でお気に入りに入れると、値下がりをお知らせします</p></div>'
                + tools([("rank", "順位順"), ("drop", "値下げ率が大きい順"), ("off", "値下げ額が大きい順"),
                         ("cheap", "価格が安い順"), ("exp", "価格が高い順"), ("rev", "レビュー件数が多い順")],
                        drop_toggle=True)
                + '<div class="gl">' + grid(rows, True, "データがありません。") + '</div>' + HOWTO)
        (SITE / fname).write_text(page(
            config, snap, fname,
            f'{name}の人気ランキングと値下げ情報（{snap["date"]}）｜{config["site_name"]}',
            f'{name}ジャンルの人気ランキングTOP{len(rows)}と、値下げ・順位変動を毎日更新。',
            body, gid, image=next((i["image"] for i in rows if i["image"]), "")), encoding="utf-8")
        pages.append(fname)

    for code, h in pages_hist.items():
        fname = item_filename(code)
        short = h["info"]["name"][:40]
        prices = [o["price"] for o in h["obs"].values()]
        # 検索に出すのは中身のある商品ページだけ（indexable を参照）
        thin = not indexable(prices)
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

    for code, h in whist_pages.items():
        fname = h["info"]["page"]
        prices = [o["price"] for o in h["obs"].values()]
        thin = not indexable(prices)
        today_it = next((w for w in wrows if w["code"] == code), None)
        related = [w for w in wrows if w["code"] != code][:4]
        label = h["info"]["name"]
        (SITE / fname).write_text(page(
            config, snap, fname, f'{label} の最安値の推移｜{config["site_name"]}',
            f'{label} のYahoo!ショッピングでの新品最安値の推移。観測{len(prices)}日間の最安は{yen(min(prices))}。',
            item_page_body(h, h["last_date"], names, today_it, related), "", noindex=thin,
            image=h["info"].get("image", "")), encoding="utf-8")
        if not thin:
            pages.append(fname)

    # 直近7日の値下げレポート（毎日入れ替わる集計。ここにしかない数字）
    (SITE / "report.html").write_text(page(
        config, snap, "report.html", f'直近7日の値下げレポート（{snap["date"]}）｜{config["site_name"]}',
        "人気ランキングの商品を毎日記録し、前日より下がった商品のうち、平常価格より本当に安くなったものと、"
        "見せかけの値下げを数えた直近7日の集計。",
        report_body(snaps, hist, names, data), "", image=hero_img), encoding="utf-8")
    pages.append("report.html")
    (SITE / "method.html").write_text(page(
        config, snap, "method.html", f'判定の方法と運営について｜{config["site_name"]}',
        "「本当の値下げ」の判定条件、データの出どころ、更新の時刻、当サイトの運営について。",
        method_body(config), ""), encoding="utf-8")
    pages.append("method.html")

    # お気に入り（端末のブラウザに保存）。検索には出さない
    (SITE / "favorites.html").write_text(page(
        config, snap, "favorites.html", f'お気に入り｜{config["site_name"]}',
        "お気に入りに入れた商品の、今日の価格と値下がり。",
        '<div class="hero"><h1>お気に入り</h1><p>登録したときの価格と、<span data-updated></span>の朝の価格を比べています。'
        'お気に入りはこの端末のブラウザだけに保存され、当サイトには送られません。</p></div>'
        '<p class="empty" id="favempty" hidden>まだお気に入りがありません。商品カードの☆を押すと、ここに入ります。</p>'
        '<div class="gl"><div class="grid" id="favlist"></div></div>'
        f'<template id="star-tpl">{STAR}</template>', "", noindex=True), encoding="utf-8")
    # お気に入りの値下がり判定用：商品番号 → [今日の価格, 推移ページ]
    (SITE / "items.json").write_text(json.dumps(
        {"date": snap["date"], "items": {c: [i["price"], i.get("page") or ""] for c, i in [*unique.items(), *((w["code"], w) for w in wrows)]}},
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
