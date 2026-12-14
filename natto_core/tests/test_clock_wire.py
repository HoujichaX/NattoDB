"""時計を核と出口につなぐ(つなぐかどうか、どの時計をつなぐかは、選べる)。

つなぐと: 核の put / pull / widen / find の時刻は、時計(ClockSet)から決まる。呼ぶ側は時刻を渡せない(渡すと ValueError)。
つながなければ: これまで通り、呼ぶ側が時刻を渡す(渡さなければ ValueError)。
出口(ExitRate): 核に時計がつながっていれば、核へ時刻を渡さない。sync() を引数なしで呼ぶと、時計の今まで出口の時計を進める。

基準(走らせる前に固定。結果を見てから変えない):
 C1 つながない核: 時刻を渡さない pull / put / widen / find は ValueError。渡せば、これまで通り動く(他の全テストが通ることも条件)。
 C2 つないだ核: 時刻なしで put / pull / widen / find が動く。時刻を渡す呼び出しは、4つとも ValueError。
    呼ぶたびに、時計の3つの記録に READ が1行ずつ増える(put / pull / widen / find で、咄1回)。
 C3 時間防御: 時計をつないだ核で、付け足し(widen)の1日後は引けず、7日後に引ける。呼ぶ側は時刻を一切渡さない。
 C4 選べる(どの時計をつなぐか): 同じ手順で、system 時計を8日進めて偽る。
    system を選んだ核では、付け足しが即有効になる(既知の限界)。manual を選んだ核では、有効にならない。
    どちらでも、台帳に8日以上の食い違いが載る。選び直し(select)で、同じ核の結果が切り替わる。
 C5 モデルE・100人×44用途: 時計をつないだ核で、全員の全用途の引き出しが、期待と完全に一致する。
 C6 時計の記録と台帳に、ペルソナID・個人の値・用途名・種類名が出ない(全部を動かした後)。
 C7 出口: 時計をつないだ核の上で、ExitRate の pull が期待通りの結果を返し、ready_at は
    (0.2秒 × 件数)の通り(つながない場合と同じ)。出口は核へ時刻を渡さない(渡していれば ValueError になるので、通ること自体が証拠)。
 C8 出口の sync(): 引数なしで、出口の時計が「時計の今 − start」まで進む。時計の今が出口の時計より前なら、動かない(巻き戻さない)。
    時計をつないでいない出口で引数なしの sync() は ValueError。
 C9 検出力: 渡された時刻を優先する核(時計を無視する版)は C2 の「渡すと ValueError」に失敗する。
    時計を読まず固定値を返す核は、C3 に失敗する。
 C10 100人の取り込みと全員×44用途の引き出し(時計つき)が、30秒以内。
"""
import os
import shutil
import tempfile
import time
import unittest

from natto_core import Natto
from natto_core.clocks import ClockSet, SystemClock, TimerClock, ManualClock, build_ledger
from natto_core.exit_rate import ExitRate
from natto_core.models import NEED_E, BLOB_KINDS_E, template_from_need
from natto_core.persona import Persona
import test_blob as B

TEMPLATE = template_from_need(NEED_E)
T0 = 9_000_000.0
DAY = 86400.0


def rd(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Fx(unittest.TestCase):
    cls = Natto

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.sysv, self.tick, self.skew = [T0], [0.0], 0.0
        self.manual = ManualClock(T0)
        self.cs = ClockSet(os.path.join(self.dir, "clk"),
                           {"sys": SystemClock(lambda: self.sysv[0] + self.skew),
                            "timer": TimerClock(lambda: self.tick[0], base=T0), "manual": self.manual}, "sys")
        self.people = B.make_people_e()
        self.open()

    def open(self, clock="cs"):
        self.n = self.cls(os.path.join(self.dir, "natto"), blob_kinds=BLOB_KINDS_E,
                          clock=self.cs if clock == "cs" else None)
        self.p = Persona(self.n, TEMPLATE)

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)

    def adv(self, dt):
        self.sysv[0] += dt
        self.tick[0] += dt
        self.manual.advance(dt)

    def nlines(self):
        def n(c):
            path = os.path.join(self.dir, "clk", c + ".jsonl")
            return len(rd(path).splitlines()) if os.path.exists(path) else 0   # 最初の読みの前は、ファイルが無い
        return [n(c) for c in ("sys", "timer", "manual")]

    def one(self):
        r = next(iter(self.people))
        return r, self.p.register(self.people[r])

    def widen_purpose(self):
        return next(q for q, b in NEED_E.items() if "N1" not in b and q != "P16")


