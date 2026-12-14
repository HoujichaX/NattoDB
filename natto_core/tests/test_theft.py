"""盗まれたときに、何が分かるか(モデルE・100人・大きなデータの置き場つき)。

盗む側は、盗んだファイルだけを使う(sqlite と json で読む。NattoDB のコードは使わない)。
採点だけは、持ち主の側の正解(人ごとの値、辞書)を使う。
保管庫 = vault.db、対応表 = linker.db、辞書 = lexicon.json、置き場 = blobs/。

基準(走らせる前に固定。結果を見てから変えない):
 X1 保管庫だけ: 値は全部(非大データの全ての値)見える。ただし、人(ペルソナID)、種類名、用途名は、
    保管庫のどこにも無い。人に結びつけられる値の数は 0。
 X2 対応表だけ: ペルソナIDは100人全員分が見え、人ごとのアイテムの数は正解と完全に一致する。
    ただし、値は 0 件(長さ8以上の値が1つも出ない)、種類名・用途名は無い(記号だけ)。
 X3 辞書だけ: 用途名と種類名の一覧は見える。値も、ペルソナIDも、無い。
 X4 保管庫+対応表(辞書なし): (人, 種類の記号, 値) の組が、非大データの全てについて、100%復元できる
    (全ての人×種類のまとまりが、正解と完全に一致する)。ただし種類と用途は、名前の無い記号のまま。
 X5 対応表+辞書(保管庫なし): 種類名ごとに、それを持つ人の集合が、100%正解と一致する(要配慮の種類も含む)。値は 0 件。
 X6 保管庫+辞書(対応表なし): 値ごとに、使える用途の名前の集合が分かる。人には結びつかない(0件)。
    用途の表(モデルの表は公開される)と突き合わせると、アイテムの種類が一意に決まるアイテムの数は、
    モデルEの表と人の持ち物から、別の方法で数えた数と一致する(盗む側の数え方の検算)。
 X7 保管庫+対応表+辞書+置き場(全部): 100人の全部の値(顔写真などのバイト列も)が、名前つきで、
    1バイトも違わずに復元できる。用途の付き方も分かる。
 X8 全部盗んだ場合に、ファイルから読み出す時間は、出口(0.2秒/件 + 大きなデータは 1,000,000バイト/秒)を
    通して同じ量を取り出す推定時間の 1/100 以下。(出口は、盗難には効かない、ということの数字)
 X9 置き場だけ: 中身(写真・声などのバイト列)は全部見える。ただし、ファイル名は乱数 16桁で、誰の何かは分からない(人・種類・用途 0)。
    (※最初に書いた X9 は、乱数のバイト列の中に「P03」などの文字が偶然あるかを調べていて、検査として成り立っていなかった。
     実行後に、ファイル名だけを調べる形に直した。基準の意味(名前から何も分からない)は変えていない。)
 注: 顔写真や声の録音は、中身そのものが本人を特定する。盗難の評価ではない: 使う側の実装のテストではなく、
     「分けて置くと、何が守れて、何が守れないか」を、数で見るためのもの。
"""
import contextlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest

from natto_core import Natto
from natto_core.models import NEED_E, BLOB_KINDS_E, template_from_need
from natto_core.persona import Persona
from test_blob import make_people_e
from test_modelC import as_list

T0 = 9_000_000
TEMPLATE = template_from_need(NEED_E)


def rd(path, mode="rb"):
    with open(path, mode) as f:
        return f.read()


# ---- 盗む側(盗んだファイルだけで読む) ----
def read_vault(d):
    with contextlib.closing(sqlite3.connect(os.path.join(d, "vault.db"))) as c:
        return {t: (v, json.loads(a)) for t, v, a in c.execute("SELECT token, value, anchors FROM items")}


def read_linker(d):
    with contextlib.closing(sqlite3.connect(os.path.join(d, "linker.db"))) as c:
        return [(r, k, s, t, json.loads(a)) for r, k, s, t, a in c.execute("SELECT ref, kind, seq, token, anchors FROM links")]


def read_lex(d):
    return json.loads(rd(os.path.join(d, "lexicon.json"), "r"))


def text_of_vault(d):
    return "\n".join(f"{t}|{v}|{a}" for t, (v, a) in read_vault(d).items())


