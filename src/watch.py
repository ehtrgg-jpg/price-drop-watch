"""定番品（config.json の watchlist）の、Yahoo!ショッピング全体での最安値を毎日記録する。

ランキングには入らない定番品（Apple 製品やゲーム機など）を、JANコードで公式の商品検索APIに問い合わせ、
新品・在庫ありの中で一番安い値段を1日1回記録する。判定は truedrop.py（ランキングと同じ条件）。

  python src/watch.py              取得して data/watch/YYYY-MM-DD.json と data/watch_history.json を更新
  python src/watch.py --rebuild    取得せず、スナップショットから履歴だけ作り直す
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history  # noqa: E402
from fetch import JST, REQUEST_INTERVAL, get_json, load_config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WATCH_DIR = ROOT / "data" / "watch"
WATCH_HISTORY = ROOT / "data" / "watch_history.json"
SOURCE = "yahoo-watch"
GENRE = "watch"
SEARCH_URL = "https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch"

# 「新品」でも、ふつうの新品と比べられない出品は最安値に使わない
EXCLUDE_RE = re.compile(
    r"中古|展示|アウトレット|保証開始|保証サポート開始|訳あり|訳アリ|わけあり|ジャンク|開封済|再生品|整備済|リファビッシュ|"
    r"海外版|並行輸入|バラ売り|片耳|左耳|右耳|ケースのみ|充電ケース単品|箱不良|箱傷|箱潰れ|箱つぶれ|外箱|外装|へこみ|凹み|"
    r"シュリンク破れ|お取り寄せ|取り寄せ|納期未定|予約|福袋|セット|ケース付|付き】|Nランク|Aランク|Bランク"
)
OUTLIER = 0.8  # 候補の中央値の8割より安いものは、別物の混入とみなす


def key(jan: str) -> str:
    return f"jan_{jan}"


def pick_lowest(hits: list[dict], jan: str) -> tuple[dict | None, int]:
    """検索結果から、比べられる新品の最安を選ぶ。(最安の出品, 候補の数)"""
    ok = [h for h in hits
          if str(h.get("janCode") or "") == jan and h.get("inStock", True) and h.get("condition", "new") == "new"
          and int(h.get("price") or 0) > 0 and not EXCLUDE_RE.search(h.get("name") or "")]
    if not ok:
        return None, 0
    med = statistics.median(int(h["price"]) for h in ok)
    ok = [h for h in ok if int(h["price"]) >= med * OUTLIER]
    return min(ok, key=lambda h: int(h["price"])), len(ok)


def fetch_one(jan: str) -> tuple[dict | None, int]:
    params = {"appid": os.environ["YAHOO_APP_ID"], "jan_code": jan, "results": 50,
              "sort": "+price", "condition": "new", "in_stock": "true"}
    vc = os.environ.get("YAHOO_VC_AFFILIATE_URL", "")
    if vc:
        params["affiliate_type"] = "vc"
        params["affiliate_id"] = vc
    body = get_json(SEARCH_URL, params)
    return pick_lowest(body.get("hits") or [], jan)


def to_item(w: dict, h: dict, offers: int, rank: int) -> dict:
    return {
        "rank": rank,
        "code": key(w["jan"]),
        "label": w["label"],
        "name": h.get("name", ""),
        "price": int(h["price"]),
        "url": h.get("url", ""),
        "image": (h.get("image") or {}).get("medium", ""),
        "shop": (h.get("seller") or {}).get("name", ""),
        "offers": offers,
        "point": int((h.get("point") or {}).get("amount") or 0),
        "jan": w["jan"],
    }


def load_snapshots() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(WATCH_DIR.glob("*.json"))]


def rebuild(keep_days: int) -> dict:
    hist = history.rebuild(load_snapshots(), SOURCE, keep_days)
    history.save(hist, WATCH_HISTORY)
    return hist


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args()
    config = load_config()
    keep = int(config.get("keep_days", 90))
    if not args.rebuild:
        if not os.environ.get("YAHOO_APP_ID"):
            print("YAHOO_APP_ID が設定されていません", file=sys.stderr)
            return 1
        items, failed = [], []
        for i, w in enumerate(config.get("watchlist") or []):
            try:
                h, n = fetch_one(w["jan"])
            except Exception as e:  # 1品の失敗で全体を止めない
                failed.append(f'{w["label"]}: {e}')
                h, n = None, 0
            if h:
                items.append(to_item(w, h, n, len(items) + 1))
            elif not failed or not failed[-1].startswith(w["label"]):
                failed.append(f'{w["label"]}: 比べられる新品の出品なし')
            time.sleep(REQUEST_INTERVAL)
        for f in failed:
            print("warn:", f, file=sys.stderr)
        if not items:
            print("定番品を1件も取得できませんでした", file=sys.stderr)
            return 1
        now = datetime.now(JST)
        snap = {"date": now.date().isoformat(), "fetched_at": now.isoformat(timespec="seconds"),
                "source": SOURCE, "sample": False, "genres": {GENRE: items}}
        WATCH_DIR.mkdir(parents=True, exist_ok=True)
        (WATCH_DIR / f'{snap["date"]}.json').write_text(
            json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f'watch: {len(items)} items, {len(failed)} missing')
    hist = rebuild(keep)
    print(f'watch_history: {len(hist["items"])} items, updated {hist["updated"]}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