class TestWire(Fx):
    def test_C1_unwired_needs_now(self):
        self.n.close()
        self.open(clock=None)
        r = next(iter(self.people))
        h = self.p.register(self.people[r], T0)
        for f in (lambda: self.p.pull(h, "P03"), lambda: self.p.put("x", self.people[r]),
                  lambda: self.p.widen(h, "N1", self.widen_purpose()), lambda: self.p.find("N1", "a", "P16")):
            with self.assertRaises(ValueError):
                f()
        self.assertTrue(self.p.pull(h, "P03", T0))

    def test_C2_wired(self):
        r = next(iter(self.people))
        a = self.nlines()
        h = self.p.register(self.people[r])
        b = self.nlines()
        self.assertEqual([y - x for x, y in zip(a, b)], [1, 1, 1])
        for f in (lambda: self.p.pull(h, "P03"), lambda: self.p.widen(h, "N1", self.widen_purpose()),
                  lambda: self.p.find("N1", self.people[r]["N1"], "P16")):
            c = self.nlines()
            f()
            self.assertEqual([y - x for x, y in zip(c, self.nlines())], [1, 1, 1])
        for f in (lambda: self.p.put("y", self.people[r], T0), lambda: self.p.pull(h, "P03", T0),
                  lambda: self.p.widen(h, "N1", self.widen_purpose(), T0), lambda: self.p.find("N1", "a", "P16", T0)):
            with self.assertRaises(ValueError):
                f()

    def test_C3_defense_without_passing_time(self):
        r, h = self.one()
        q = self.widen_purpose()
        self.p.widen(h, "N1", q)
        self.adv(DAY)
        self.assertNotIn("N1", self.p.pull(h, q))
        self.adv(6 * DAY + 1)
        self.assertIn("N1", self.p.pull(h, q))

    def test_C4_selectable(self):
        out = {}
        for i, sel in enumerate(("sys", "manual")):
            self.skew = 0.0
            self.n.close()
            self.n = Natto(os.path.join(self.dir, f"natto{i}"), blob_kinds=BLOB_KINDS_E, clock=self.cs)
            self.p = Persona(self.n, TEMPLATE)
            self.cs.select(sel)
            r, h = self.one()
            q = self.widen_purpose()
            self.p.widen(h, "N1", q)
            self.adv(DAY)
            self.skew = 8 * DAY
            out[sel] = "N1" in self.p.pull(h, q)
            self.skew = 0.0
        self.assertTrue(out["sys"])        # 選んだ時計が偽られると、通る(既知の限界)
        self.assertFalse(out["manual"])    # 偽られていない時計を選べば、通らない
        led = build_ledger(self.cs, os.path.join(self.dir, "ledger.json"))
        self.assertTrue(any(m["spread"] >= 8 * DAY - 1 for m in led["mismatches"]))
        # 選び直しで、同じ核の結果が切り替わる
        self.skew = 8 * DAY
        self.cs.select("sys")
        a = self.p.pull(h, q)
        self.cs.select("manual")
        b = self.p.pull(h, q)
        self.assertEqual(("N1" in a, "N1" in b), (True, False))

    def test_C5_C6_everything(self):
        t = time.time()
        h = {r: self.p.register(b) for r, b in self.people.items()}
        t_put = time.time() - t
        t = time.time()
        bad = []
        for r in self.people:
            for q in NEED_E:
                self.adv(0.001)
                want = {k: B.as_list(self.people[r][k]) for k in NEED_E[q] if k in self.people[r]}
                if self.p.pull(h[r], q) != want:
                    bad.append((r, q))
        t_pull = time.time() - t
        self.assertEqual(bad, [])
        print(f"\n  時計つき: 取り込み100人 {t_put:.2f}秒 / 全員×{len(NEED_E)}用途 {t_pull:.2f}秒")
        self.assertLess(t_put + t_pull, 30)
        build_ledger(self.cs, os.path.join(self.dir, "ledger.json"))
        text = rd(os.path.join(self.dir, "ledger.json")) + "".join(
            rd(os.path.join(self.dir, "clk", c + ".jsonl")) for c in ("sys", "timer", "manual"))
        words = list(h.values()) + list(NEED_E) + [x for x in ("N1", "N2", "R3", "K4", "I1", "W4")]
        words += [str(self.people[r]["N1"]) for r in list(self.people)[:20]]
        for w in words:
            self.assertNotIn(w, text, w)


