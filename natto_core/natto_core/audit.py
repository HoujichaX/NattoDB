"""記録(監査ログ)。ハッシュを連鎖させた、追記だけのJSON行ファイル。

各行は {"t", ... , "prev", "hash"}。prev は直前の行の hash。hash は、hash を除いた行の内容のSHA-256。
行の書き換え・削除・入れ替えは、連鎖が切れるので見つかる。
末尾の切り捨ては、連鎖だけでは見つからない(最後の hash を別の場所に控えておけば見つかる: head)。
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

ZERO = "0" * 64


def _hash(ev):
    return hashlib.sha256(json.dumps(ev, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def last_hash(path):
    p = Path(path)
    if not p.exists():
        return ZERO
    lines = p.read_text(encoding="utf-8").splitlines()
    return json.loads(lines[-1])["hash"] if lines else ZERO


def append(path, prev, ev):
    """ev に prev を付けて追記し、新しい hash を返す。"""
    ev = {**ev, "prev": prev}
    h = _hash(ev)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({**ev, "hash": h}, ensure_ascii=False) + "\n")
    return h


def verify_audit(path, head=None):
    """連鎖が壊れていないか。head を渡すと、最後の hash が一致するかも確かめる(末尾の切り捨てを見つける)。"""
    prev = ZERO
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        h = rec.pop("hash")
        if rec["prev"] != prev or _hash(rec) != h:
            return False
        prev = h
    return head is None or head == prev


def summarize(path, day_sec=86400):
    """(日, 用途, 誰が) ごとの件数と、返ったアイテムの数。"""
    calls, items = Counter(), Counter()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        key = (int(rec["t"] // day_sec), rec["purpose"], rec["who"])
        calls[key] += 1
        items[key] += rec["n"]
    return calls, items
