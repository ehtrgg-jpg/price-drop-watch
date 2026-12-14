"""ショッピングモールの公式ランキングAPIから各ジャンルのランキングを取得し、日次スナップショットを保存する。

データ源は config.json の "source"（yahoo / rakuten）で切り替える。

  python src/fetch.py                      本番取得（APIキーの環境変数が必要）
  python src/fetch.py --sample             APIキー無しでダミーデータを生成
  python src/fetch.py --sample --date 2026-11-13
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP_DIR = ROOT / "data" / "snapshots"
JST = timezone(timedelta(hours=9))

YAHOO_URL = "https://shopping.yahooapis.jp/ShoppingWebService/V1/highRatingTrendRanking"
RAKUTEN_LEGACY_URL = "https://app.rakuten.co.jp/services/api/IchibaItem/Ranking/20220601"
RAKUTEN_NEW_URL = "https://openapi.rakuten.co.jp/ichibaranking/api/IchibaItem/Ranking/20220601"
REQUEST_INTERVAL = 1.2  # 秒。両モールともレート制限は1リクエスト/秒
TOP_N = 100  # Yahoo!のAPIは1回で最大100件

REQUIRED_ENV = {"yahoo": "YAHOO_APP_ID", "rakuten": "RAKUTEN_APP_ID"}


def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def get_json(url: str, params: dict, headers: dict | None = None) -> dict:
    req = urllib.request.Request(
        url + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": "ranking-watch/1.0", **(headers or {})},
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            last_error = RuntimeError(f"HTTP {e.code}: {detail}")
            if e.code in (400, 401, 403, 404):
                break  # リトライしても直らない
        except Exception as e:  # ネットワーク断・JSON不正など
            last_error = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(str(last_error))


# ---------- Yahoo!ショッピング（高評価トレンドランキング） ----------

def fetch_yahoo(genre_id: str, config: dict) -> tuple[list[dict], str | None]:
    params = {"appid": os.environ["YAHOO_APP_ID"], "limit": TOP_N}
    if genre_id != "0":
        params["genre_category_id"] = genre_id
    vc = os.environ.get("YAHOO_VC_AFFILIATE_URL", "")
    if vc:  # バリューコマースの referral URL（末尾が &vc_url=）。未設定なら通常リンクが返る
        params["affiliate_type"] = "vc"
        params["affiliate_id"] = vc
    body = get_json(YAHOO_URL, params)
    root = body.get("high_rating_trend_ranking", body)
    data = root.get("ranking_data") or []
    if isinstance(data, dict):
        data = list(data.values()) if all(isinstance(v, dict) for v in data.values()) else [data]
    items = []
    for raw in data:
        info = raw.get("item_information") or {}
        regular = int(info.get("regular_price") or 0)
        bargain = int(info.get("bargain_price") or 0)
        price = bargain if 0 < bargain < regular else regular or bargain
        if not price or not info.get("code"):
            continue
        review = raw.get("review") or {}
        items.append({
            "rank": int(raw.get("rank") or len(items) + 1),
            "code": info["code"],
            "name": info.get("name", ""),
            "price": price,
            "regular": regular if price < regular else None,  # セール中のみ通常価格を持つ
            "url": info.get("url", ""),
            "image": (raw.get("image") or {}).get("medium", ""),
            "shop": (raw.get("seller") or {}).get("name", ""),
            "review_count": int(review.get("count") or 0),
            "review_avg": float(review.get("rate") or 0),
            "jan": str(info.get("jan_code") or ""),
        })
    title = ((root.get("categories") or {}).get("current") or {}).get("title") or {}
    return items[:TOP_N], title.get("short")


# ---------- 楽天市場（管理画面の復旧後に使用。未検証） ----------

def fetch_rakuten(genre_id: str, config: dict) -> tuple[list[dict], str | None]:
    access_key = os.environ.get("RAKUTEN_ACCESS_KEY", "")
    base = os.environ.get("RAKUTEN_API_URL") or (RAKUTEN_NEW_URL if access_key else RAKUTEN_LEGACY_URL)
    params = {"applicationId": os.environ["RAKUTEN_APP_ID"], "format": "json", "formatVersion": "2"}
    if genre_id != "0":
        params["genreId"] = genre_id
    if os.environ.get("RAKUTEN_AFFILIATE_ID"):
        params["affiliateId"] = os.environ["RAKUTEN_AFFILIATE_ID"]
    if access_key:
        params["accessKey"] = access_key
    scheme, _, host = config["base_url"].split("/", 3)[:3]
    body = get_json(base, params, {
        # 新APIは登録した許可ドメインとの一致を要求する場合がある
        "Origin": f"{scheme}//{host}",
        "Referer": config["base_url"] + "/",
    })
    items = []
    for raw in body.get("Items", []):
        raw = raw.get("Item", raw)
        images = raw.get("mediumImageUrls") or []
        image = images[0] if images else ""
        if isinstance(image, dict):  # formatVersion=1 の形
            image = image.get("imageUrl", "")
        items.append({
            "rank": int(raw["rank"]),
            "code": raw["itemCode"],
            "name": raw["itemName"],
            "price": int(raw["itemPrice"]),
            "regular": None,
            "url": raw.get("affiliateUrl") or raw["itemUrl"],
            "image": image,
            "shop": raw.get("shopName", ""),
            "review_count": int(raw.get("reviewCount") or 0),
            "review_avg": float(raw.get("reviewAverage") or 0),
            "jan": "",
        })
    return items[:TOP_N], None


FETCHERS = {"yahoo": fetch_yahoo, "rakuten": fetch_rakuten}


def sample_genre(genre_id: str, date: str) -> list[dict]:
    """決定的なダミーデータ。日付が変わると価格と順位が少し動く。"""
    day = datetime.strptime(date, "%Y-%m-%d").toordinal()
    pool = []
    for n in range(45):
        base_rng = random.Random(f"{genre_id}-{n}")
        base_price = base_rng.randrange(980, 39800, 10)
        day_rng = random.Random(f"{genre_id}-{n}-{day}")
        factor = day_rng.choice([1, 1, 1, 1, 0.9, 0.8, 0.7, 1.1])
        price = int(base_price * factor) // 10 * 10
        score = base_rng.random() + day_rng.random() * 0.6
        pool.append((score, {
            "code": f"sampleshop{n % 7}_{genre_id}-{n:03d}",
            "name": f"【サンプル】ジャンル{genre_id}の商品 {n:03d} 送料無料",
            "price": price,
            "regular": base_price if price < base_price else None,
            "url": "https://example.com/",
            "image": "",
            "shop": f"サンプルショップ{n % 7}",
            "review_count": base_rng.randrange(0, 5000),
            "review_avg": round(base_rng.uniform(3.2, 4.9), 2),
            "jan": f"49{base_rng.randrange(10**10, 10**11)}" if n % 3 else "",
        }))
    pool.sort(key=lambda p: p[0], reverse=True)
    return [dict(item, rank=i + 1) for i, (_, item) in enumerate(pool[:TOP_N])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="APIを呼ばずダミーデータを生成")
    ap.add_argument("--date", help="YYYY-MM-DD（既定：今日 JST）")
    args = ap.parse_args()

    config = load_config()
    source = config["source"]
    now = datetime.now(JST)
    date = args.date or now.strftime("%Y-%m-%d")

    if not args.sample and not os.environ.get(REQUIRED_ENV[source]):
        print(f"{REQUIRED_ENV[source]} が未設定です。テストは --sample を使ってください。", file=sys.stderr)
        return 2

    genres: dict[str, list[dict]] = {}
    genre_names: dict[str, str] = {}
    for i, g in enumerate(config["genres"][source]):
        try:
            if args.sample:
                items, api_name = sample_genre(g["id"], date), None
            else:
                if i:
                    time.sleep(REQUEST_INTERVAL)
                items, api_name = FETCHERS[source](g["id"], config)
            if api_name and api_name != g["name"] and str(g["id"]) not in ("0", "1"):  # 0/1 は総合（APIは「Shopping」と返す）
                # config のジャンルIDが想定と違うカテゴリを指している。表示名はAPIの値を優先する
                print(f"note {g['id']}: config「{g['name']}」/ API「{api_name}」")
                genre_names[g["id"]] = api_name
            if items:
                genres[g["id"]] = items
            print(f"ok   {g['name']}: {len(items)} items")
        except Exception as e:
            print(f"FAIL {g['name']}: {e}", file=sys.stderr)

    if not genres:
        print("全ジャンルの取得に失敗しました。スナップショットは保存しません。", file=sys.stderr)
        return 1

    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    out = SNAP_DIR / f"{date}.json"
    out.write_text(json.dumps({
        "date": date,
        "fetched_at": now.strftime("%Y-%m-%d %H:%M"),
        "source": source,
        "sample": args.sample,
        "genre_names": genre_names,
        "genres": genres,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"saved {out.relative_to(ROOT)}")

    # 保持期間を過ぎたスナップショットを削除
    keep = int(config.get("keep_days", 30))
    for old in sorted(SNAP_DIR.glob("*.json"))[:-keep]:
        old.unlink()
        print(f"pruned {old.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