class TestExit(Fx):
    def test_C7_exit(self):
        h = {r: self.p.register(b) for r, b in list(self.people.items())[:20]}
        ex = ExitRate(self.p, T0)
        prev = 0.0
        for r, hh in h.items():
            res, t = ex.pull(hh, "P03", who="u")
            self.assertEqual(res, {k: B.as_list(self.people[r][k]) for k in NEED_E["P03"] if k in self.people[r]})
            self.assertAlmostEqual(t, prev + 0.2, places=6)
            prev = t
        res, ready = ex.find("N1", self.people[next(iter(h))]["N1"], "P16")
        self.assertTrue(res)

    def test_C8_sync(self):
        ex = ExitRate(self.p, T0)
        self.adv(500.0)
        self.assertAlmostEqual(ex.sync(), self.cs.read() - T0, places=6)
        self.assertAlmostEqual(ex.clock, 500.0, places=6)
        self.skew = -300.0      # 選んだ時計が戻っても、出口の時計は戻らない
        ex.sync()
        self.assertAlmostEqual(ex.clock, 500.0, places=6)
        self.n.close()
        self.open(clock=None)
        with self.assertRaises(ValueError):
            ExitRate(self.p, T0).sync()


class IgnoreClock(Natto):
    def _now(self, now):                     # 渡された時刻を優先する
        return now if now is not None else self.clock.read()


class FixedClock(Natto):
    def _now(self, now):                     # 時計を読まず、固定値
        return T0


class TestMutants(Fx):
    def faked_time_rejected(self, h, q):
        try:
            self.p.pull(h, q, T0)
        except ValueError:
            return True
        return False

    def defense_ok(self, h, q):
        self.p.widen(h, "N1", q)
        self.adv(DAY)
        early = "N1" in self.p.pull(h, q)
        self.adv(6 * DAY + 1)
        late = "N1" in self.p.pull(h, q)
        return (not early) and late

    def swap(self, cls):
        self.n.close()
        self.cls = cls
        self.open()

    def test_C9a_real_passes(self):
        r, h = self.one()
        self.assertTrue(self.faked_time_rejected(h, "P03"))
        self.assertTrue(self.defense_ok(h, self.widen_purpose()))

    def test_C9b_prefer_given_time_fails(self):
        self.swap(IgnoreClock)
        r, h = self.one()
        self.assertFalse(self.faked_time_rejected(h, "P03"))

    def test_C9c_fixed_clock_fails(self):
        self.swap(FixedClock)
        r = next(iter(self.people))
        h = self.p.register(self.people[r])
        self.assertFalse(self.defense_ok(h, self.widen_purpose()))


if __name__ == "__main__":
    unittest.main()
