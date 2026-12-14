"""モデルC(モデルB+ID に、メール・緊急連絡先・扶養家族・番号類・通勤・資格・学歴を足したもの)で、100人の確認。

基準(走らせる前に固定。結果を見てから変えない):
 C1 100人 × 26用途で、引いた結果が期待と完全一致(余計なアイテムも、足りないアイテムも無い)。
    複数ある項目(扶養家族・資格)は、値の並びも含めて一致する。
    ※用途の表(NEED_C)そのものの書き間違えは、このテストでは見つからない。
 C2 扶養家族の対応: 家族手当(P21)で引いた続柄(F1)と生年(F4)の並びが、元データの同じ家族どうしの組になっている。
    資格の対応: 資格手当(P24)で引いた資格名(Q1)と取得年(Q2)の並びが、元データの同じ資格どうしの組になっている。
 C3 名指しの確認:
    緊急連絡(P18)は、住所・口座・番号類(S*)・扶養家族(F*)・生年月日を返さない。
    業務メール(P17)は、電話・住所を返さない。
    家族手当(P21)は、扶養家族の苗字・名前・生月・生日を返さない。
    慶弔(P22)は、扶養家族の生年月日を返さない。
    個人番号(S3)は、全ての用途のうち年末調整(P20)の時だけ返る。
    年金番号(S1)・雇用保険番号(S2)は、社会保険加入(P19)の時だけ返る。
    学歴確認(P26)・資格手当(P24)は、住所・口座・電話を返さない。
 C4 10人分の「P19 社会保険加入」を取り消すと、その10人のその用途だけ空。他は変わらない。
 C5 閉じて開き直しても結果が同じ。
 C6 保管庫と対応表の中身(文字にしたもの)に、社員番号・用途名・種類の名前が出ない。
 C7 検出力: 扶養家族の生年の場所を2人で入れ替える、個人番号のアイテム側のアンカーを落とす、
           扶養家族の苗字と生年の並びをずらす(同じ人の中で)、のどれも C1/C2 が失敗する。
 C8 取り込み100人と、全員×26用途の引き出しが、合15秒以内。
"""
import random
import shutil
import tempfile
import time
import unittest

from dbdump import dump
from natto_core import Natto
from natto_core.models import ITEMS_C, PURPOSES_C, NEED_C, template_from_need
from natto_core.persona import Persona
from test_modelB import make_people, SUR, GIV, digits

TEMPLATE = template_from_need(NEED_C)
T0 = 6_000_000
REL = ["配偶者", "子", "子", "父", "母"]
STATIONS = ["新宿", "渋谷", "横浜", "大宮", "品川", "梅田", "名古屋", "博多"]
MODES = ["電車", "バス", "自転車", "徒歩", "車"]
QUAL = ["基本情報技術者", "簿記2級", "宅地建物取引士", "運転免許", "TOEIC700"]
SCHOOLS = ["東都大学", "西京大学", "北星大学", "南海大学", "中央工業大学"]
DEPTS = ["経済学部", "工学部", "文学部", "法学部", "理学部"]


def make_people_c(seed=1):
    people = make_people(seed)
    rnd = random.Random(seed + 100)
    for i, (r, b) in enumerate(people.items()):
        b["M1"], b["M2"] = f"user{i:03d}x{rnd.randint(10, 99)}", rnd.choice(["example.co.jp", "example.com"])
        b["E1"] = rnd.choice(["配偶者", "父", "母", "兄弟姉妹"])
        b["E2"], b["E3"] = rnd.choice(list(SUR)), rnd.choice(list(GIV))
        b["E4"], b["E5"], b["E6"] = rnd.choice(["090", "080", "070"]), digits(rnd, 4), digits(rnd, 4)
        nd = rnd.choice([0, 0, 1, 2, 3])
        if nd:
            deps = []
            for _ in range(nd):
                rel = rnd.choice(REL)
                deps.append((rel, rnd.choice(list(SUR)), rnd.choice(list(GIV)),
                             str(rnd.randint(1940, 2024)), str(rnd.randint(1, 12)), str(rnd.randint(1, 28))))
            for j, k in enumerate(["F1", "F2", "F3", "F4", "F5", "F6"]):
                b[k] = [d[j] for d in deps]
        b["S1"], b["S2"], b["S3"] = digits(rnd, 10), digits(rnd, 11), digits(rnd, 12)
        b["U1"], b["U2"] = rnd.choice(STATIONS), rnd.choice(MODES)
        nq = rnd.choice([0, 1, 2, 3])
        if nq:
            qs = [(rnd.choice(QUAL), str(rnd.randint(1995, 2024)), digits(rnd, 8)) for _ in range(nq)]
            for j, k in enumerate(["Q1", "Q2", "Q3"]):
                b[k] = [q[j] for q in qs]
        b["G1"], b["G2"], b["G3"] = rnd.choice(SCHOOLS), rnd.choice(DEPTS), str(rnd.randint(1985, 2024))
    return people


def as_list(v):
    return v if isinstance(v, list) else [v]


def expected(people, ref, purpose):
    return {k: as_list(people[ref][k]) for k in NEED_C[purpose] if k in people[ref]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = make_people_c()
        self.n = Natto(self.dir)
        self.p = Persona(self.n, TEMPLATE)
        t = time.time()
        self.h = {r: self.p.register(b, T0) for r, b in self.people.items()}
        self.t_put = time.time() - t

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)

    def pull(self, r, purpose, now=T0):
        return self.p.pull(self.h[r], purpose, now)

    def mismatches(self, skip=()):
        return [(r, q) for r in self.people for q in NEED_C
                if (r, q) not in skip and self.pull(r, q) != expected(self.people, r, q)]


