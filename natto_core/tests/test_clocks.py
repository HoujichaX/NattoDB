"""時計(選べる部品・並列・食い違いは記録・預かり合うハッシュ・統一台帳は掃除のときだけ)。

基準(走らせる前に固定。結果を見てから変えない):
 M1 時計の部品: ManualClock は進めた分だけ進む。TimerClock は戻らない(タイマーの値が戻っても値は減らない)。
    開き直し(機械の再起動で、タイマーが0から数え直しになる想定)でも、記録に残った最後の値から続く(0に戻らない)。
 M2 3つの時計(system / timer / manual)を並べて読むと、返す値は選んだ時計の値。選び直すと、別の時計の値が返る。
    1回読むごとに、3つの記録(別ファイル)に、ちょう10行ずつ(op=READ)増える。
    各行に t, op, r, peers(他の2つの最新ハッシュ), prev, hash がある。存在しない時計を選ぶと KeyError。
 M3 食い違い: 1つの時計を許容(1秒)より大きくずらすと、読み自体は止まらず値を返し、3つの記録の全部に
    op=MISMATCH が、同じ r で、spread つきで書かれる。許容内のずれ(0.5秒)では MISMATCH は書かれない。
 M4 何も触らなければ、台帳の chain_ok は全て True、peers_ok は True、verify_ledger は True。
 M5 改ざん(別の機械が、記録のファイルを開き直して台帳を作る想定。毎回、ClockSet を作り直す):
    (a) 1つの記録の1行の値を書き換える → その記録の chain_ok が False
    (b) 1つの記録の途中の1行を消す → その記録の chain_ok が False
    (c) 1つの記録の末尾3行だけを切る → その記録の鎖は壊れないが、peers_ok が False(預かり合った控えと合わない)
    (d) 3つの記録の末尾を、同じ位置まで全部切る → 見つからない(既知の限界。この通りになることを確かめる)
 M6 台帳に載るのは時計の値とハッシュだけ。モデルDの人たちを使った後でも、台帳と全ての記録の本文に、
    ペルソナID、個人の値(苗字・名前)、用途名(P01 など)、種類名(N1 など)が1つも出ない。
 M7 台帳を書き換えると verify_ledger が False。台帳のハッシュを計算し直して辛泡を合わせた偽物も、
    各記録に残った台帳のハッシュと合わないので False。台帳を作ると、3つの記録に op=LEDGER が1行ずつ増える。
 M8 台帳の mismatches は、わざとずらした r(3 と 7)と完全に一致する(過不足なし)。
 M9 時間防御での使用(now は ClockSet.read() の値): 用途を付け足した直後の1日後は、そのアイテムは引けない。
    7日後は引ける。選んだ時計を8日進めて偽ると、付け足しは即有効になる(既知の限界。この通りになることを確かめる)
    が、台帳に8日以上の食い違いが載り、3つの記録に MISMATCH が残る。
 M10 検出力: MISMATCH を書かない ClockSet は M3 の検査に失敗する。peers を書かない ClockSet は
    M5(c) の検査に失敗する(見逃す)。
 M11 2,000回の読みが10秒以内。台帳の作成が10秒以内。
 M12 記録のあるディレクトリで ClockSet を作り直すと、r が続き、鎖が続き、台帳も True。
 M13 台帳を作るのは build_ledger を呼んだときだけ。読みを何回続けても、台帳のファイルは作られない。
"""
import json
import os
import shutil
import tempfile
import time
import unittest

from natto_core import audit
from natto_core import Natto
from natto_core.clocks import (ClockSet, SystemClock, TimerClock, ManualClock, build_ledger, verify_ledger)
from natto_core.models import NEED_D, template_from_need
from natto_core.persona import Persona
import test_modelD as D

