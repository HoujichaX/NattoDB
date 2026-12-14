"""同意の撤回とお掃除(モデルE・100人)。

撤回(revoke)は、その人の全てのアイテムから、その用途のアンカーを外す。他の用途にも付いているアイテムは残る。
その用途だけで使っていたアイテムは、アンカーが無くなって「断片」になる(残る)。断片を消すのは sweep(お掃除)。
選べる: revoke(erase=False) は断片を残す。revoke(erase=True) は、その場でその人の断片を消す。
        sweep(ref=None, limit=None): 全員 / 1人、全部 / 件数を決めて少しずつ。

基準(走らせる前に固定。結果を見てから変えない):
 S1 撤回(断片は残す): 用途 P41(顔写真だけが、この用途だけのアイテム)を、顔写真のある人から撤回する。
    (a) その人の P41 の引き出しは空。 (b) その人の他の全用途の引き出しは、撤回前と同じ。 (c) 他の人は全用途で同じ。
    (d) 保管庫のアイテム・対応表の行・置き場のファイルの数が、撤回前と1つも変わらない(断片は残る)。
    (e) 断片の数は、顔写真のある人の、顔写真の数と一致する(他の種類は断片にならない)。
 S2 お掃除(1人): その人に sweep すると、返り値は断片の数。保管庫・対応表・置き場が、ちょうどその数だけ減る。
    その人の他の用途、他の人の引き出しは、撤回後と同じ。もう1度 sweep すると 0。
 S3 erase=True は、「撤回して、すぐその人を sweep」と同じ結果になる(数・引き出し)。
    P43(声)でも、同じ関係が成り立つ(顔写真に限った話ではない)。
 S4 少しずつ: 20人を撤回したあと sweep(limit=3) を繰り返すと、毎回ちょうど3件ずつ(最後だけ侙り)減り、
    合計は断片の総数と一致し、最後に 0 になる。途中でも、他の用途の引き出しは変わらない。
 S5 全員: 20人を撤回したあと sweep() 1回で、20人分の断片が全部消える(返り値 = 総数)。
 S6 本当に消える: 掃除のあと、(a) 置き場のファイルが無い (b) 保管庫・対応表のファイルの生のバイトに、消したアイテムの
    トークン(16桁)も顔写真の中身(先頭64バイト)も残っていない (c) 置き場のファイルは、消す直前に全て0で塗りつぶされている。
 S7 撤回し直し: 撤回の後、同じ用途を widen で付け足すと、断片のアイテムに待ちつきのアンカーが付く。
    待ちの間は引けない。待ちつきのアンカーが付いたアイテムは、sweep で消えない。待ち(7日)の後は引ける。
 S8 断片が無い人の sweep は 0。何も消えない。開き直しても、掃除の結果が同じ。
 S9 検出力: アイテムの全部を消す掃除、保管庫のアイテムを残す掃除、塗りつぶしをしない保管庫は、それぞれ S2 / S6 に失敗する。
 S10 100人全員の撤回+掃除が、10秒以内。
 (※最初の実行のあと、S1(e)・S3・S7 の検査が弱かった(中身の無い等号、片方の人しか見ない比較)ので、
    基準の文面は変えずに、検査の書き方だけを強くした。S6 の読み込みの閉じ忘れも直した。)
 注: 機械やファイルシステムが持つ控え(ジャーナル、SSD の古い領域)までは、消せない。
"""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from natto_core import Natto
import natto_core.blob as blobmod
from natto_core.models import NEED_E, BLOB_KINDS_E, template_from_need
from natto_core.persona import Persona
import test_blob as B

TEMPLATE = template_from_need(NEED_E)
T0 = 9_000_000
DAY = 86400


def only_kinds(purpose):
    others = {k for q, b in NEED_E.items() if q != purpose for k in b}
    return [k for k in NEED_E[purpose] if k not in others]


class Fx(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = B.make_people_e()
        self.open()
        self.h = {r: self.p.register(b, T0) for r, b in self.people.items()}

    def open(self):
        self.n = Natto(self.dir, blob_kinds=BLOB_KINDS_E)
        self.p = Persona(self.n, TEMPLATE)

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)

    def counts(self):
        return (self.n.vault.db.execute("SELECT COUNT(*) FROM items").fetchone()[0],
                self.n.linker.db.execute("SELECT COUNT(*) FROM links").fetchone()[0],
                len(os.listdir(os.path.join(self.dir, "blobs"))))

    def pulls(self, refs=None):
        return {(r, q): self.p.pull(self.h[r], q, T0) for r in (refs or self.people) for q in NEED_E}

    def fragments(self):
        return self.n.linker.db.execute("SELECT COUNT(*) FROM links WHERE anchors='[]'").fetchone()[0]

    def with_kind(self, kind):
        return [r for r, b in self.people.items() if kind in b]

    def n_items(self, refs, kinds):
        return sum(len(B.as_list(self.people[r][k])) for r in refs for k in kinds if k in self.people[r])


