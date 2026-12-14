"""大きなデータの置き場(モデルE: モデルD に、顔写真・声の録音・指紋の認証データ・顔認証データを足したもの)。

基準(走らせる前に固定。結果を見てから変えない):
 K1 置き場だけ: 大きさ 0バイト、1バイト、1KB、5MB のデータが、1バイトも違わずに戻る。ファイルの中身は
    渡したバイト列そのもの(見出しなし)。名前は16桁の16進。同じ中身を2回置くと、別の名前になる。
    bytes 以外を渡すと TypeError。
 K2 100人 × 44用途で、引いた結果が期待と完全一致(大きなデータはバイト列まで一致)。
    顔写真80%・声30%・指紉40%・顔認証50%の人にだけアイテムを作る(同意の無い人はアイテムも行もファイルも作らない)。
 K3 置き場、保管庫、対応表の中身に、ペルソナID・用途名・種類名・社員番号が出ない。
    置き場のファイルは全て、名前が16桁の16進で、数が大きなデータのアイテムの総数と一致する。
    対応表の行と保管庫のアイテムの数は、全部のアイテムの総数と一致する。
 K4 顔写真(I1)は P41 だけ、声(I2)は P43 だけ、指紋(I3)は P44 だけ、顔認証データ(I4)は P42 だけで返る。
 K5 出口(帯域 1,000,000バイト/秒): 大きなデータを返す引き出しは、(1件0.2秒) + (返したバイト数 / 帯域) だけ進む。
    大きなデータを含まない引き出しは、0.2秒のまま。
    顔写真を全員分引く所要時間は、全員の顔写真の合計バイト数 / 帯域 + 0.2×人数 秒以上。
 K6 記録: 大きなデータを引いたあとの記録の本文に、置き場のファイル名も、データの中身も出てこない。
 K7 取り消し: 10人分の「P41」を取り消すと、その10人の顔写真は引けず、他の人と他の用途は変わらない。
    (取り消しで置き場のファイルは消えない。ファイルを消す操作は、まだ無い。この通りになることを確かめる。)
 K8 検出力: 保管庫の2人の顔写真の置き場の名前を入れ替える、顔写真のアイテム側のアンカーを落とす、は K2 が失敗する。
    帯域を無視する出口は K5 が失敗する。
 K9 閉じて開き直しても結果が同じ。
 K10 100人の取り込みと全員×44用途の引き出しが、合30秒以内。
 注: 顔写真や声の録音は、中身そのものが本人を特定する。置き場を分けて隠せるのは、結びつきだけ。
"""
import os
import random
import re
import shutil
import tempfile
import time
import unittest

from dbdump import dump
from natto_core import Natto
from natto_core.blob import BlobStore
from natto_core.exit_rate import ExitRate
from natto_core.models import ITEMS_E, PURPOSES_E, NEED_E, BLOB_KINDS_E, template_from_need
from natto_core.persona import Persona
import test_modelD as D
from test_modelC import as_list

TEMPLATE = template_from_need(NEED_E)
T0 = 9_000_000


def make_people_e(seed=1):
    people = D.make_people_d(seed)
    rnd = random.Random(seed + 300)
    spec = {"I1": (0.8, 5_000, 40_000), "I2": (0.3, 10_000, 60_000),
            "I3": (0.4, 2_000, 8_000), "I4": (0.5, 5_000, 20_000)}
    for r, b in people.items():
        for k, (p, lo, hi) in spec.items():
            if rnd.random() < p:
                b[k] = rnd.randbytes(rnd.randint(lo, hi))
    return people


def expected(people, ref, purpose):
    return {k: as_list(people[ref][k]) for k in NEED_E[purpose] if k in people[ref]}



def _rd(path, mode="r", encoding=None):
    with open(path, mode, encoding=encoding) if "b" not in mode else open(path, mode) as f:
        return f.read()

class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = make_people_e()
        self.n = Natto(self.dir, blob_kinds=BLOB_KINDS_E)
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
        return [(r, q) for r in self.people for q in NEED_E
                if (r, q) not in skip and self.pull(r, q) != expected(self.people, r, q)]

    def blob_files(self):
        return sorted(os.listdir(os.path.join(self.dir, "blobs")))


class TestBlobStoreAlone(unittest.TestCase):
    def test_K1_roundtrip_and_names(self):
        d = tempfile.mkdtemp()
        try:
            bs = BlobStore(os.path.join(d, "b"))
            rnd = random.Random(5)
            for n in (0, 1, 1024, 5_000_000):
                data = rnd.randbytes(n)
                tok = bs.put(data)
                self.assertRegex(tok, r"^[0-9a-f]{16}$")
                self.assertEqual(bs.get(tok), data)
                with open(os.path.join(d, "b", tok), "rb") as f:
                    self.assertEqual(f.read(), data)  # 見出しなし
            self.assertNotEqual(bs.put(b"same"), bs.put(b"same"))
            with self.assertRaises(TypeError):
                bs.put("文字")
        finally:
            shutil.rmtree(d)