def text_of_linker(d):
    return "\n".join("|".join(map(str, row)) for row in read_linker(d))


class Fx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.people = make_people_e()
        n = Natto(cls.dir, blob_kinds=BLOB_KINDS_E)
        p = Persona(n, TEMPLATE)
        cls.h = {r: p.register(b, T0) for r, b in cls.people.items()}
        cls.ksym = {k: n.kind_sym(k) for b in cls.people.values() for k in b}
        n.close()
        # 正解: 握手(ペルソナID) -> 種類名 -> 値のリスト
        cls.truth = {cls.h[r]: {k: as_list(v) for k, v in b.items()} for r, b in cls.people.items()}
        cls.n_items = sum(len(v) for t in cls.truth.values() for v in t.values())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def steal(self, *names):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for name in names:
            src = os.path.join(self.dir, name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(d, name))
            else:
                shutil.copy(src, os.path.join(d, name))
        return d

    def long_values(self):
        return {v for t in self.truth.values() for k, vs in t.items() if k not in BLOB_KINDS_E
                for v in vs if isinstance(v, str) and len(v) >= 8}


class TestTheft(Fx):
    def test_X1_vault_only(self):
        d = self.steal("vault.db")
        vault = read_vault(d)
        self.assertEqual(len(vault), self.n_items)
        values = {v for v, _ in vault.values()}
        for t in self.truth.values():
            for k, vs in t.items():
                if k not in BLOB_KINDS_E:
                    for v in vs:
                        self.assertIn(v, values)          # 値は全部見える
        text = text_of_vault(d)
        for handle in self.h.values():
            self.assertNotIn(handle, text)                  # 人は無い
        lex = read_lex(self.steal("lexicon.json"))
        for name in lex:
            self.assertNotIn(name, text)                    # 種類名・用途名は無い

    def test_X2_linker_only(self):
        d = self.steal("linker.db")
        rows = read_linker(d)
        by = {}
        for r, k, s, t, a in rows:
            by[r] = by.get(r, 0) + 1
        self.assertEqual(set(by), set(self.h.values()))
        for handle, t in self.truth.items():
            self.assertEqual(by[handle], sum(len(v) for v in t.values()))
        text = text_of_linker(d)
        for v in self.long_values():
            self.assertNotIn(v, text)                       # 値は無い
        for name in read_lex(self.steal("lexicon.json")):
            self.assertNotIn(name, text)

    def test_X3_lexicon_only(self):
        d = self.steal("lexicon.json")
        lex = read_lex(d)
        self.assertTrue(any(k.startswith("kind:") for k in lex))
        self.assertTrue(any(k.startswith("P") for k in lex))
        text = rd(os.path.join(d, "lexicon.json"), "r")
        for handle in self.h.values():
            self.assertNotIn(handle, text)
        for v in self.long_values():
            self.assertNotIn(v, text)

    def test_X4_vault_plus_linker(self):
        d = self.steal("vault.db", "linker.db")
        vault, rows = read_vault(d), read_linker(d)
        cells = {}
        for r, k, s, t, a in rows:
            cells.setdefault((r, k), []).append(vault[t][0])
        ok = total = 0
        for handle, tr in self.truth.items():
            for kind, vs in tr.items():
                if kind in BLOB_KINDS_E:
                    continue
                total += 1
                ok += sorted(cells[(handle, self.ksym[kind])]) == sorted(vs)
        self.assertEqual((ok, total), (total, total))
        self.assertGreater(total, 1000)
        # 種類・用途は、名前の無い記号のまま(辞書が無い)
        syms = {k for _, k in cells}
        self.assertTrue(all(len(s) == 8 for s in syms))

    def test_X5_linker_plus_lexicon(self):
        d = self.steal("linker.db", "lexicon.json")
        lex = read_lex(d)
        kind_of = {v: k[len("kind:"):] for k, v in lex.items() if k.startswith("kind:")}
        holders = {}
        for r, k, s, t, a in read_linker(d):
            holders.setdefault(kind_of[k], set()).add(r)
        for kind in {k for t in self.truth.values() for k in t}:
            want = {h for h, t in self.truth.items() if kind in t}
            self.assertEqual(holders[kind], want, kind)
        self.assertTrue({"W4", "I3"} & set(holders))
        text = text_of_linker(d)
        for v in self.long_values():
            self.assertNotIn(v, text)

    def test_X6_vault_plus_lexicon(self):
        d = self.steal("vault.db", "lexicon.json")
        lex = read_lex(d)
        name = {v: k for k, v in lex.items() if not k.startswith("kind:")}
        # 盗む側が知っている、公開されたモデルの表: 種類 -> 使える用途の集合
        kinds = {}
        for q, bs in NEED_E.items():
            for b in bs:
                kinds.setdefault(b, set()).add(q)
        by_set = {}
        for k, qs in kinds.items():
            by_set.setdefault(frozenset(qs), []).append(k)
        identified = 0
        for t, (v, anchors) in read_vault(d).items():
            qs = frozenset(name[s] for s, _ in anchors)
            identified += len(by_set.get(qs, [])) == 1
        # 別の方法の検算: 持ち物の数 × 種類が表で一意に決まるか
        expect = 0
        for t in self.truth.values():
            for k, vs in t.items():
                if len(by_set[frozenset(kinds[k])]) == 1:
                    expect += len(vs)
        self.assertEqual(identified, expect)
        print(f"\n  X6: 保管庫+辞書で、種類が一意に決まるアイテム {identified} / {self.n_items} ({identified / self.n_items:.0%})")
        text = text_of_vault(d)
        for handle in self.h.values():
            self.assertNotIn(handle, text)                  # 人には結びつかない

    def test_X7_X8_everything(self):
        d = self.steal("vault.db", "linker.db", "lexicon.json", "blobs")
        t0 = time.time()
        vault, rows, lex = read_vault(d), read_linker(d), read_lex(d)
        kind_of = {v: k[len("kind:"):] for k, v in lex.items() if k.startswith("kind:")}
        name = {v: k for k, v in lex.items() if not k.startswith("kind:")}
        got, purposes = {}, {}
        total_bytes = 0
        for r, k, s, t, a in rows:
            kind = kind_of[k]
            v, anchors = vault[t]
            if kind in BLOB_KINDS_E:
                v = rd(os.path.join(d, "blobs", v))
                total_bytes += len(v)
            got.setdefault(r, {}).setdefault(kind, []).append(v)
            purposes[(r, kind)] = sorted(name[x] for x, _ in a)
        t_steal = time.time() - t0
        self.assertEqual(len(got), 100)
        for handle, tr in self.truth.items():
            self.assertEqual({k: sorted(v) for k, v in got[handle].items()},
                             {k: sorted(v) for k, v in tr.items()}, handle)
        some = next(iter(purposes.items()))
        self.assertTrue(some[1] and all(q.startswith("P") for q in some[1]))
        t_exit = self.n_items * 0.2 + total_bytes / 1_000_000
        print(f"\n  X7/X8: 全部盗むと {t_steal:.3f}秒で {self.n_items}個のアイテムを復元。出口を通すと推定 {t_exit:.0f}秒({t_exit / 3600:.2f}時間)。"
              f" 比 {t_exit / max(t_steal, 1e-9):.0f}倍")
        self.assertLess(t_steal * 100, t_exit)

    def test_X9_blobs_only(self):
        d = self.steal("blobs")
        files = os.listdir(os.path.join(d, "blobs"))
        self.assertEqual(len(files), sum(len(v) for t in self.truth.values() for k, v in t.items() if k in BLOB_KINDS_E))
        contents = {f: rd(os.path.join(d, "blobs", f)) for f in files}
        want = {b for t in self.truth.values() for k, v in t.items() if k in BLOB_KINDS_E for b in v}
        self.assertEqual(set(contents.values()), want)      # 中身は全部見える
        listing = "\n".join(files)
        self.assertTrue(all(len(f) == 16 and set(f) <= set("0123456789abcdef") for f in files))
        for handle in self.h.values():
            self.assertNotIn(handle, listing)                 # ファイル名に人は無い
        for name in read_lex(self.steal("lexicon.json")):
            self.assertNotIn(name, listing)                   # ファイル名に種類名・用途名は無い


if __name__ == "__main__":
    unittest.main()