class TestRevokeSweep(Fx):
    def test_S1_revoke_keeps_fragments(self):
        refs = self.with_kind("I1")[:20]
        before = self.pulls()
        c0 = self.counts()
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        after = self.pulls()
        for (r, q), v in after.items():
            if r in refs and q == "P41":
                self.assertEqual(v, {})
            else:
                self.assertEqual(v, before[(r, q)], (r, q))
        self.assertEqual(self.counts(), c0)
        self.assertEqual(only_kinds("P41"), ["I1"])
        self.assertEqual(self.n.sweep(limit=0), 0)   # 何も消さない指定なら、何も消えない
        # (e) 断片 = どちらかの側にアンカーが1つも無いアイテム。その数 = 撤回した人の顔写真の数。他の種類は断片にならない
        self.assertEqual(self.fragments(), self.n_items(refs, ["I1"]))
        self.assertGreater(self.n_items(refs, ["I1"]), 0)

    def test_S2_sweep_one(self):
        r = self.with_kind("I1")[0]
        self.p.revoke(self.h[r], "P41")
        c0, mid = self.counts(), self.pulls()
        n = self.p.sweep(self.h[r])
        frag = self.n_items([r], ["I1"])
        self.assertEqual(n, frag)
        self.assertEqual(tuple(a - b for a, b in zip(c0, self.counts())), (frag, frag, frag))
        self.assertEqual(self.pulls(), mid)
        self.assertEqual(self.p.sweep(self.h[r]), 0)

    def test_S3_erase_equals_revoke_then_sweep(self):
        for purpose, kind in (("P41", "I1"), ("P43", "I2")):
            self.assertEqual(only_kinds(purpose), [kind])
            a, b = self.with_kind(kind)[:2]
            before = self.pulls()
            c0 = self.counts()
            self.p.revoke(self.h[a], purpose)
            na = self.p.sweep(self.h[a])
            c1 = self.counts()
            n = self.p.revoke(self.h[b], purpose, erase=True)
            c2 = self.counts()
            self.assertEqual(n, na)
            self.assertEqual(n, self.n_items([b], [kind]))
            self.assertEqual(tuple(x - y for x, y in zip(c1, c2)), (n, n, n))
            after = self.pulls()
            for (r, q), v in after.items():
                if r in (a, b) and q == purpose:
                    self.assertEqual(v, {})
                else:
                    self.assertEqual(v, before[(r, q)], (r, q))
            self.assertEqual(self.fragments(), 0)
            self.assertEqual(self.p.sweep(self.h[b]), 0)

    def test_S4_little_by_little(self):
        refs = self.with_kind("I1")[:20]
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        total = self.n_items(refs, ["I1"])
        base = self.pulls()
        done, rounds = 0, 0
        while True:
            n = self.n.sweep(limit=3)
            rounds += 1
            if n == 0:
                break
            self.assertEqual(n, 3 if total - done >= 3 else total - done)
            done += n
            self.assertEqual({k: v for k, v in self.pulls().items() if k[1] != "P41"},
                             {k: v for k, v in base.items() if k[1] != "P41"})
        self.assertEqual(done, total)
        self.assertGreater(total, 3)

    def test_S5_everyone(self):
        refs = self.with_kind("I1")[:20]
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        c0 = self.counts()
        n = self.n.sweep()
        total = self.n_items(refs, ["I1"])
        self.assertEqual(n, total)
        self.assertEqual(tuple(a - b for a, b in zip(c0, self.counts())), (total, total, total))
        self.assertEqual(self.n.sweep(), 0)

    def test_S6_really_gone(self):
        refs = self.with_kind("I1")[:10]
        gone = {}
        for r in refs:
            for row in list(self.n.linker.rows(self.h[r])):
                k, seq, token, la = row
                if self.n.kind_name(k) == "I1":
                    gone[token] = self.n.vault.get(token)[0]   # 置き場のファイル名
        self.assertGreater(len(gone), 0)
        bodies = {t: B._rd(os.path.join(self.dir, "blobs", f), "rb")[:64] for t, f in gone.items()}
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        seen = []
        real_remove = os.remove

        def spy(path):
            if os.path.dirname(path) == os.path.join(self.dir, "blobs"):
                with open(path, "rb") as f:
                    seen.append(set(f.read()))
            real_remove(path)
        with mock.patch.object(blobmod.os, "remove", spy):
            self.n.sweep()
        self.assertEqual(len(seen), len(gone))
        self.assertTrue(all(s <= {0} for s in seen))                 # (c) 塗りつぶされてから消えた
        for f in gone.values():                                      # (a)
            self.assertFalse(os.path.exists(os.path.join(self.dir, "blobs", f)))
        self.n.vault.commit(); self.n.linker.commit()
        raw = b""
        for name in os.listdir(self.dir):
            if name.endswith((".db", ".sqlite", "-wal", "-journal")) or "vault" in name or "link" in name:
                with open(os.path.join(self.dir, name), "rb") as fh:
                    raw += fh.read()
        self.assertGreater(len(raw), 1000)
        for t, f in gone.items():                                    # (b)
            self.assertNotIn(f.encode(), raw)
            self.assertNotIn(t.encode(), raw)
            self.assertNotIn(bodies[t], raw)

    def test_S7_regrant(self):
        r = self.with_kind("I1")[0]
        self.p.revoke(self.h[r], "P41")
        self.p.widen(self.h[r], "I1", "P41", T0)
        c0 = self.counts()
        self.assertEqual(self.p.sweep(self.h[r]), 0)                 # 待ちつきのアンカーが付いたアイテムは消えない
        self.assertEqual(self.counts(), c0)
        self.assertNotIn("I1", self.p.pull(self.h[r], "P41", T0 + DAY))
        self.assertEqual(self.p.pull(self.h[r], "P41", T0 + 7 * DAY)["I1"], B.as_list(self.people[r]["I1"]))

    def test_S8_nothing_and_reopen(self):
        r = next(r for r in self.people if "I1" not in self.people[r])
        c0 = self.counts()
        self.assertEqual(self.p.sweep(self.h[r]), 0)
        self.p.revoke(self.h[r], "P41")
        self.assertEqual(self.p.sweep(self.h[r]), 0)
        self.assertEqual(self.counts(), c0)
        refs = self.with_kind("I1")[:5]
        for x in refs:
            self.p.revoke(self.h[x], "P41")
        self.n.sweep()
        want = self.pulls()
        c1 = self.counts()
        self.n.close()
        self.open()
        self.assertEqual(self.counts(), c1)
        self.assertEqual(self.pulls(), want)
        self.assertEqual(self.n.sweep(), 0)

    def test_S10_speed(self):
        t = time.time()
        for h in self.h.values():
            self.p.revoke(h, "P41")
        n = self.n.sweep()
        dt = time.time() - t
        print(f"\n  100人の撤回+掃除 {dt:.2f}秒(消したアイテム {n})")
        self.assertLess(dt, 10)