def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def wr(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


T0 = 9_000_000.0
DAY = 86400.0


class Fx(unittest.TestCase):
    cls = ClockSet

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.sysv, self.tick = [T0], [0.0]
        self.manual = ManualClock(T0)
        self.skew = 0.0   # system時計だけをずらす
        self.open()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def clocks(self):
        return {"sys": SystemClock(lambda: self.sysv[0] + self.skew),
                "timer": TimerClock(lambda: self.tick[0], base=T0),
                "manual": self.manual}

    def open(self, select="sys", cls=None, tol=1.0):
        self.cs = (cls or self.cls)(os.path.join(self.dir, "clk"), self.clocks(), select, tolerance=tol)
        return self.cs

    def adv(self, dt):
        self.sysv[0] += dt
        self.tick[0] += dt
        self.manual.advance(dt)

    def path(self, n):
        return os.path.join(self.dir, "clk", n + ".jsonl")

    def lines(self, n):
        with open(self.path(n), encoding="utf-8") as f:
            return f.read().splitlines()

    def ledger(self):
        return build_ledger(self.open(), os.path.join(self.dir, "ledger.json"))


class TestParts(Fx):
    def test_M1_clocks(self):
        m = ManualClock(5.0)
        m.advance(3)
        self.assertEqual(m.read(), 8.0)
        tk = [0.0]
        t = TimerClock(lambda: tk[0], base=100.0)
        tk[0] = 10.0
        self.assertEqual(t.read(), 110.0)
        tk[0] = 4.0                      # タイマーの値が戻っても
        self.assertEqual(t.read(), 110.0)  # 値は減らない
        # 開き直し: 機械が再起動し、タイマーが0から数え直し
        cs = self.open()
        for _ in range(3):
            self.adv(10)
            cs.read()
        last = json.loads(self.lines("timer")[-1])["t"]
        self.tick[0] = 0.0
        cs2 = ClockSet(os.path.join(self.dir, "clk"),
                       {"sys": SystemClock(lambda: self.sysv[0]), "timer": TimerClock(lambda: self.tick[0], base=0.0),
                        "manual": self.manual}, "timer")
        self.assertGreaterEqual(cs2.clocks["timer"].read(), last)
        self.assertGreater(last, T0)

    def test_M2_select_and_records(self):
        cs = self.cs
        self.adv(5)
        self.assertEqual(cs.read(), T0 + 5)
        self.assertEqual(len(self.lines("sys")), 1)
        cs.select("timer")
        self.adv(5)
        self.assertEqual(cs.read(), T0 + 10)
        for n in ("sys", "timer", "manual"):
            ls = [json.loads(x) for x in self.lines(n)]
            self.assertEqual(len(ls), 2)
            for x in ls:
                for k in ("t", "op", "r", "peers", "prev", "hash"):
                    self.assertIn(k, x)
                self.assertEqual(x["op"], "READ")
                self.assertEqual(sorted(x["peers"]), sorted({"sys", "timer", "manual"} - {n}))
        with self.assertRaises(KeyError):
            cs.select("nothing")

    def mismatch_recorded(self, cs):
        """許容外のずれでも読みが止まらず、全部の記録にMISMATCHが同じrで書かれ、許容内では書かれない。"""
        self.adv(1)
        self.skew = 0.5
        cs.read()
        small = [x for n in ("sys", "timer", "manual") for x in self.lines(n) if '"MISMATCH"' in x]
        self.skew = 100.0
        self.adv(1)
        v = cs.read()
        ok = v == self.sysv[0] + 100.0
        rs = []
        for n in ("sys", "timer", "manual"):
            ms = [json.loads(x) for x in self.lines(n) if '"MISMATCH"' in x]
            ok = ok and len(ms) == 1 and ms[0]["spread"] > 99
            rs.append(ms[0]["r"] if ms else None)
        return ok and not small and len(set(rs)) == 1

    def test_M3_mismatch(self):
        self.assertTrue(self.mismatch_recorded(self.cs))

    def test_M4_untouched(self):
        for _ in range(5):
            self.adv(10)
            self.cs.read()
        led = self.ledger()
        self.assertTrue(all(c["chain_ok"] for c in led["clocks"].values()))
        self.assertTrue(led["peers_ok"])
        self.assertTrue(verify_ledger(self.cs, os.path.join(self.dir, "ledger.json")))
        self.assertEqual(led["mismatches"], [])


class Tamper(Fx):
    def seed(self, n=8):
        for _ in range(n):
            self.adv(10)
            self.cs.read()

    def rewrite(self, name, fn):
        ls = self.lines(name)
        ls = fn(ls)
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write("\n".join(ls) + "\n")

    def after(self):
        return self.ledger()

    def truncation_detected(self):
        self.seed()
        self.rewrite("manual", lambda ls: ls[:-3])
        led = self.after()
        return (not led["peers_ok"]) and led["clocks"]["manual"]["chain_ok"]


class TestTamper(Tamper):
    def test_M5a_rewrite(self):
        self.seed()

        def f(ls):
            x = json.loads(ls[2])
            x["t"] += 1.0
            ls[2] = json.dumps(x)
            return ls
        self.rewrite("sys", f)
        led = self.after()
        self.assertFalse(led["clocks"]["sys"]["chain_ok"])
        self.assertTrue(led["clocks"]["timer"]["chain_ok"])

    def test_M5b_delete_middle(self):
        self.seed()
        self.rewrite("timer", lambda ls: ls[:3] + ls[4:])
        led = self.after()
        self.assertFalse(led["clocks"]["timer"]["chain_ok"])

    def test_M5c_truncate_tail_one(self):
        self.assertTrue(self.truncation_detected())

    def test_M5d_truncate_all_undetected(self):
        self.seed()
        for n in ("sys", "timer", "manual"):
            self.rewrite(n, lambda ls: ls[:4])
        led = self.after()
        self.assertTrue(all(c["chain_ok"] for c in led["clocks"].values()))
        self.assertTrue(led["peers_ok"])      # 既知の限界: 全部を揃えて切られると見つからない


class TestLedger(Fx):
    def test_M6_no_personal_values(self):
        people = D.make_people_d(1)
        sel = list(people)[:3]
        n = Natto(os.path.join(self.dir, "natto"))
        p = Persona(n, template_from_need(NEED_D))
        hs = {}
        for r in sel:
            self.adv(10)
            hs[r] = p.register(people[r], self.cs.read())
        for r in sel:
            for q in NEED_D:
                self.adv(1)
                p.pull(hs[r], q, self.cs.read())
        self.ledger()
        texts = [rd(os.path.join(self.dir, "ledger.json"))]
        texts += ["\n".join(self.lines(c)) for c in ("sys", "timer", "manual")]
        text = "\n".join(texts)
        bad = list(hs.values()) + [people[r]["N1"] for r in sel] + [people[r]["N2"] for r in sel]
        bad += list(NEED_D) + ["N1", "N2", "R3", "K4"]
        for w in bad:
            self.assertNotIn(w, text, w)
        n.close()

    def test_M7_ledger_tamper(self):
        for _ in range(4):
            self.adv(10)
            self.cs.read()
        lp = os.path.join(self.dir, "ledger.json")
        before = [len(self.lines(c)) for c in ("sys", "timer", "manual")]
        self.ledger()
        after = [len(self.lines(c)) for c in ("sys", "timer", "manual")]
        # 台帳を作るために1回読む(READ)+ LEDGER で、各記録は2行ずつ増える
        self.assertEqual([a - b for a, b in zip(after, before)], [2, 2, 2])
        for c in ("sys", "timer", "manual"):
            self.assertEqual(sum('"LEDGER"' in x for x in self.lines(c)), 1)
        cs = self.open()
        self.assertTrue(verify_ledger(cs, lp))
        led = json.loads(rd(lp))
        led["built_at"] += 5
        wr(lp, json.dumps(led))
        self.assertFalse(verify_ledger(cs, lp))
        from natto_core.clocks import _body_hash
        body = {k: v for k, v in led.items() if k != "hash"}
        wr(lp, json.dumps({**body, "hash": _body_hash(body)}))   # 辛泡を合わせた偽物
        self.assertFalse(verify_ledger(cs, lp))

    def test_M8_mismatch_rounds_exact(self):
        cs = self.cs
        for r in range(10):
            self.adv(10)
            self.skew = 50.0 if r in (3, 7) else 0.0
            cs.read()
        self.assertEqual([m["r"] for m in self.ledger()["mismatches"]], [3, 7])

    def test_M13_only_when_called(self):
        for _ in range(50):
            self.adv(1)
            self.cs.read()
        self.assertFalse(os.path.exists(os.path.join(self.dir, "ledger.json")))


class TestDefense(Fx):
    def setUp(self):
        super().setUp()
        self.people = D.make_people_d(1)
        self.n = Natto(os.path.join(self.dir, "natto"))
        self.p = Persona(self.n, template_from_need(NEED_D))
        self.ref = list(self.people)[0]
        self.q = next(q for q, b in NEED_D.items() if "N1" not in b and q != "P16")
        self.h = self.p.register(self.people[self.ref], self.cs.read())

    def tearDown(self):
        self.n.close()
        super().tearDown()

    def test_M9_defense(self):
        self.p.widen(self.h, "N1", self.q, self.cs.read())
        self.adv(DAY)
        self.assertNotIn("N1", self.p.pull(self.h, self.q, self.cs.read()))
        self.adv(7 * DAY)
        self.assertIn("N1", self.p.pull(self.h, self.q, self.cs.read()))
        self.assertEqual(self.ledger()["mismatches"], [])

    def test_M9b_faked_selected_clock(self):
        self.p.widen(self.h, "N1", self.q, self.cs.read())
        self.adv(DAY)
        self.skew = 8 * DAY                       # 選んだ時計(sys)だけを偽る
        self.assertIn("N1", self.p.pull(self.h, self.q, self.cs.read()))   # 既知の限界: その場では通る
        led = self.ledger()
        self.assertTrue(any(m["spread"] >= 8 * DAY - 1 for m in led["mismatches"]))
        for c in ("sys", "timer", "manual"):
            self.assertTrue(any('"MISMATCH"' in x for x in self.lines(c)))


class NoMismatch(ClockSet):
    def read(self):
        vals = {n: c.read() for n, c in self.clocks.items()}
        r, self.round = self.round, self.round + 1
        for n in self.clocks:
            self._write(n, {"t": vals[n], "op": "READ", "r": r})
        return vals[self.sel]


class NoPeers(ClockSet):
    def _write(self, n, ev):
        self.head[n] = audit.append(self.paths[n], self.head[n], {**ev, "peers": {}})


class TestMutants(Tamper):
    def test_M10a_no_mismatch_mutant_fails(self):
        self.open(cls=NoMismatch)
        self.assertFalse(TestParts.mismatch_recorded(self, self.cs))

    def test_M10b_no_peers_mutant_misses_truncation(self):
        self.open(cls=NoPeers)
        self.assertFalse(self.truncation_detected())

    def test_M10c_real_passes_same_checks(self):
        self.assertTrue(TestParts.mismatch_recorded(self, self.cs))
        shutil.rmtree(os.path.join(self.dir, "clk"))
        self.open()
        self.assertTrue(self.truncation_detected())


class TestMisc(Fx):
    def test_M11_speed(self):
        t = time.time()
        for _ in range(2000):
            self.adv(1)
            self.cs.read()
        t1 = time.time() - t
        t = time.time()
        self.ledger()
        t2 = time.time() - t
        print(f"\n  2,000回の読み {t1:.2f}秒 / 台帳の作成 {t2:.2f}秒")
        self.assertLess(t1, 10)
        self.assertLess(t2, 10)

    def test_M12_reopen(self):
        for _ in range(5):
            self.adv(10)
            self.cs.read()
        cs = self.open()
        self.assertEqual(cs.round, 5)
        self.adv(10)
        cs.read()
        rs = [json.loads(x)["r"] for x in self.lines("sys")]
        self.assertEqual(rs, list(range(6)))
        led = self.ledger()
        self.assertTrue(all(c["chain_ok"] for c in led["clocks"].values()) and led["peers_ok"])
        self.assertTrue(verify_ledger(self.cs, os.path.join(self.dir, "ledger.json")))


if __name__ == "__main__":
    unittest.main()
