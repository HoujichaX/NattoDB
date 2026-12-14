"""モデルB+ID: NattoDBがペルソナIDを発行し、外の仕組み(給与表・評価表)がIDだけで持つ。100人の会社。

基準(走らせる前に固定。結果を見てから変えない):
 O1 外のファイル全体に、100人の個人情報(苗字・名前・県・市区町村・番地・建物名・口座番号・名義カナ)が
    1つも出てこない。(短い数字や「日本」「普通」のように、偶然一致しうる値は、検査の対象から外す。)
 O2 振込処理(2026-12): 外の給与表の100件それぞれについて、IDからNattoDBに用途P04で行き、
    銀行・支店・種別・口座番号・名義カナ・氏名を取り出して振込指示を作る。
    100件の指示が、元データの正解(口座と、給与表の金額)と完全一致する。同姓同名の組でも、取り違えない。
 O3 振込処理でNattoDBから引いたアイテムの種類は、P04の範囲(N1,N2,K1〜K5)だけ。電話・住所・生年月日は引かない。
 O4 名乗りからの照合: 全員について、苗字と名前の両方で P16 の照合をしたとき、
    返るIDの集合が、元データで同じ苗字かつ同じ名前の人の集合と完全一致する。同姓同名は全員返る。
    その1つのIDで、外の給与表から、その人の金額が引ける。
 O5 振込処理は10秒以内。
 O6 検出力: (a) 外のファイルに名前を1つ書き込むと O1 が失敗する。
           (b) 給与表の2行のIDを入れ替えると O2 が失敗する。
"""
import os
import shutil
import tempfile
import time
import unittest

from natto_core import Natto
from natto_core.models import NEED_ID, template_from_need
from natto_core.persona import Persona
from test_modelB import make_people
import outside_sim

T0 = 5_000_000
MONTH = "2026-12"
IDENT = ["N1", "N2", "R3", "R4", "R5", "R6", "K4", "K5"]


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, "outside")
        self.hub = os.path.join(self.dir, "hub")
        self.people = make_people()
        self.n = Natto(self.hub)
        self.p = Persona(self.n, template_from_need(NEED_ID))
        self.h = {r: self.p.register(b, T0) for r, b in self.people.items()}
        self.salary = outside_sim.build(self.out, self.h)

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)

    def payroll(self, month=MONTH):
        instr, kinds = {}, set()
        for hid, amount in outside_sim.read_salary(self.out, month):
            got = self.p.pull(hid, "P04", T0)
            kinds |= set(got)
            g = {k: v[0] for k, v in got.items()}
            instr[hid] = {"bank": g["K1"], "branch": g["K2"], "type": g["K3"], "no": g["K4"],
                          "kana": g["K5"], "name": g["N1"] + g["N2"], "amount": amount}
        return instr, kinds

    def want(self, r):
        b = self.people[r]
        return {"bank": b["K1"], "branch": b["K2"], "type": b["K3"], "no": b["K4"], "kana": b["K5"],
                "name": b["N1"] + b["N2"], "amount": self.salary[(r, MONTH)]}

    def leaks(self):
        text = outside_sim.all_text(self.out)
        return [(r, k) for r, b in self.people.items() for k in IDENT if k in b and b[k] in text]


class TestOutside(Base):
    def test_O1_outside_files_hold_no_personal_info(self):
        self.assertEqual(self.leaks(), [])

    def test_O2_O3_payroll(self):
        instr, kinds = self.payroll()
        self.assertEqual(len(instr), 100)
        bad = [r for r in self.people if instr[self.h[r]] != self.want(r)]
        self.assertEqual(bad, [])
        self.assertEqual(kinds, {"N1", "N2", "K1", "K2", "K3", "K4", "K5"})

    def test_O4_lookup_by_name(self):
        for r, b in self.people.items():
            a = set(self.p.find("N1", b["N1"], "P16", T0))
            c = set(self.p.find("N2", b["N2"], "P16", T0))
            got = a & c
            want = {self.h[x] for x, bb in self.people.items()
                    if bb["N1"] == b["N1"] and bb["N2"] == b["N2"]}
            self.assertEqual(got, want, r)
            self.assertIn(self.h[r], got)
            amt = dict(outside_sim.read_salary(self.out, MONTH))[self.h[r]]
            self.assertEqual(amt, self.salary[(r, MONTH)])

    def test_O5_speed(self):
        t = time.time()
        self.payroll()
        dt = time.time() - t
        print(f"\n  振込処理(100件) {dt:.2f}秒")
        self.assertLess(dt, 10)


class TestDetection(Base):
    def test_O6a_planted_name_is_detected(self):
        with open(os.path.join(self.out, "review.csv"), "a", encoding="utf-8") as f:
            f.write(f"{self.h['emp000']},2026-H3,3,{self.people['emp000']['N1']}さんと面談\n")
        self.assertNotEqual(self.leaks(), [])

    def test_O6b_swapped_ids_detected(self):
        path = os.path.join(self.out, "salary.csv")
        a, b = self.h["emp000"], self.h["emp001"]
        with open(path, encoding="utf-8") as f:
            txt = f.read().replace(a, "@@").replace(b, a).replace("@@", b)
        with open(path, "w", encoding="utf-8") as f:
            f.write(txt)
        instr, _ = self.payroll()
        bad = [r for r in self.people if instr[self.h[r]] != self.want(r)]
        self.assertTrue(bad)


if __name__ == "__main__":
    unittest.main()
