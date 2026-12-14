"""出口の速度の上限と一日の上限。前の試作と同じ動きを、新しい核の上に作り直したもの。

- 1件(1人分の引き出し、または1回の照合)ごとに、固定の時間(既定0.2秒)だけ、出口の仮想時計が進む。直列。
- 一日の上限に達したら、拒否はせず、翌日の0時まで時計を進めて待たせる。
- 時刻は出口の時計だけが持つ。呼び出し側は、時刻を渡せない。核の「今」は、出口の時計から決まる。
- 空の結果も、拒否された照合も、1件として数える(速さを探る手段にさせない)。
- 時計を進められるのは、引き出しと、sync(信頼できる時計から進める)だけ。巻き戻しは無視する。

記録: audit_path を渡すと、全ての引き出し・照合を、1件1行で記録する(audit.py)。
記録に入れるのは、時刻(出口の時計)・種類(PULL/FIND)・用途・誰が(呼び出し側が名乗る名前)・返ったアイテムの数・成否だけ。
ペルソナ ID も、個人の値も入れない。

範囲外: 実時間での待ち、信頼できる時計の実装そのもの、おかしな動きの自動検知。
"""
from . import audit


class ExitRate:
    def __init__(self, persona, start, per_record_sec=0.2, daily_cap=None, audit_path=None,
                 bytes_per_sec=None):
        self.p = persona
        self.start = start          # 出口の時計0秒にあたる、核の側の時刻
        self.per = per_record_sec
        self.cap = daily_cap
        self.clock = 0.0
        self.day = 0
        self.used_today = 0
        self.audit_path = audit_path
        self.bps = bytes_per_sec    # 大きなデータの重さに応じて足す時間。None なら足さない
        self.prev = audit.last_hash(audit_path) if audit_path else audit.ZERO

    def _log(self, ev):
        if self.audit_path:
            self.prev = audit.append(self.audit_path, self.prev, ev)

    @property
    def now(self):
        return self.start + self.clock

    def _now_arg(self):
        """核へ渡す時刻。核に時計がつながっていれば None(時刻は時計から決まる)。つながっていなければ、出口の時計。"""
        return None if self.p.n.clock is not None else self.now

    def _charge(self):
        if self.cap is not None and self.used_today >= self.cap:
            self.day += 1
            self.clock = max(self.clock, self.day * 86400.0)  # 翌日まで待たせる
            self.used_today = 0
        self.clock += self.per
        self.used_today += 1
        if int(self.clock // 86400) > self.day:
            self.day = int(self.clock // 86400)
            self.used_today = 1
        return self.clock

    def _charge_bytes(self, res):
        """返ってきた大きなデータの重さに応じて、時計を進める。"""
        if not self.bps:
            return self.clock
        nbytes = sum(len(x) for k in self.p.n.blob_kinds for x in res.get(k, []))
        self.clock += nbytes / self.bps
        d = int(self.clock // 86400)
        if d > self.day:
            self.day, self.used_today = d, 1
        return self.clock

    def sync(self, to_clock=None):
        """信頼できる時計から、時計を進める。巻き戻しは無視する。
        to_clock を省くと、核につないだ時計の今(start からの経過)まで進める。"""
        if to_clock is None:
            if self.p.n.clock is None:
                raise ValueError("進める先を渡すか、核に時計をつなぐ")
            to_clock = self.p.n.clock.read() - self.start
        if to_clock > self.clock:
            self.clock = float(to_clock)
            d = int(self.clock // 86400)
            if d > self.day:
                self.day, self.used_today = d, 0
        return self.clock

    def pull(self, handle, purpose, who=None):
        ready_at = self._charge()
        res = self.p.pull(handle, purpose, self._now_arg())
        ready_at = self._charge_bytes(res)
        self._log({"t": round(self.clock, 3), "op": "PULL", "purpose": purpose, "who": who,
                   "n": sum(len(v) for v in res.values()), "ok": True})
        return res, ready_at

    def find(self, kind, value, purpose, who=None):
        ready_at = self._charge()
        try:
            res = self.p.find(kind, value, purpose, self._now_arg())
        except PermissionError:
            self._log({"t": round(self.clock, 3), "op": "FIND", "purpose": purpose, "who": who,
                       "n": 0, "ok": False})
            raise
        self._log({"t": round(self.clock, 3), "op": "FIND", "purpose": purpose, "who": who,
                   "n": len(res), "ok": True})
        return res, ready_at
