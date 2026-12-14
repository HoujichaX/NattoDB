"""時計。システム側が選べる部品。複数を並べて動かし、食い違いは記録する(止めない、直さない)。

- 時計は部品: SystemClock(機械の時刻)、TimerClock(タイマーで経過を数える)、ManualClock(手で進める。テスト用)。
- ClockSet は、複数の時計を並べて同時に読む。返す時刻は、選んだ1つの時計の値。選び直せる。
- 記録は時計ごとに別のファイル(ハッシュの鎖)。各記録には、他の時計の記録の最新ハッシュも入る(預かり合う)。
  1つの記録だけを書き換え・末尾を切ると、他の記録に残った控えと合わなくなる。
- 統一台帳は、普段は作らない。build_ledger を呼んだとき(孤児データの掃除のとき、など)だけ作る。
  台帳に載るのは、時計の値とハッシュだけ。ID も個人の値も、用途名も載らない。誰でも見られる。
  台帳のハッシュは、各時計の記録にも書く(台帳だけを書き換えても、合わなくなる)。

限界: 全部の記録と全部の時計を握られたら破られる。選んだ時計が偽られても、その場では止まらない(記録に残る)。
"""
import hashlib
import json
import os
import time
from pathlib import Path

from . import audit


class Clock:
    def read(self):
        raise NotImplementedError

    def restore(self, last):
        """開き直したとき、記録に残った最後の値から続ける。要らない時計は何もしない。"""


class SystemClock(Clock):
    def __init__(self, source=time.time):
        self.source = source

    def read(self):
        return float(self.source())


class ManualClock(Clock):
    def __init__(self, start=0.0):
        self.t = float(start)

    def advance(self, dt):
        self.t += dt

    def set(self, t):
        self.t = float(t)

    def read(self):
        return self.t


class TimerClock(Clock):
    """タイマー(ticker: 経過を数える関数)で、記録した起点からの経過を数える。戻らない。
    開き直しても、記録に残った最後の値から続く(0には戻らない)。"""

    def __init__(self, ticker=time.monotonic, base=0.0):
        self.ticker = ticker
        self.base = float(base)
        self.t0 = ticker()
        self.last = self.base

    def restore(self, last):
        self.base = float(last)
        self.t0 = self.ticker()
        self.last = self.base

    def read(self):
        self.last = max(self.last, self.base + (self.ticker() - self.t0))
        return self.last


def _lines(path):
    p = Path(path)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


class ClockSet:
    def __init__(self, root, clocks, select, tolerance=1.0):
        if select not in clocks:
            raise KeyError(select)
        os.makedirs(root, exist_ok=True)
        self.clocks = dict(clocks)
        self.sel = select
        self.tol = tolerance
        self.paths = {n: os.path.join(root, f"{n}.jsonl") for n in clocks}
        self.head = {n: audit.last_hash(p) for n, p in self.paths.items()}
        self.round = 0
        for n, p in self.paths.items():
            recs = _lines(p)
            if recs:
                self.clocks[n].restore(recs[-1]["t"])
            rs = [x["r"] for x in recs if x["op"] == "READ"]
            if rs:
                self.round = max(self.round, max(rs) + 1)

    def select(self, name):
        if name not in self.clocks:
            raise KeyError(name)
        self.sel = name

    def _write(self, n, ev):
        ev = {**ev, "peers": {m: h for m, h in self.head.items() if m != n}}
        self.head[n] = audit.append(self.paths[n], self.head[n], ev)

    def read(self):
        """全部の時計を読み、全部の記録に1行ずつ書く。返すのは、選んだ時計の値。"""
        vals = {n: c.read() for n, c in self.clocks.items()}
        r, self.round = self.round, self.round + 1
        for n in self.clocks:
            self._write(n, {"t": vals[n], "op": "READ", "r": r})
        spread = max(vals.values()) - min(vals.values())
        if spread > self.tol:
            for n in self.clocks:
                self._write(n, {"t": vals[n], "op": "MISMATCH", "r": r, "spread": spread})
        return vals[self.sel]


def _body_hash(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def build_ledger(cs, path):
    """統一台帳を作る。各記録を確かめ、預かり合った控えを突き合わせ、時計の食い違いを並べる。"""
    built_at = cs.read()
    recs = {n: _lines(p) for n, p in cs.paths.items()}
    seen = {n: {audit.ZERO} | {x["hash"] for x in rs} for n, rs in recs.items()}
    chain = {n: audit.verify_audit(p) for n, p in cs.paths.items()}
    peers_ok = all(x["peers"][m] in seen[m] for n, rs in recs.items() for x in rs for m in x["peers"])
    rounds = {}
    for n, rs in recs.items():
        for x in rs:
            if x["op"] == "READ":
                rounds.setdefault(x["r"], {})[n] = x["t"]
    mism = [{"r": r, "spread": max(v.values()) - min(v.values())}
            for r, v in sorted(rounds.items())
            if len(v) > 1 and max(v.values()) - min(v.values()) > cs.tol]
    body = {
        "built_at": built_at,
        "clocks": {n: {"events": len(recs[n]), "head": cs.head[n], "chain_ok": chain[n]} for n in recs},
        "peers_ok": peers_ok,
        "rounds": len(rounds),
        "mismatches": mism,
    }
    ledger = {**body, "hash": _body_hash(body)}
    Path(path).write_text(json.dumps(ledger, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    for n in cs.clocks:   # 台帳のハッシュを、各時計の記録にも書く
        cs._write(n, {"t": cs.clocks[n].read(), "op": "LEDGER", "ledger": ledger["hash"]})
    return ledger


def verify_ledger(cs, path):
    """台帳が書き換えられていないか。台帳自身のハッシュと、各記録に残った台帳のハッシュが一致するか。"""
    led = json.loads(Path(path).read_text(encoding="utf-8"))
    h = led.pop("hash")
    if _body_hash(led) != h:
        return False
    return all(any(x["op"] == "LEDGER" and x["ledger"] == h for x in _lines(p)) for p in cs.paths.values())