class TestModelC(Base):
    def test_C1_everyone_every_purpose(self):
        self.assertEqual(self.mismatches(), [])

    def test_C2_pairs_stay_aligned(self):
        for r, b in self.people.items():
            got = self.pull(r, "P21")
            if "F1" in b:
                self.assertEqual(list(zip(got["F1"], got["F4"])), list(zip(b["F1"], b["F4"])), r)
            else:
                self.assertNotIn("F1", got)
            got = self.pull(r, "P24")
            if "Q1" in b:
                self.assertEqual(list(zip(got["Q1"], got["Q2"])), list(zip(b["Q1"], b["Q2"])), r)

    def test_C3_named_checks(self):
        def kinds(r, q):
            return set(self.pull(r, q))
        for r in self.people:
            self.assertFalse(kinds(r, "P18") & set(["R1", "R2", "R3", "R4", "R5", "R6", "S1", "S2", "S3",
                                                  "D1", "D2", "D3", "D4", "F1", "F2", "F3", "F4", "F5", "F6"]
                                                 + [f"K{i}" for i in range(1, 6)]), r)
            self.assertFalse(kinds(r, "P17") & {"T1", "T2", "T3", "R1", "R4", "R5"}, r)
            self.assertFalse(kinds(r, "P21") & {"F2", "F3", "F5", "F6"}, r)
            self.assertFalse(kinds(r, "P22") & {"F4", "F5", "F6"}, r)
            self.assertFalse(kinds(r, "P26") & {"R4", "R5", "K4", "T1", "T3"}, r)
            self.assertFalse(kinds(r, "P24") & {"R4", "R5", "K4", "T1", "T3"}, r)
            for q in NEED_C:
                k = kinds(r, q)
                if q != "P20":
                    self.assertNotIn("S3", k, (r, q))
                if q != "P19":
                    self.assertFalse(k & {"S1", "S2"}, (r, q))

    def test_C4_revoke_ten(self):
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        for r in refs:
            self.p.revoke(self.h[r], "P19")
        self.assertEqual(self.mismatches(skip={(r, "P19") for r in refs}), [])
        for r in refs:
            self.assertEqual(self.pull(r, "P19"), {})

    def test_C5_reopen(self):
        before = {(r, q): self.pull(r, q) for r in self.people for q in NEED_C}
        self.n.close()
        self.n = Natto(self.dir)
        self.p = Persona(self.n, TEMPLATE)
        self.assertEqual(before, {(r, q): self.pull(r, q) for r in self.people for q in NEED_C})

    def test_C6_stores_hold_no_names(self):
        vault, linker = dump(self.n.vault.db), dump(self.n.linker.db)
        words = list(NEED_C) + list(ITEMS_C) + [n for n, _ in PURPOSES_C.values()]
        for w in words:
            self.assertNotIn(w, vault, ("vault", w))
            self.assertNotIn(w, linker, ("linker", w))
        self.assertNotIn("emp000", vault)

    def test_C8_speed(self):
        t = time.time()
        for r in self.people:
            for q in NEED_C:
                self.p.pull(self.h[r], q, T0)
        dt = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED_C)}用途 {dt:.2f}秒")
        self.assertLess(self.t_put, 15)
        self.assertLess(dt, 15)


class TestDetection(Base):
    def _rows(self, r, kind):
        ks = self.n.kind_sym(kind)
        return [(s, t) for k, s, t, la in self.n.linker.rows(self.h[r]) if k == ks]

    def _dependents(self):
        return [r for r, b in self.people.items() if "F1" in b]

    def test_C7a_swap_dependent_year_between_persons(self):
        a, b = [r for r in self._dependents() if len(self.people[r]["F4"]) >= 1][:2]
        ra, rb = self._rows(a, "F4")[0][1], self._rows(b, "F4")[0][1]
        db = self.n.linker.db
        ks = self.n.kind_sym("F4")
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=? AND seq=0", (rb, self.h[a], ks))
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=? AND seq=0", (ra, self.h[b], ks))
        db.commit()
        if self.people[a]["F4"][0] == self.people[b]["F4"][0]:
            self.skipTest("同じ値同士の入れ替えは検出できない")
        self.assertNotEqual(self.mismatches(), [])

    def test_C7b_drop_vault_anchor_of_my_number(self):
        sym = self.n.lex.symbol("P20")
        tok = next(t for k, s, t, la in self.n.linker.rows(self.h["emp005"])
                   if self.n.kind_name(k) == "S3")
        v, a = self.n.vault.get(tok)
        self.n.vault.set_anchors(tok, [x for x in a if x[0] != sym])
        self.n.vault.commit()
        self.assertNotEqual(self.mismatches(), [])

    def test_C7c_shift_pairing_inside_one_person(self):
        r = next(r for r in self._dependents() if len(self.people[r]["F4"]) >= 2
                 and len(set(self.people[r]["F4"])) >= 2)
        rows = self._rows(r, "F4")
        ks = self.n.kind_sym("F4")
        db = self.n.linker.db
        (s0, t0), (s1, t1) = rows[0], rows[1]
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=? AND seq=?", (t1, self.h[r], ks, s0))
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=? AND seq=?", (t0, self.h[r], ks, s1))
        db.commit()
        self.assertNotEqual(self.mismatches(), [])


if __name__ == "__main__":
    unittest.main()
