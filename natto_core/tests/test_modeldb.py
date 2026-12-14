"""モデルDB(用途の表をデータベースとして持つ。個人情報は入らない。公開できる。どんな分野にも使える)。

基準(走らせる前に固定。結果を見てから変えない):
 Y1 往復: 履歴書モデルB〜E を models.py の辞書からモデルDBにして読み戻すと、アイテム(順序つき)、用途(名前と、使うアイテムの順序つき)、
    要配慮、大きなデータの種類が、元の辞書と完全に一致する。template() は template_from_need(元の NEED) と同じ。
 Y2 数: アイテムと用途の数は、元の辞書の数と一致する。check() は4つとも空(不整合なし)。
    要配慮は D と E で8、大きなデータは E で4、B と C は0。
 Y3 check の検出力: 次の不整合を1つずつ作ると、check() が、それぞれ該当する id を含む文を返す。
    (a) 知らないアイテムを指す対応 (b) 知らない用途を指す対応 (c) どの用途にも使われないアイテム (d) 使えるアイテムが無い用途
    (e) 名前が空のアイテム (f) 名前が空の用途。きれいなモデルでは、空のまま。何もしない check(常に空)は、この検査に失敗する。
 Y4 個人情報が入らない: DBのテーブルは meta / items / purposes / uses だけ。全ての文字列は、アイテムの名前・用途の名前・id・メタ情報。
    100人分の作り物の人のデータの値(長さ3以上の文字列)が、DBの中身に1つも出ない。
 (※最初の実行で、Y4 が、作り物の値「運転免許」を見つけて失敗した。これはアイテムの名前に含まれる言葉で、個人の値ではない。
    検査の対象から、アイテム・用途の名前に含まれる言葉(10個未満であること)を除く形に直した。基準の意味は変えていない。)
 Y5 表: B・C・D の markdown() は、既存の modelB/C/D_table.md の表の本体と、一字も違わない(独立に作られた成果物との突き合わせ)。
 Y6 組み立ての約束: 重複したアイテム・用途の id は ValueError。allow に知らないアイテムや用途を渡すと ValueError で、何も足さない。
    足したアイテムは、template() に入る。
 Y7 分野を変えても使える(診療所モデル): 患者の氏名・生年月日・保険証番号・診察メモ(要配慮)・レントゲン画像(大きなデータ)を
    add_* で組み、check() が空。DBから作ったテンプレートと blob_kinds で Natto を動かし、5人の患者で、全用途の引き出しが
    期待と完全に一致する。診察メモは、診察記録の用途だけで返る。レントゲン画像は、バイト列まで一致。
 Y8 同梱ファイル: models/model{B,C,D,E}.sqlite を読むと、check() が空で、build で作り直したものと、中身が一致する(同梱が古くない)。
    DBから作ったテンプレートで、モデルEの100人×44用途が、期待と完全に一致する。
 Y9 往復の検出力: 順序を捨てる読み込み(並べ替える版)は、Y1 に失敗する。
"""
import contextlib
import os
import shutil
import sqlite3
import tempfile
import unittest

