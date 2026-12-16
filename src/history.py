"""価格の履歴データベース（data/price_history.json）。

商品ごとに、直近 keep_days 日（既定90日）の {date, price, rank} を持つ。
日々のスナップショット（data/snapshots/*.json）から決定論的に作る。AI・外部APIは使わない。
何度実行しても同じ結果になる（同じ日付の記録は上書き）。

ファイル形式（1商品1行。git の差分が小さくなるようにする）:
{"version":1,"source":"yahoo","updated":"2026-12-16","keep_days":90,"items":{
"<店ID>_<商品番号>":{"jan":"4967576534277","obs":[{"date":"2026-12-15","price":1100,"rank":12}, ...]},
...
}}
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date as Date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP_DIR = ROOT / "data" / "snapshots"
HISTORY_PATH = ROOT / "data" / "price_history.json"

STORE_RE = re.compile(r"store\.shopping\.yahoo\.co\.jp(?:/|%2F)([A-Za-z0-9_-]+)(?:/|%2F)", re.I)


def item_key(it: dict) -> str:
    """商品番号は店ごとにしか一意でない（別の店が同じ番号を使う）。店IDを付けて区別する。"""
    code = str(it["code"])
    m = STORE_RE.search(it.get("url", ""))
    store = m.group(1) if m else it.get("shop", "")
    if not store or code.startswith(store + "_"):
        return code
    return f"{store}_{code}"


def load_snapshots(snap_dir: Path = SNAP_DIR) -> list[dict]:
    snaps = []
    for path in sorted(snap_dir.glob("*.json")):
        try:
            snaps.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            print(f"skip broken snapshot: {path.name}", file=sys.stderr)
    for snap in snaps:
        for items in snap.get("genres", {}).values():
            for it in items:
                it["code"] = item_key(it)
    return snaps


def empty(source: str = "", keep_days: int = 90) -> dict:
    return {"version": 1, "source": source, "updated": "", "keep_days": keep_days, "items": {}}


def add_snapshot(hist: dict, snap: dict) -> None:
    """1日分のスナップショットを履歴に入れる。順位は、その日に入っていたジャンルの中で一番良い順位。"""
    day = snap["date"]
    best: dict[str, dict] = {}
    for items in snap.get("genres", {}).values():
        for it in items:
            b = best.get(it["code"])
            if b is None:
                best[it["code"]] = {"price": int(it["price"]), "rank": int(it["rank"]), "jan": it.get("jan") or ""}
            else:
                b["rank"] = min(b["rank"], int(it["rank"]))
                b["jan"] = b["jan"] or (it.get("jan") or "")
    for code, b in best.items():
        rec = hist["items"].setdefault(code, {"jan": "", "obs": []})
        if b["jan"]:
            rec["jan"] = b["jan"]
        rec["obs"] = [o for o in rec["obs"] if o["date"] != day]
        rec["obs"].append({"date": day, "price": b["price"], "rank": b["rank"]})
        rec["obs"].sort(key=lambda o: o["date"])
    if day > hist.get("updated", ""):
        hist["updated"] = day


def prune(hist: dict, today: str, keep_days: int) -> None:
    """keep_days 日より古い記録を消す。記録がなくなった商品も消す。"""
    cutoff = (Date.fromisoformat(today) - timedelta(days=keep_days - 1)).isoformat()
    for code in list(hist["items"]):
        rec = hist["items"][code]
        rec["obs"] = [o for o in rec["obs"] if o["date"] >= cutoff]
        if not rec["obs"]:
            del hist["items"][code]


def rebuild(snaps: list[dict], source: str, keep_days: int, base: dict | None = None) -> dict:
    """既存の履歴（あれば）にスナップショットを全部入れ直して、古い記録を消す。"""
    hist = base if base and base.get("source") in ("", source) else empty(source, keep_days)
    hist["source"], hist["keep_days"] = source, keep_days
    for snap in snaps:
        if snap.get("sample") or snap.get("source", "rakuten") != source:
            continue
        add_snapshot(hist, snap)
    if hist["updated"]:
        prune(hist, hist["updated"], keep_days)
    return hist


def dumps(hist: dict) -> str:
    head = {k: hist[k] for k in ("version", "source", "updated", "keep_days")}
    lines = [json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"items":{']
    codes = sorted(hist["items"])
    for i, code in enumerate(codes):
        rec = hist["items"][code]
        body = json.dumps({"jan": rec.get("jan", ""), "obs": rec["obs"]}, ensure_ascii=False, separators=(",", ":"))
        lines.append(f'{json.dumps(code, ensure_ascii=False)}:{body}{"," if i < len(codes) - 1 else ""}')
    lines.append("}}")
    return "\n".join(lines) + "\n"


def load(path: Path = HISTORY_PATH) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save(hist: dict, path: Path = HISTORY_PATH) -> None:
    path.write_text(dumps(hist), encoding="utf-8")


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    keep = int(config.get("keep_days", 90))
    snaps = load_snapshots()
    real = [s for s in snaps if not s.get("sample")]
    if not real:
        print("本番のスナップショットがありません。", file=sys.stderr)
        return 1
    source = real[-1].get("source", "rakuten")
    hist = rebuild(real, source, keep, load())
    save(hist)
    n_obs = sum(len(r["obs"]) for r in hist["items"].values())
    print(f"price_history: {len(hist['items'])} items, {n_obs} observations, updated {hist['updated']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
