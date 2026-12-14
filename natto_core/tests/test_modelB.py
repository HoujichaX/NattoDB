"""履歴書モデルB(名前・住所・電話・生年月日・口座)で、100人の会社の確認。

基準(走らせる前に固定。結果を見てから変えない):
 B1 100人 × 15用途で、引いた結果が期待と完全一致(余計なアイテムも、足りないアイテムも無い)。
    期待は、人ごとの元データと、用途の表 NEED から作る。
    ※テンプレートは NEED の逆引きで作るので、NEED(表)そのものの書き間違えは、このテストでは見つからない。
 B2 同姓同名・同住所・同じ電話の頭などが重なっても、混ざらない(B1 に含まれる)。
 B3 名指しの確認(表の見落としを人の目で防ぐ):
    面接連絡/安否確認は住所・生年月日・口座を返さない。
    給与振込は電話・住所・生年月日を返さない。
    誕生日祝いは年(D2)を返さない。
    年代集計は D1 だけ。地域集計は R2、R3 だけ。
 B4 10人分の「年賀状」を取り消すと、その10人のその用途だけ空。他は変わらない。
 B5 閉じて開き直しても結果が同じ。
 B6 保管庫と対応表のファイルに、用途名・種類の名前・社員番号が出ない(語彙表にだけある)。
 B7 検出力: アイテムの場所の入れ替え、アイテム側のアンカー落としは、B1 が必ず失敗する。
 B8 100人の取り込みと全員×全用途の引き出しが、合10秒以内。
"""
import calendar
import os
import random
import shutil
import tempfile
import time
import unittest

from dbdump import dump
from natto_core import Natto, WAIT
from natto_core.models import NEED, ITEMS, PURPOSES, template_from_need, markdown_table

TEMPLATE = template_from_need()
T0 = 3_000_000
N = 100

PREFS = [("北海道", "札幌市", "北海道"), ("宮城県", "仙台市", "東北"), ("東京都", "港区", "関東"),
         ("東京都", "世田谷区", "関東"), ("神奈川県", "横浜市", "関東"), ("愛知県", "名古屋市", "中部"),
         ("大阪府", "大阪市", "近畸"), ("京都府", "京都市", "近畸"), ("広島県", "広島市", "中国"),
         ("福岡県", "福岡市", "九州")]
SUR = {"山田": "ヤマダ", "佐藤": "サトウ", "鈴木": "スズキ", "高橋": "タカハシ", "田中": "タナカ",
       "伊藤": "イトウ", "渡辺": "ワタナベ", "中村": "ナカムラ", "小林": "コバヤシ", "加藤": "カトウ"}
GIV = {"太郎": "タロウ", "花子": "ハナコ", "一郎": "イチロウ", "美咲": "ミサキ", "健": "ケン",
       "愛": "アイ", "翔": "ショウ", "結衣": "ユイ", "大輔": "ダイスケ", "真由": "マユ"}
BANKS = ["0001", "0005", "0009", "0010", "0017", "0033", "0149", "9900"]
AREA = [("03", 4, 4), ("06", 4, 4), ("045", 3, 4), ("052", 3, 4), ("011", 3, 4)]


def digits(rnd, n):
    return "".join(str(rnd.randint(0, 9)) for _ in range(n))


def make_people(seed=1):
    rnd = random.Random(seed)
    people = {}
    for i in range(N):
        pref, city, region = rnd.choice(PREFS)
        sur, giv = rnd.choice(list(SUR)), rnd.choice(list(GIV))
        b = {"N1": sur, "N2": giv, "R1": "日本", "R2": region, "R3": pref, "R4": city,
             "R5": f"{rnd.randint(1, 9)}-{rnd.randint(1, 30)}-{rnd.randint(1, 20)}"}
        if rnd.random() < 0.4:
            b["R6"] = f"ハイツ{rnd.randint(1, 9)}{rnd.randint(1, 9):02d}"
        if rnd.random() < 0.7:
            b["T1"] = rnd.choice(["090", "080", "070"])
            b["T2"], b["T3"] = digits(rnd, 4), digits(rnd, 4)
        else:
            a, m, t = rnd.choice(AREA)
            b["T1"], b["T2"], b["T3"] = a, digits(rnd, m), digits(rnd, t)
        y, mo = rnd.randint(1960, 2003), rnd.randint(1, 12)
        d = rnd.randint(1, calendar.monthrange(y, mo)[1])
        b.update({"D1": f"{y // 10 * 10}年代", "D2": str(y), "D3": str(mo), "D4": str(d)})
        b.update({"K1": rnd.choice(BANKS), "K2": digits(rnd, 3), "K3": rnd.choice(["普通", "当座"]),
                  "K4": digits(rnd, 7), "K5": SUR[sur] + " " + GIV[giv]})
        people[f"emp{i:03d}"] = b
    for a, c in (("emp010", "emp011"), ("emp020", "emp021"), ("emp030", "emp031")):  # 同姓同名
        for k in ("N1", "N2", "K5"):
            people[c][k] = people[a][k]
    for a, c in (("emp040", "emp041"), ("emp050", "emp051"), ("emp060", "emp061"),
                 ("emp070", "emp071"), ("emp080", "emp081")):  # 家族: 同住所
        for k in ("R1", "R2", "R3", "R4", "R5"):
            people[c][k] = people[a][k]
        if "R6" in people[a]:
            people[c]["R6"] = people[a]["R6"]
        else:
            people[c].pop("R6", None)
    return people


