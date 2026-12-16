import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import watch  # noqa: E402

JAN = "4549995635232"


def hit(price, name="Apple AirPods Pro 3 MFHP4J/A", jan=JAN, **kw):
    return {"price": price, "name": name, "janCode": jan, "inStock": True, "condition": "new", **kw}


class PickLowest(unittest.TestCase):
    def test_cheapest_normal_new(self):
        h, n = watch.pick_lowest([hit(36000), hit(35200), hit(35800)], JAN)
        self.assertEqual((h["price"], n), (35200, 3))

    def test_excludes_non_comparable_listings(self):
        hits = [hit(34810, "「訳あり品-保証開始済」新品 AirPods Pro 3"), hit(12900, "AirPods Pro 3 バラ売り 左耳用"),
                hit(30000, "AirPods Pro 3 箱不良・シュリンク破れ品"), hit(33000, "中古 AirPods Pro 3"),
                hit(35200), hit(35900)]
        h, n = watch.pick_lowest(hits, JAN)
        self.assertEqual((h["price"], n), (35200, 2))

    def test_other_jan_and_used_and_out_of_stock_ignored(self):
        hits = [hit(1000, jan="4550213142784"), hit(30000, condition="used"), hit(31000, inStock=False), hit(35200)]
        self.assertEqual(watch.pick_lowest(hits, JAN)[0]["price"], 35200)

    def test_outlier_far_below_median_is_ignored(self):
        hits = [hit(9800), hit(35200), hit(35500), hit(35800)]
        self.assertEqual(watch.pick_lowest(hits, JAN)[0]["price"], 35200)

    def test_nothing_comparable(self):
        self.assertEqual(watch.pick_lowest([hit(30000, "訳あり AirPods")], JAN), (None, 0))


if __name__ == "__main__":
    unittest.main()
