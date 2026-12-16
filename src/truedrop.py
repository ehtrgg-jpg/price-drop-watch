"""「本当の値下げ」の判定。見せかけの割引（いったん値上げしてから下げる二重価格）を除く。

判定は決定論的（同じ履歴なら必ず同じ結果）。AIは使わない。

条件（すべて満たしたものだけを「本日の値下げ」に載せる）
1. 観測期間：その商品の、直近30日の観測が MIN_DAYS 日（7日）以上ある。
   サイト全体でまだ7日分の記録がない間は「暫定モード」とし、PROVISIONAL_MIN_DAYS 日（3日）以上で判定する。
2. 直近最安の更新：今日の価格が、過去30日（今日を除く）の最安以下、または最安との差が1%以内。
3. 平常価格からの値下げ：過去30日（今日を除く）の価格の中央値を「平常価格」とし、
   今日の価格が平常価格より3%以上、かつ100円以上安い。
4. 吊り上げの除外：今日の価格が平常価格より高ければ、前日より下がっていても載せない（3で自動的に除かれる）。
"""
from __future__ import annotations

from datetime import date as Date, timedelta
from statistics import median

WINDOW_DAYS = 30
MIN_DAYS = 7
PROVISIONAL_MIN_DAYS = 3
MIN_PCT = 3.0
MIN_YEN = 100
LOW_TOLERANCE = 0.01


def window(obs: list[dict], today: str, days: int = WINDOW_DAYS) -> list[dict]:
    """今日を含む直近 days 日の観測（日付順）。"""
    start = (Date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()
    return [o for o in obs if start <= o["date"] <= today]


def site_days(hist: dict, today: str) -> int:
    """直近30日のうち、サイト全体で記録がある日数。"""
    days = {o["date"] for rec in hist["items"].values() for o in window(rec["obs"], today)}
    return len(days)


def judge(obs: list[dict], today: str, price: int, provisional: bool) -> dict:
    """1商品の判定結果。

    返す値:
      days      直近30日の観測日数（今日を含む）
      normal    平常価格（過去30日・今日を除く・中央値）。過去の記録がなければ None
      low       過去30日（今日を除く）の最安。なければ None
      drop      True なら「本当の値下げ」
      pct, off  平常価格からの値下げ率（%・整数）と値下げ額（円）。drop のときだけ 0 以外
      new_low   30日最安を更新した（観測が MIN_DAYS 日以上あり、過去30日の最安より安い）
      provisional  暫定モードで判定した
      reason    載せない理由（テストと確認用）
    """
    w = window(obs, today)
    prior = [o["price"] for o in w if o["date"] < today]
    days = len({o["date"] for o in w} | {today})
    res = {"days": days, "normal": None, "low": None, "drop": False, "pct": 0, "off": 0,
           "new_low": False, "provisional": provisional, "reason": ""}
    if not prior:
        res["reason"] = "過去の記録なし"
        return res
    normal = median(prior)
    low = min(prior)
    res["normal"], res["low"] = round(normal), low
    res["new_low"] = days >= MIN_DAYS and price < low
    need = PROVISIONAL_MIN_DAYS if provisional else MIN_DAYS
    if days < need:
        res["reason"] = f"観測{days}日（{need}日未満）"
        return res
    if price > normal:
        res["reason"] = "平常価格より高い（吊り上げの可能性）"
        return res
    if price > low * (1 + LOW_TOLERANCE):
        res["reason"] = "30日最安を更新していない"
        return res
    off = normal - price
    pct = off / normal * 100 if normal else 0
    if pct < MIN_PCT or off < MIN_YEN:
        res["reason"] = f"平常価格との差が小さい（{pct:.1f}%・{off:.0f}円）"
        return res
    res.update(drop=True, pct=round(pct), off=round(off))
    return res
