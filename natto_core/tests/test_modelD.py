"""モデルD(モデルC に、所属・オンライン識別子・公的番号・要配慮を足したもの)で、100人の確認。

基準(走らせる前に固定。結果を見てから変えない):
 D1 100人 × 40用途で、引いた結果が期待と完全一致(複数ある項目は並びも含む)。
    ※用途の表(NEED_D)そのものの書き間違えは、このテストでは見つからない。
 D2 空欄: 要配慮のアイテムは、同意が取れた人にだけ登録する(健莆70%、傷病20%、障害5%を目安に、合成データで決める)。
    同意の無い人は、(a) 該当の用途で何も返らない、(b) 対応表に、その種類の行が存在しない。
    対応表の行の総数が、元データのアイテムの総数と一致する(余計な行・空の値の行が無い)。
 D3 名指しの確認(どのアイテムが、どの用途でだけ返るか):
    傷病(H1-H3)は P37 だけ。健診(H5,H6)は P36 だけ。健診実施年(H4)は P36 と P39 だけ。
    障害(H7,H8)は P38 だけ。パスポート番号(Z1)は P32 だけ。運転免許証番号(Z2)は P33 だけ。
    住民票コード(Z3)は P34 だけ。保険証の記号・番号(Z4,Z5)は P35 だけ。
    社員番号(W4)は P28、P29、P31 だけ。IPアドレス(O3)は P31 だけ。SNSアカウント名(O2)は P30 だけ。
    学籍番号(G4)は P40 だけ。
    健診の集計(P39)は、名前も返さない。
 (※P40 は、G4 を使う用途が無かったため、実行前の確認で足した。基準の本体は変えていない。)
 D4 10人分の「P37 休職手続」を取り消すと、その10人のその用途だけ空。他は変わらない。
 D5 閉じて開き直しても結果が同じ。
 D6 保管庫と対応表の中身に、社員番号(ID)・用途名・種類の名前が出ない。
 D7 検出力: 健診判定区分(H5)を2人の間で入れ替える、パスポート番号のアイテム側アンカーを落とす、
           空欄の人の対応表に空の値の行を1つ足す、のどれも D1/D2 が失敗する。
 D8 取り込み100人と、全員×40用途の引き出しが、合20秒以内。
"""
import random
import shutil
import tempfile
import time
import unittest

from dbdump import dump
from natto_core import Natto
from natto_core.models import ITEMS_D, PURPOSES_D, NEED_D, SENSITIVE, template_from_need
from natto_core.persona import Persona
from test_modelB import digits
from test_modelC import make_people_c, as_list

TEMPLATE = template_from_need(NEED_D)
T0 = 7_000_000
OFFICES = ["本社", "大阪支社", "名古屋支社", "福岡営業所"]
DEPTS = ["総務部", "営業部", "開発部", "経理部", "人事部"]
TITLES = ["一般", "主任", "課長", "部長"]
DIAG = ["腰痛症", "気管支炎", "うつ状態", "骨折", "胃潰瘍"]
GRADE = ["A", "B", "C", "D", "要精密検査", "要再検査"]
FINDINGS = ["血圧高め", "異常なし", "コレステロール高め", "要経過観察", "貫血傾向"]
KIND_DIS = ["肖体不自由", "内部障害", "視覚障害", "聴覚障害"]


def make_people_d(seed=1):
    people = make_people_c(seed)
    rnd = random.Random(seed + 200)
    for i, (r, b) in enumerate(people.items()):
        b["W1"], b["W2"], b["W3"] = rnd.choice(OFFICES), rnd.choice(DEPTS), rnd.choice(TITLES)
        b["W4"] = digits(rnd, 6)
        if rnd.random() < 0.3:
            b["G4"] = digits(rnd, 8)
        b["O1"] = f"user{i:03d}"
        b["O2"] = f"sns_{rnd.randint(1000, 9999)}"
        b["O3"] = f"10.{rnd.randint(0, 255)}.{rnd.randint(0, 255)}.{rnd.randint(1, 254)}"
        if rnd.random() < 0.6:
            b["Z1"] = "AB" + digits(rnd, 7)
        if rnd.random() < 0.7:
            b["Z2"] = digits(rnd, 12)
        b["Z3"] = digits(rnd, 11)
        b["Z4"], b["Z5"] = digits(rnd, 4), digits(rnd, 7)
        # 要配慮: 同意が取れた人にだけアイテムを作る
        if rnd.random() < 0.7:
            b["H4"] = str(rnd.randint(2022, 2026))
            b["H5"], b["H6"] = rnd.choice(GRADE), rnd.choice(FINDINGS)
        if rnd.random() < 0.2:
            b["H1"], b["H2"], b["H3"] = rnd.choice(DIAG), str(rnd.randint(2020, 2026)), str(rnd.randint(1, 12))
        if rnd.random() < 0.05:
            b["H7"], b["H8"] = rnd.choice(KIND_DIS), rnd.choice(["1", "2", "3", "4"])
    return people


def expected(people, ref, purpose):
    return {k: as_list(people[ref][k]) for k in NEED_D[purpose] if k in people[ref]}


