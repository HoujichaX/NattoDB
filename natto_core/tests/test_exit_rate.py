"""出口の速度の上限と一日の上限(モデルDの100人の上で)。

基準(走らせる前に固定。結果を見てから変えない):
 E1 速度: 上限なしで100件引くと、i番目の ready_at が (i+1)×0.2 秒に一致し、出口の時計は20.0秒になる。用途によらない(直列)。
 E2 空の結果も数える: 存在しない用途、取り消し済みの用途、存在しないIDの引き出しも、1件0.2秒ずつ進める。
    拒否される照合(PermissionError)も、時計は進んでから拒否される。
 E3 一日の上限(上限30、100件): 30件目まで0.2秒刻み(30件目は6.0秒)、31件目は86400.2秒、60件目は86406.0秒、
    61件目は172800.2秒、100件目は259202.0秒。拒否は一度も起きず、全て結果が返る。
 E4 時刻を渡せない: pull と find の引数に now が無い。付け足したアンカーは、待ち時間(7日)を過ぎるまで、
    出口を通しても効かない。syncで待ち時間の後まで進めると効く。syncの巻き戻しは無視される。
 E5 結果は変わらない: 出口を通した結果が、核を直接引いた結果と、100人×4用途(P04,P06,P18,P37)で完全一致。
 E6 抜き出しに要る時間: 100人分を出口で全部引くと、上限なしこ20.0秒、上限30では、
    100件目の ready_at が 3×86400+10×0.2=259202.0秒(4日目)になる。100万人分の見積りは、数式(件数×0.2秒、件数/上限 日)で示す。
 E7 検出力: 速度0の出口、上限なしの出口に、同じ検査をかけると、E1/E3 の検査が失敗する。
"""
import inspect
import shutil
import tempfile
import unittest

from natto_core import Natto, WAIT
from natto_core.exit_rate import ExitRate
from natto_core.persona import Persona
import test_modelD as D

T0 = D.T0


def rate_ok(ex, refs):
    """上限なしの出口で、100件の ready_at が (i+1)*0.2 かどうか。"""
    out = []
    for i, h in enumerate(refs):
        _, t = ex.pull(h, "P03")
        out.append(abs(t - (i + 1) * 0.2) < 1e-6)
    return all(out)


def cap_ok(ex, refs):
    times = [ex.pull(h, "P03")[1] for h in refs]
    want = {29: 6.0, 30: 86400.2, 59: 86406.0, 60: 172800.2, 99: 259202.0}
    return all(abs(times[i] - v) < 1e-6 for i, v in want.items())


class Fx(D.Base):
    def ex(self, **kw):
        return ExitRate(self.p, T0, **kw)

    def refs(self):
        return [self.h[r] for r in self.people]


class TestExitRate(Fx):
    def test_E1_fixed_rate_serial(self):
        ex = self.ex()
        purposes = ["P03", "P04", "P06", "P18", "P37"]
        times = [ex.pull(h, purposes[i % 5])[1] for i, h in enumerate(self.refs())]
        for i, t in enumerate(times):
            self.assertAlmostEqual(t, (i + 1) * 0.2, places=6)
        self.assertAlmostEqual(ex.clock, 20.0, places=6)

    def test_E2_empty_and_refused_also_cost(self):
        ex = self.ex()
        _, t1 = ex.pull(self.h["emp000"], "存在しない用途")
        _, t2 = ex.pull("ps-nobody", "P03")
        self.p.revoke(self.h["emp001"], "P03")
        res, t3 = ex.pull(self.h["emp001"], "P03")
        self.assertEqual(res, {})
        with self.assertRaises(PermissionError):
            ex.find("N1", "山田", "P04")
        for got, want in ((t1, 0.2), (t2, 0.4), (t3, 0.6)):
            self.assertAlmostEqual(got, want, places=6)
        self.assertAlmostEqual(ex.clock, 0.8, places=6)

    def test_E3_daily_cap(self):
        ex = self.ex(daily_cap=30)
        times = []
        for h in self.refs():
            res, t = ex.pull(h, "P03")
            self.assertTrue(res)  # 拒否されず、結果が返る
            times.append(t)
        self.assertEqual(len(times), 100)
        for i, want in {29: 6.0, 30: 86400.2, 59: 86406.0, 60: 172800.2, 99: 259202.0}.items():
            self.assertAlmostEqual(times[i], want, places=6, msg=i)

    def test_E4_no_caller_time_and_widen_waits(self):
        for fn in (ExitRate.pull, ExitRate.find):
            self.assertNotIn("now", inspect.signature(fn).parameters)
        ex = self.ex()
        h = self.h["emp000"]
        self.p.widen(h, "N1", "新用途", T0)
        self.assertEqual(ex.pull(h, "新用途")[0], {})
        ex.sync(WAIT - 1)
        self.assertEqual(ex.pull(h, "新用途")[0], {})
        ex.sync(WAIT + 1)
        self.assertEqual(ex.pull(h, "新用途")[0], {"N1": [self.people["emp000"]["N1"]]})
        c = ex.clock
        ex.sync(0)  # 巻き戻しは無視
        self.assertEqual(ex.clock, c)

    def test_E5_same_results_as_direct(self):
        ex = self.ex()
        for r in self.people:
            for q in ("P04", "P06", "P18", "P37"):
                got, _ = ex.pull(self.h[r], q)
                self.assertEqual(got, self.p.pull(self.h[r], q, T0), (r, q))

    def test_E6_extraction_time(self):
        for cap, want in ((None, 20.0), (30, 259202.0)):
            ex = self.ex(daily_cap=cap)
            last = 0.0
            for h in self.refs():
                _, last = ex.pull(h, "P06")
            self.assertAlmostEqual(last, want, places=6)
        print("\n  引き出し1件0.2秒・上限なしの場合の、全員分の所要時間(数式):")
        for n in (100, 10_000, 1_000_000):
            print(f"    {n:>9,}人: {n * 0.2 / 3600:,.1f}時間")
        print("  一日の上限5,000件の場合(数式):")
        for n in (10_000, 1_000_000):
            print(f"    {n:>9,}人: {-(-n // 5000):,}日")


class TestDetection(Fx):
    def test_E7_mutants_fail_the_checks(self):
        self.assertTrue(rate_ok(self.ex(), self.refs()))
        self.assertFalse(rate_ok(self.ex(per_record_sec=0.0), self.refs()))
        self.assertTrue(cap_ok(self.ex(daily_cap=30), self.refs()))
        self.assertFalse(cap_ok(self.ex(daily_cap=None), self.refs()))


if __name__ == "__main__":
    unittest.main()
