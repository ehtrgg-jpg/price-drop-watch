"""本当の値下げの判定と、履歴の保存のテスト（標準ライブラリだけ）。

実行: python -m unittest discover -s tests
"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import build  # noqa: E402
import history  # noqa: E402
import truedrop  # noqa: E402

TODAY = "2026-12-31"


def series(prices: list[int], today: str = TODAY) -> list[dict]:
    """最後の値が今日になる、毎日の観測。"""
    d0 = date.fromisoformat(today) - timedelta(days=len(prices) - 1)
    return [{"date": (d0 + timedelta(days=i)).isoformat(), "price": p, "rank": 1} for i, p in enumerate(prices)]


def judge(prices: list[int], provisional: bool = False) -> dict:
    return truedrop.judge(series(prices), TODAY, prices[-1], provisional)


class TrueDrop(unittest.TestCase):
    def test_real_drop_is_listed(self):
        j = judge([1000] * 10 + [900])
        self.assertTrue(j["drop"])
        self.assertEqual(j["normal"], 1000)
        self.assertEqual((j["pct"], j["off"]), (10, 100))
        self.assertTrue(j["new_low"])

    def test_pump_then_drop_is_excluded(self):
        # 1000円で売っていたのを2日だけ1500円に上げ、1200円に「値下げ」：平常より高いので載せない
        j = judge([1000] * 10 + [1500, 1500, 1200])
        self.assertFalse(j["drop"])
        self.assertIn("平常価格より高い", j["reason"])

    def test_needs_seven_days(self):
        self.assertFalse(judge([1000] * 5 + [800])["drop"])          # 6日
        self.assertTrue(judge([1000] * 6 + [800])["drop"])           # 7日

    def test_provisional_mode_uses_three_days(self):
        self.assertFalse(judge([1000, 800], provisional=True)["drop"])
        j = judge([1000, 1000, 800], provisional=True)
        self.assertTrue(j["drop"] and j["provisional"])

    def test_must_be_at_30day_low(self):
        # 平常 1000、過去に 850 があったので今日 900 は最安ではない
        self.assertFalse(judge([1000] * 8 + [850] + [1000] * 3 + [900])["drop"])
        # 最安 1800 との差が1%以内（1815）なら可
        self.assertTrue(judge([2000] * 8 + [1800] + [2000] * 3 + [1815])["drop"])

    def test_minimum_3pct_and_100yen(self):
        self.assertFalse(judge([10000] * 10 + [9800])["drop"])       # 2%
        self.assertFalse(judge([2000] * 10 + [1920])["drop"])        # 4% でも 80円
        self.assertTrue(judge([3000] * 10 + [2900])["drop"])         # 3.3%・100円

    def test_median_ignores_short_spike(self):
        # 中央値なので、短い値上げで平常価格が釣り上がらない
        j = judge([1000] * 9 + [3000, 3000] + [950])
        self.assertEqual(j["normal"], 1000)
        self.assertFalse(j["drop"])                                 # 5%・50円

    def test_only_last_30_days_count(self):
        # 31日以上前の安値は見ない
        obs = series([500] + [1000] * 35 + [900])
        j = truedrop.judge(obs, TODAY, 900, False)
        self.assertEqual(j["low"], 1000)
        self.assertTrue(j["drop"])


class History(unittest.TestCase):
    def snap(self, day: str, price: int, code: str = "a1", store: str = "shop") -> dict:
        it = {"code": code, "price": price, "rank": 3, "jan": "4900000000001",
              "url": f"https://store.shopping.yahoo.co.jp/{store}/{code}.html", "shop": store}
        it["code"] = history.item_key(it)
        return {"date": day, "source": "yahoo", "genres": {"0": [it], "1": [dict(it, rank=1)]}}

    def test_keeps_90_days_and_best_rank(self):
        d0 = date(2026, 1, 1)
        snaps = [self.snap((d0 + timedelta(days=i)).isoformat(), 1000 + i) for i in range(100)]
        h = history.rebuild(snaps, "yahoo", 90)
        obs = h["items"]["shop_a1"]["obs"]
        self.assertEqual(len(obs), 90)
        self.assertEqual(obs[0]["date"], (d0 + timedelta(days=10)).isoformat())
        self.assertEqual(obs[-1]["rank"], 1)
        self.assertEqual(h["items"]["shop_a1"]["jan"], "4900000000001")

    def test_same_code_in_two_shops_stays_separate(self):
        h = history.rebuild([self.snap("2026-12-01", 4480, "17", "zet"), self.snap("2026-12-01", 1000, "17", "meisei")],
                            "yahoo", 90)
        self.assertEqual(sorted(h["items"]), ["meisei_17", "zet_17"])

    def test_rebuild_is_idempotent_and_file_round_trips(self):
        snaps = [self.snap("2026-12-01", 1000), self.snap("2026-12-02", 900)]
        h1 = history.rebuild(snaps, "yahoo", 90)
        h2 = history.rebuild(snaps, "yahoo", 90, history.rebuild(snaps, "yahoo", 90))
        self.assertEqual(h1, h2)
        import json
        self.assertEqual(json.loads(history.dumps(h1)), h1)


class Links(unittest.TestCase):
    def test_rakuten_search_link(self):
        old = build.CTX.get("rakuten_id", "")
        try:
            build.CTX["rakuten_id"] = ""
            self.assertEqual(build.rakuten_url({"jan": "4901234567894"}), "")
            build.CTX["rakuten_id"] = "aaaaaaaa.bbbbbbbb.cccccccc.dddddddd"
            u = build.rakuten_url({"jan": "4901234567894"})
            self.assertTrue(u.startswith("https://hb.afl.rakuten.co.jp/hgc/aaaaaaaa.bbbbbbbb.cccccccc.dddddddd/?pc="))
            self.assertIn("search.rakuten.co.jp%2Fsearch%2Fmall%2F4901234567894", u)
        finally:
            build.CTX["rakuten_id"] = old

    def test_yahoo_links_wrapped_only_when_set(self):
        u = "https://store.shopping.yahoo.co.jp/dress/dress-134.html"
        old = build.CTX.get("vc_referral", "")
        try:
            build.CTX["vc_referral"] = ""
            self.assertEqual(build.mall_url(u), u)
            build.CTX["vc_referral"] = "https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=1&pid=2&vc_url="
            w = build.mall_url(u)
            self.assertTrue(w.startswith("https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=1&pid=2&vc_url=https%3A%2F%2Fstore"))
            self.assertEqual(build.mall_url(w), w)  # 二重に包まない
            self.assertEqual(build.mall_url("https://www.amazon.co.jp/s?k=x"), "https://www.amazon.co.jp/s?k=x")
        finally:
            build.CTX["vc_referral"] = old

    def test_amazon_links_stay_off(self):
        """Amazon のリンクは 2026-12-27 にオーナーが外すと決めた。設定に戻ったら公開を止める。"""
        import json, pathlib
        cfg = json.loads((pathlib.Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg.get("amazon_tag", ""), "")

    def test_amazon_search_urls(self):
        old = build.CTX["amazon_tag"]
        build.CTX["amazon_tag"] = "tag-22"
        try:
            it = {"jan": "4967576534277", "name": "x"}
            self.assertEqual(build.amazon_url(it), "https://www.amazon.co.jp/s?k=4967576534277&tag=tag-22")
            noj = {"jan": "", "name": "【今月限定】DRESS チェストハイウェーダー エアボーン 胴付長靴[ブラック] 送料無料"}
            self.assertEqual(build.search_words(noj["name"]), "DRESS チェストハイウェーダー エアボーン 胴付長靴")
            self.assertTrue(build.amazon_url(noj).startswith("https://www.amazon.co.jp/s?k=DRESS%20"))
            self.assertTrue(build.amazon_url(noj).endswith("&tag=tag-22"))
            build.CTX["amazon_tag"] = ""
            self.assertEqual(build.amazon_url(it), "")
        finally:
            build.CTX["amazon_tag"] = old


if __name__ == "__main__":
    unittest.main()


class Seo(unittest.TestCase):
    def test_indexable(self):
        self.assertFalse(build.indexable([100, 90, 80]))            # 7日未満
        self.assertTrue(build.indexable([100] * 6 + [90]))          # 7日・動いた
        self.assertFalse(build.indexable([100] * 13))               # 動かず14日未満
        self.assertTrue(build.indexable([100] * 14))                # 動かず14日

    def test_reading(self):
        self.assertEqual(build.reading([("2026-12-01", 100), ("2026-12-02", 100)]), [])
        r = build.reading([("2026-12-01", 1000), ("2026-12-02", 1200), ("2026-12-03", 1150)])
        self.assertIn("最安より150円高く", r[0])
        self.assertIn("2回", r[1])
        self.assertTrue(any("値下げとみなしていません" in t for t in r))   # 中央値1,100円より高い

