"""ペルソナモデル(ペルソナIDは、ただのIDの一つ)で、100人の確認。モデルBに照合用途 P16 を足す。
(方式2=秘密の値から鍵を計算する方式は、考え方に合わないため取り除いた。その基準と試験も外した。)

基準:
 Q1 100人 × 16用途で、ペルソナIDで引いた結果が期待と完全一致。
 Q5 保管庫と対応表のファイルに、社員番号・用途名・種類名が出ない。
 Q6 照合(P16): 名前(N1/N2)の値から探したペルソナIDの集合が正解と完全一致(同姓同名は全員返る)。
    存在しない値は空。P16の無い種類(K4)は空。P16以外の用途は PermissionError。取り消すと返らない。
 Q8 10人分の「P06 年賀状」を取り消すと、その10人のその用途だけ空、他は変わらない。
 Q9 閉じて開き直しても結果が同じ。
 Q10 検出力: ペルソナIDを入れ替えると、Q1が必ず失敗する。
 Q11 100人の取り込みと全員×16用途の引き出しが、10秒以内。
"""
import json
import os
import shutil
import tempfile
import time
import unittest

from dbdump import dump
from natto_core import Natto
from natto_core.models import NEED_ID as NEED_P, template_from_need
from natto_core.persona import Persona
from test_modelB import make_people

TEMPLATE = template_from_need(NEED_P)
T0 = 4_000_000


def expected(people, ref, purpose):
    return {k: people[ref][k] for k in NEED_P[purpose] if k in people[ref]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = make_people()
        self.n = Natto(self.dir)
        self.p = Persona(self.n, TEMPLATE)
        self.h = {}
        t = time.time()
        for r, b in self.people.items():
            self.h[r] = self.p.new_handle()
            self.p.put(self.h[r], b, T0)
        self.t_put = time.time() - t

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)

    def pull(self, handle, purpose, now=T0):
        return {k: v[0] for k, v in self.p.pull(handle, purpose, now).items()}

    def mismatches(self, skip=()):
        return [(r, q) for r in self.people for q in NEED_P
                if (r, q) not in skip and self.pull(self.h[r], q) != expected(self.people, r, q)]

    def file_bytes(self):
        self.n.vault.db.commit()
        self.n.linker.db.commit()
        out = {}
        for fn in ("vault.db", "linker.db"):
            with open(os.path.join(self.dir, fn), "rb") as f:
                out[fn] = f.read()
        return out

    def ref_kinds(self):
        d = {}
        for ref, kind in self.n.linker.db.execute("SELECT ref, kind FROM links"):
            d.setdefault(ref, set()).add(kind)
        return d


class Common:
    def test_everyone_every_purpose(self):  # Q1 / Q2
        self.assertEqual(self.mismatches(), [])

    def test_files_hold_no_names(self):  # Q5
        vault, linker = dump(self.n.vault.db), dump(self.n.linker.db)
        words = list(NEED_P) + ["N1", "R3", "T1", "K4", "D2", "emp0"]
        for w in words:
            self.assertNotIn(w, vault, ("vault", w))
            self.assertNotIn(w, linker, ("linker", w))

    def test_revoke_ten(self):  # Q8
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        for r in refs:
            self.p.revoke(self.h[r], "P06")
        self.assertEqual(self.mismatches(skip={(r, "P06") for r in refs}), [])
        for r in refs:
            self.assertEqual(self.pull(self.h[r], "P06"), {})

    def test_reopen(self):  # Q9
        before = {(r, q): self.pull(self.h[r], q) for r in self.people for q in NEED_P}
        self.n.close()
        self.n = Natto(self.dir)
        self.p = Persona(self.n, TEMPLATE)
        after = {(r, q): self.pull(self.h[r], q) for r in self.people for q in NEED_P}
        self.assertEqual(before, after)

    def test_speed(self):  # Q11
        t = time.time()
        for r in self.people:
            for q in NEED_P:
                self.p.pull(self.h[r], q, T0)
        t_pull = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED_P)}用途 {t_pull:.2f}秒")
        self.assertLess(self.t_put, 10)
        self.assertLess(t_pull, 10)

    def test_swap_handles_detected(self):  # Q10
        self.h["emp000"], self.h["emp001"] = self.h["emp001"], self.h["emp000"]
        self.assertNotEqual(self.mismatches(), [])


class TestPersona(Base, Common):
    def test_Q6_find_by_name(self):
        for kind in ("N1", "N2"):
            for value in {b[kind] for b in self.people.values()}:
                want = sorted(self.h[r] for r, b in self.people.items() if b[kind] == value)
                self.assertEqual(self.p.find(kind, value, "P16", T0), want, (kind, value))
        self.assertEqual(self.p.find("N1", "存在しない苗字", "P16", T0), [])

    def test_Q6_find_refused_cases(self):
        k4 = self.people["emp000"]["K4"]
        self.assertEqual(self.p.find("K4", k4, "P16", T0), [])  # K4 に P16 は付いていない
        with self.assertRaises(PermissionError):
            self.p.find("N1", "山田", "P04", T0)

    def test_Q6_find_respects_revoke(self):
        r = "emp000"
        self.p.revoke(self.h[r], "P16")
        self.assertNotIn(self.h[r], self.p.find("N1", self.people[r]["N1"], "P16", T0))


if __name__ == "__main__":
    unittest.main()