class MutAll(Natto):
    def sweep(self, ref=None, limit=None):          # その人のアイテムを、全部消してしまう
        n = 0
        for r in ([ref] if ref else [x for (x,) in self.linker.db.execute("SELECT DISTINCT ref FROM links")]):
            for k, seq, token, la in list(self.linker.rows(r)):
                self.vault.delete(token); self.linker.delete(r, k, seq); n += 1
        self.vault.commit(); self.linker.commit()
        return n


class MutLeaveVault(Natto):
    def sweep(self, ref=None, limit=None):          # 対応表の行だけ消し、保管庫のアイテムと置き場を残す
        n = 0
        for r in ([ref] if ref else [x for (x,) in self.linker.db.execute("SELECT DISTINCT ref FROM links")]):
            for k, seq, token, la in list(self.linker.rows(r)):
                got = self.vault.get(token)
                if la and got and got[1]:
                    continue
                self.linker.delete(r, k, seq); n += 1
        self.linker.commit()
        return n


class TestMutants(Fx):
    def swap(self, cls):
        self.n.close()
        self.n = cls(self.dir, blob_kinds=BLOB_KINDS_E)
        self.p = Persona(self.n, TEMPLATE)

    def check_S2(self):
        """S2 の検査。通れば True。"""
        r = self.with_kind("I1")[0]
        self.p.revoke(self.h[r], "P41")
        c0, mid = self.counts(), self.pulls()
        n = self.p.sweep(self.h[r])
        frag = self.n_items([r], ["I1"])
        return (n == frag and tuple(a - b for a, b in zip(c0, self.counts())) == (frag, frag, frag)
                and self.pulls() == mid)

    def test_S9a_real_passes(self):
        self.assertTrue(self.check_S2())

    def test_S9b_delete_all_fails(self):
        self.swap(MutAll)
        self.assertFalse(self.check_S2())

    def test_S9c_leave_vault_fails(self):
        self.swap(MutLeaveVault)
        self.assertFalse(self.check_S2())

    def test_S9d_no_overwrite_is_visible_in_raw_bytes(self):
        """塗りつぶし(secure_delete)を切ると、消したアイテムのトークンが生のバイトに残る。
        S6 の(b)が、塗りつぶしの有無を見分けられることの確認。"""
        refs = self.with_kind("I1")[:10]
        toks = []
        for r in refs:
            for k, seq, token, la in self.n.linker.rows(self.h[r]):
                if self.n.kind_name(k) == "I1":
                    toks.append(self.n.vault.get(token)[0])
        for r in refs:
            self.p.revoke(self.h[r], "P41")
        self.n.vault.db.execute("PRAGMA secure_delete=OFF")
        self.n.linker.db.execute("PRAGMA secure_delete=OFF")
        self.n.sweep()
        raw = b""
        for name in os.listdir(self.dir):
            path = os.path.join(self.dir, name)
            if os.path.isfile(path):
                with open(path, "rb") as fh:
                    raw += fh.read()
        self.assertTrue(any(t.encode() in raw for t in toks))


if __name__ == "__main__":
    unittest.main()