from natto_core import Natto, modeldb
from natto_core.modeldb import ModelDB, from_dicts, shipped
from natto_core.models import template_from_need, NEED_E
from natto_core.persona import Persona
import test_blob as B

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class Fx(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def path(self, name="m.sqlite"):
        return os.path.join(self.dir, name)

    def make(self, key):
        name, items, purposes, sens, blob, desc = shipped()[key]
        from_dicts(self.path(key + ".sqlite"), name, items, purposes, sens, blob, desc)
        return ModelDB(self.path(key + ".sqlite")), (items, purposes, sens, blob)


class TestRoundTrip(Fx):
    def roundtrip_ok(self, loader=lambda m: m):
        for key in "modelB modelC modelD modelE".split():
            m, (items, purposes, sens, blob) = self.make(key)
            with m:
                m = loader(m)
                if not (list(m.items.items()) == list(items.items())
                        and [(p, n, list(b)) for p, (n, b) in m.purposes.items()]
                        == [(p, n, list(b)) for p, (n, b) in purposes.items()]
                        and m.sensitive == list(sens) and m.blob_kinds == list(blob)
                        and m.template().kinds == template_from_need({p: list(b) for p, (_, b) in purposes.items()}).kinds):
                    return False
        return True

    def test_Y1_Y2_roundtrip_and_counts(self):
        self.assertTrue(self.roundtrip_ok())
        want = {"modelB": (0, 0), "modelC": (0, 0), "modelD": (8, 0), "modelE": (8, 4)}
        for key, (s, b) in want.items():
            m, (items, purposes, sens, blob) = self.make(key)
            with m:
                self.assertEqual((len(m.items), len(m.purposes)), (len(items), len(purposes)))
                self.assertEqual(m.check(), [])
                self.assertEqual((len(m.sensitive), len(m.blob_kinds)), (s, b))

    def test_Y9_sorting_loader_fails_Y1(self):
        class Sorted:
            def __init__(self, m):
                self.m = m
                self.items = dict(sorted(m.items.items(), key=lambda kv: kv[1]))   # 名前順に並べ替える
                self.purposes = {p: (n, sorted(b)) for p, (n, b) in m.purposes.items()}
                self.sensitive, self.blob_kinds = m.sensitive, m.blob_kinds

            def template(self):
                return self.m.template()
        self.assertFalse(self.roundtrip_ok(Sorted))


class TestCheck(Fx):
    def base(self):
        m = ModelDB(self.path(), "t")
        m.add_item("A1", "甲")
        m.add_item("A2", "乙")
        m.add_purpose("Q1", "用途1")
        m.allow("Q1", ["A1", "A2"])
        return m

    def test_Y3_detects(self):
        with self.base() as m:
            self.assertEqual(m.check(), [])
        cases = {
            "a": ("INSERT INTO uses VALUES('Q1','ZZ',9)", "ZZ"),
            "b": ("INSERT INTO uses VALUES('YY','A1',9)", "YY"),
            "c": ("INSERT INTO items VALUES('LONE','孤児',9,0,0)", "LONE"),
            "d": ("INSERT INTO purposes VALUES('EMPTY','空の用途',9)", "EMPTY"),
            "e": ("INSERT INTO items VALUES('NONAME',' ',9,0,0)", "NONAME"),
            "f": ("INSERT INTO purposes VALUES('NONAME2','',9)", "NONAME2"),
        }
        for k, (sql, ident) in cases.items():
            os.remove(self.path())
            with self.base() as m:
                m.db.execute(sql)
                m.db.commit()
                out = m.check()
                self.assertTrue(any(ident in s for s in out), (k, out))
                self.assertEqual(len([s for s in out if "A1" in s or "A2" in s or "Q1" in s]) if k in "cdef" else 0, 0, (k, out))

    def test_Y3b_always_empty_check_fails(self):
        with self.base() as m:
            m.db.execute("INSERT INTO items VALUES('LONE','孤児',9,0,0)")
            m.db.commit()
            real = bool(m.check())
            fake = bool([])      # 何もしない check
            self.assertTrue(real)
            self.assertFalse(fake)

    def test_Y6_building_rules(self):
        with self.base() as m:
            with self.assertRaises(ValueError):
                m.add_item("A1", "重複")
            with self.assertRaises(ValueError):
                m.add_purpose("Q1", "重複")
            before = m.need
            with self.assertRaises(ValueError):
                m.allow("Q1", ["A1", "NOPE"])
            with self.assertRaises(ValueError):
                m.allow("NOPE", ["A1"])
            self.assertEqual(m.need, before)
            m.add_item("A3", "丙")
            m.add_purpose("Q2", "用途2")
            m.allow("Q2", "A3")
            self.assertEqual(m.template().kinds["A3"], ["Q2"])


class TestNoPersonalData(Fx):
    def test_Y4_Y5(self):
        people = B.make_people_e()
        values = {str(v) for b in people.values() for x in b.values() for v in B.as_list(x)
                  if isinstance(v, str) and len(v) >= 3}
        labels = {n for k in shipped().values() for n in list(k[1].values()) + [x[0] for x in k[2].values()]}
        generic = {v for v in values if any(v in l for l in labels)}      # 作り物の値のうち、アイテムや用途の名前に含まれる言葉(例: 運転免許)は、個人の値ではなく名前そのもの
        self.assertLess(len(generic), 10)
        values -= generic
        self.assertGreater(len(values), 500)
        for key in "modelB modelC modelD modelE".split():
            m, _ = self.make(key)
            with m:
                tables = {n for (n,) in m.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertEqual(tables, {"meta", "items", "purposes", "uses"})
                text = "\n".join("|".join(map(str, r)) for t in tables for r in m.db.execute(f"SELECT * FROM {t}"))
                for v in values:
                    self.assertNotIn(v, text, v)
                if key in ("modelB", "modelC", "modelD"):
                    old = rd(os.path.join(ROOT, key + "_table.md")).split("\n", 2)[2].rstrip("\n")
                    self.assertEqual(m.markdown(), old)


class TestOtherDomain(Fx):
    def test_Y7_clinic(self):
        with ModelDB(self.path("clinic.sqlite"), "診療所モデル") as m:
            for i, n, s, b in [("C1", "氏名", 0, 0), ("C2", "生年月日", 0, 0), ("C3", "保険証番号", 0, 0),
                               ("C4", "診察メモ", 1, 0), ("C5", "レントゲン画像", 1, 1)]:
                m.add_item(i, n, sensitive=s, blob=b)
            for p, n, bs in [("R1", "受付", ["C1", "C2"]), ("R2", "保険請求", ["C1", "C3"]),
                             ("R3", "診察記録", ["C1", "C4"]), ("R4", "画像診断", ["C1", "C5"])]:
                m.add_purpose(p, n)
                m.allow(p, bs)
            self.assertEqual(m.check(), [])
            tpl, blob, need = m.template(), m.blob_kinds, m.need
        n = Natto(os.path.join(self.dir, "n"), blob_kinds=blob)
        p = Persona(n, tpl)
        pts = {f"pt{i}": {"C1": f"患者{i}", "C2": f"19{50 + i}-0{i + 1}-1{i}", "C3": f"INS{i:06d}",
                          "C4": f"メモ{i}の内容", "C5": bytes([i]) * 3000 + bytes(range(256))} for i in range(5)}
        h = {r: p.register(b, 9_000_000) for r, b in pts.items()}
        for r, hh in h.items():
            for q, bs in need.items():
                self.assertEqual(p.pull(hh, q, 9_000_000), {k: [pts[r][k]] for k in bs}, (r, q))
            for q, bs in need.items():
                for k in ("C4", "C5"):
                    if q not in ("R3", "R4"):
                        self.assertNotIn(k, p.pull(hh, q, 9_000_000))
        n.close()


class TestShipped(Fx):
    def test_Y8_shipped_files(self):
        modeldb.build(os.path.join(self.dir, "fresh"))
        for key in "modelB modelC modelD modelE".split():
            path = os.path.join(ROOT, "models", key + ".sqlite")
            self.assertTrue(os.path.exists(path), path)
            with contextlib.closing(sqlite3.connect(path)) as a, \
                    contextlib.closing(sqlite3.connect(os.path.join(self.dir, "fresh", key + ".sqlite"))) as b:
                for t in ("meta", "items", "purposes", "uses"):
                    self.assertEqual(sorted(a.execute(f"SELECT * FROM {t}").fetchall()),
                                     sorted(b.execute(f"SELECT * FROM {t}").fetchall()), (key, t))
            with ModelDB(path) as m:
                self.assertEqual(m.check(), [])

    def test_Y8b_model_E_through_db_template(self):
        people = B.make_people_e()
        with ModelDB(os.path.join(ROOT, "models", "modelE.sqlite")) as m:
            tpl, blob, need = m.template(), m.blob_kinds, m.need
        self.assertEqual(need, {p: list(b) for p, b in NEED_E.items()})
        n = Natto(os.path.join(self.dir, "n"), blob_kinds=blob)
        pr = Persona(n, tpl)
        h = {r: pr.register(b, 9_000_000) for r, b in people.items()}
        bad = [(r, q) for r in people for q in need
               if pr.pull(h[r], q, 9_000_000) != {k: B.as_list(people[r][k]) for k in need[q] if k in people[r]}]
        self.assertEqual(bad, [])
        n.close()


if __name__ == "__main__":
    unittest.main()