class TestModelE(Base):
    def test_K2_everyone_every_purpose(self):
        self.assertEqual(self.mismatches(), [])

    def test_K3_stores_hold_no_names(self):
        vault, linker = dump(self.n.vault.db), dump(self.n.linker.db)
        words = list(NEED_E) + list(ITEMS_E) + [n for n, _ in PURPOSES_E.values()]
        for w in words:
            self.assertNotIn(w, vault, ("vault", w))
            self.assertNotIn(w, linker, ("linker", w))
        self.assertNotIn("emp000", vault)
        files = self.blob_files()
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", f) for f in files))
        n_blob = sum(len(as_list(b[k])) for b in self.people.values() for k in BLOB_KINDS_E if k in b)
        self.assertEqual(len(files), n_blob)
        total = sum(len(as_list(v)) for b in self.people.values() for v in b.values())
        self.assertEqual(self.n.linker.db.execute("SELECT COUNT(*) FROM links").fetchone()[0], total)
        self.assertEqual(self.n.vault.db.execute("SELECT COUNT(*) FROM items").fetchone()[0], total)
        blob_text = b"".join(_rd(os.path.join(self.dir, "blobs", f), "rb") for f in files)
        for h in list(self.h.values())[:20]:
            self.assertNotIn(h.encode(), blob_text)
        self.assertNotIn(b"emp0", blob_text)
        self.assertTrue(0 < sum(1 for b in self.people.values() if "I3" in b) < 100)

    def test_K4_only_in_named_purposes(self):
        only = {"I1": {"P41"}, "I2": {"P43"}, "I3": {"P44"}, "I4": {"P42"}}
        for r in self.people:
            for q in NEED_E:
                got = set(self.pull(r, q))
                for k, allowed in only.items():
                    if q not in allowed:
                        self.assertNotIn(k, got, (r, q, k))

    def test_K7_revoke_ten(self):
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        before = len(self.blob_files())
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        self.assertEqual(self.mismatches(skip={(r, "P41") for r in refs}), [])
        for r in refs:
            self.assertEqual(self.pull(r, "P41"), {})
        self.assertEqual(len(self.blob_files()), before)  # ファイルは消えない(既知の限界)

    def test_K9_reopen(self):
        before = {(r, q): self.pull(r, q) for r in self.people for q in NEED_E}
        self.n.close()
        self.n = Natto(self.dir, blob_kinds=BLOB_KINDS_E)
        self.p = Persona(self.n, TEMPLATE)
        self.assertEqual(before, {(r, q): self.pull(r, q) for r in self.people for q in NEED_E})

    def test_K10_speed(self):
        t = time.time()
        for r in self.people:
            for q in NEED_E:
                self.p.pull(self.h[r], q, T0)
        dt = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED_E)}用途 {dt:.2f}秒 / 置き場 {len(self.blob_files())}ファイル")
        self.assertLess(self.t_put, 30)
        self.assertLess(dt, 30)


class TestExitAndLog(Base):
    BPS = 1_000_000

    def ex(self, **kw):
        return ExitRate(self.p, T0, bytes_per_sec=kw.pop("bps", self.BPS), **kw)

    def test_K5_bandwidth_cost(self):
        ex = self.ex()
        prev = 0.0
        total_bytes = 0
        for r in self.people:
            res, t = ex.pull(self.h[r], "P41")
            nbytes = sum(len(x) for x in res.get("I1", []))
            self.assertAlmostEqual(t - prev, 0.2 + nbytes / self.BPS, places=6, msg=r)
            prev = t
            total_bytes += nbytes
        self.assertGreaterEqual(prev, total_bytes / self.BPS + 0.2 * 100 - 1e-6)
        ex2 = self.ex()
        _, t = ex2.pull(self.h["emp000"], "P03")
        self.assertAlmostEqual(t, 0.2, places=6)

    def test_K6_log_holds_no_blob_names_or_bytes(self):
        log = os.path.join(self.dir, "audit.jsonl")
        ex = self.ex(audit_path=log)
        for r in self.people:
            ex.pull(self.h[r], "P41", who="u")
        text = _rd(log, encoding="utf-8")
        for f in self.blob_files():
            self.assertNotIn(f, text)
        for b in list(self.people.values())[:20]:
            if "I1" in b:
                self.assertNotIn(b["I1"][:16].hex(), text)

    def test_K8c_mutant_ignoring_bandwidth_fails_K5(self):
        ex = self.ex(bps=None)
        ok = True
        prev = 0.0
        for r in self.people:
            res, t = ex.pull(self.h[r], "P41")
            nbytes = sum(len(x) for x in res.get("I1", []))
            ok = ok and abs((t - prev) - (0.2 + nbytes / self.BPS)) < 1e-6
            prev = t
        self.assertFalse(ok)


class TestDetection(Base):
    def test_K8a_swap_blob_names(self):
        who = [r for r, b in self.people.items() if "I1" in b]
        a, b = next((x, y) for x in who for y in who if x < y and self.people[x]["I1"] != self.people[y]["I1"])
        ks = self.n.kind_sym("I1")
        ta = next(t for k, s, t, la in self.n.linker.rows(self.h[a]) if k == ks)
        tb = next(t for k, s, t, la in self.n.linker.rows(self.h[b]) if k == ks)
        va, vb = self.n.vault.get(ta)[0], self.n.vault.get(tb)[0]
        self.n.vault.db.execute("UPDATE items SET value=? WHERE token=?", (vb, ta))
        self.n.vault.db.execute("UPDATE items SET value=? WHERE token=?", (va, tb))
        self.n.vault.commit()
        self.assertNotEqual(self.mismatches(), [])

    def test_K8b_drop_vault_anchor_of_photo(self):
        r = next(r for r, b in self.people.items() if "I1" in b)
        sym = self.n.lex.symbol("P41")
        tok = next(t for k, s, t, la in self.n.linker.rows(self.h[r]) if self.n.kind_name(k) == "I1")
        v, a = self.n.vault.get(tok)
        self.n.vault.set_anchors(tok, [x for x in a if x[0] != sym])
        self.n.vault.commit()
        self.assertNotEqual(self.mismatches(), [])


if __name__ == "__main__":
    unittest.main()