def expected(people, ref, purpose):
    return {k: people[ref][k] for k in NEED[purpose] if k in people[ref]}


def pull1(n, ref, purpose, now):
    return {k: v[0] for k, v in n.pull(ref, purpose, now).items()}


def mismatches(n, people, now, skip=()):
    return [(r, p) for r in people for p in NEED
            if (r, p) not in skip and pull1(n, r, p, now) != expected(people, r, p)]


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.people = make_people()
        self.n = Natto(self.dir)
        t = time.time()
        for r, b in self.people.items():
            self.n.put(r, b, TEMPLATE, T0)
        self.t_put = time.time() - t

    def tearDown(self):
        self.n.close()
        shutil.rmtree(self.dir)


class TestModelB(Base):
    def test_B1_B2_everyone_every_purpose(self):
        self.assertEqual(mismatches(self.n, self.people, T0), [])

    def test_B3_named_checks(self):
        for r in self.people:
            for p in ("P01", "P12"):
                got = pull1(self.n, r, p, T0)
                self.assertFalse({k for k in got if k[0] in "RDK"}, (r, p))
            got = pull1(self.n, r, "P04", T0)
            self.assertFalse({k for k in got if k[0] in "TRD"}, r)
            self.assertNotIn("D2", pull1(self.n, r, "P10", T0))
            self.assertEqual(list(pull1(self.n, r, "P11", T0)), ["D1"])
            self.assertEqual(sorted(pull1(self.n, r, "P08", T0)), ["R2", "R3"])

    def test_B4_revoke_ten(self):
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        for r in refs:
            self.n.revoke(r, "P06")
        skip = {(r, "P06") for r in refs}
        self.assertEqual(mismatches(self.n, self.people, T0, skip=skip), [])
        for r in refs:
            self.assertEqual(self.n.pull(r, "P06", T0), {})

    def test_B5_reopen(self):
        before = {(r, p): pull1(self.n, r, p, T0) for r in self.people for p in NEED}
        self.n.close()
        self.n = Natto(self.dir)
        after = {(r, p): pull1(self.n, r, p, T0) for r in self.people for p in NEED}
        self.assertEqual(before, after)

    def test_B6_files_hold_no_names(self):
        vault, linker = dump(self.n.vault.db), dump(self.n.linker.db)
        words = list(NEED) + list(ITEMS) + [name for name, _ in PURPOSES.values()]
        for w in words:
            self.assertNotIn(w, vault, ("vault", w))
            self.assertNotIn(w, linker, ("linker", w))
        self.assertNotIn("emp000", vault)
        self.assertIn("emp000", linker)

    def test_B8_speed(self):
        t = time.time()
        for r in self.people:
            for p in NEED:
                self.n.pull(r, p, T0)
        t_pull = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED)}用途の引き出し {t_pull:.2f}秒")
        self.assertLess(self.t_put, 10)
        self.assertLess(t_pull, 10)


class TestDetection(Base):
    def test_swap_tokens_detected(self):
        nm = self.n.kind_name
        r0 = {nm(k): (s, t) for k, s, t, la in self.n.linker.rows("emp000")}
        r1 = {nm(k): (s, t) for k, s, t, la in self.n.linker.rows("emp001")}
        k = next(k for k in r0 if k in r1 and self.people["emp000"][k] != self.people["emp001"][k])
        ks = self.n.kind_sym(k)
        db = self.n.linker.db
        db.execute("UPDATE links SET token=? WHERE ref='emp000' AND kind=?", (r1[k][1], ks))
        db.execute("UPDATE links SET token=? WHERE ref='emp001' AND kind=?", (r0[k][1], ks))
        db.commit()
        self.assertNotEqual(mismatches(self.n, self.people, T0), [])

    def test_drop_vault_anchor_detected(self):
        sym = self.n.lex.symbol("P10")
        tok = next(t for k, s, t, la in self.n.linker.rows("emp005") if self.n.kind_name(k) == "D3")
        v, a = self.n.vault.get(tok)
        self.n.vault.set_anchors(tok, [x for x in a if x[0] != sym])
        self.n.vault.commit()
        self.assertNotEqual(mismatches(self.n, self.people, T0), [])


class TestTable(unittest.TestCase):
    def test_table_renders(self):
        t = markdown_table()
        self.assertEqual(t.count("\n"), len(ITEMS) + 1)


if __name__ == "__main__":
    unittest.main()