ONLY = {  # アイテム -> それが返ってよい用途
    "H1": {"P37"}, "H2": {"P37"}, "H3": {"P37"}, "H5": {"P36"}, "H6": {"P36"}, "H4": {"P36", "P39"},
    "H7": {"P38"}, "H8": {"P38"}, "Z1": {"P32"}, "Z2": {"P33"}, "Z3": {"P34"}, "Z4": {"P35"}, "Z5": {"P35"},
    "W4": {"P28", "P29", "P31"}, "O3": {"P31"}, "O2": {"P30"}, "G4": {"P40"},
}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = make_people_d()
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
        return [(r, q) for r in self.people for q in NEED_D
                if (r, q) not in skip and self.pull(r, q) != expected(self.people, r, q)]


class TestModelD(Base):
    def test_D1_everyone_every_purpose(self):
        self.assertEqual(self.mismatches(), [])

    def test_D2_blank_means_no_rows(self):
        counts = {k: 0 for k in SENSITIVE}
        for r, b in self.people.items():
            for k in SENSITIVE:
                if k not in b:
                    self.assertFalse(any(q for q in NEED_D if k in NEED_D[q] and k in self.pull(r, q)), (r, k))
                else:
                    counts[k] += 1
        for k in SENSITIVE:
            ks = self.n.kind_sym(k)
            rows = self.n.linker.db.execute("SELECT COUNT(*) FROM links WHERE kind=?", (ks,)).fetchone()[0]
            self.assertEqual(rows, counts[k], k)
        total = sum(len(as_list(v)) for b in self.people.values() for v in b.values())
        self.assertEqual(self.n.linker.db.execute("SELECT COUNT(*) FROM links").fetchone()[0], total)
        self.assertEqual(self.n.vault.db.execute("SELECT COUNT(*) FROM items").fetchone()[0], total)
        # 目安の範囲に、同意あり・なしの両方がいること(検査が空振りしないように)
        self.assertTrue(0 < counts["H4"] < 100 and 0 < counts["H1"] < 100)

    def test_D3_only_in_named_purposes(self):
        for r in self.people:
            for q in NEED_D:
                got = set(self.pull(r, q))
                for kind, allowed in ONLY.items():
                    if q not in allowed:
                        self.assertNotIn(kind, got, (r, q, kind))
            self.assertFalse(set(self.pull(r, "P39")) - {"H4"}, r)

    def test_D4_revoke_ten(self):
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        for r in refs:
            self.p.revoke(self.h[r], "P37")
        self.assertEqual(self.mismatches(skip={(r, "P37") for r in refs}), [])
        for r in refs:
            self.assertEqual(self.pull(r, "P37"), {})

    def test_D5_reopen(self):
        before = {(r, q): self.pull(r, q) for r in self.people for q in NEED_D}
        self.n.close()
        self.n = Natto(self.dir)
        self.p = Persona(self.n, TEMPLATE)
        self.assertEqual(before, {(r, q): self.pull(r, q) for r in self.people for q in NEED_D})

    def test_D6_stores_hold_no_names(self):
        vault, linker = dump(self.n.vault.db), dump(self.n.linker.db)
        words = list(NEED_D) + list(ITEMS_D) + [n for n, _ in PURPOSES_D.values()]
        for w in words:
            self.assertNotIn(w, vault, ("vault", w))
            self.assertNotIn(w, linker, ("linker", w))
        self.assertNotIn("emp000", vault)

    def test_D8_speed(self):
        t = time.time()
        for r in self.people:
            for q in NEED_D:
                self.p.pull(self.h[r], q, T0)
        dt = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED_D)}用途 {dt:.2f}秒")
        self.assertLess(self.t_put, 20)
        self.assertLess(dt, 20)


class TestDetection(Base):
    def test_D7a_swap_checkup_grade(self):
        pair = [r for r, b in self.people.items() if "H5" in b]
        a, b = next((x, y) for x in pair for y in pair
                    if x < y and self.people[x]["H5"] != self.people[y]["H5"])
        ks = self.n.kind_sym("H5")
        ra = next(t for k, s, t, la in self.n.linker.rows(self.h[a]) if k == ks)
        rb = next(t for k, s, t, la in self.n.linker.rows(self.h[b]) if k == ks)
        db = self.n.linker.db
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=?", (rb, self.h[a], ks))
        db.execute("UPDATE links SET token=? WHERE ref=? AND kind=?", (ra, self.h[b], ks))
        db.commit()
        self.assertNotEqual(self.mismatches(), [])

    def test_D7b_drop_vault_anchor_of_passport(self):
        r = next(r for r, b in self.people.items() if "Z1" in b)
        sym = self.n.lex.symbol("P32")
        tok = next(t for k, s, t, la in self.n.linker.rows(self.h[r]) if self.n.kind_name(k) == "Z1")
        v, a = self.n.vault.get(tok)
        self.n.vault.set_anchors(tok, [x for x in a if x[0] != sym])
        self.n.vault.commit()
        self.assertNotEqual(self.mismatches(), [])

    def test_D7c_extra_empty_row_is_detected_by_row_count(self):
        r = next(r for r, b in self.people.items() if "H7" not in b)
        self.n.put(self.h[r], {"H7": ""}, TEMPLATE, T0)  # 空の値のアイテムを作ってしまった故障
        total = sum(len(as_list(v)) for b in self.people.values() for v in b.values())
        rows = self.n.linker.db.execute("SELECT COUNT(*) FROM links").fetchone()[0]
        self.assertNotEqual(rows, total)
        self.assertNotEqual(self.mismatches(), [])


if __name__ == "__main__":
    unittest.main()
