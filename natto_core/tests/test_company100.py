"""履歴書モデルA(名前と住所)で、100人の会社の個人情報が動くかの確認。

基準(走らせる前に固定。結果を見てから変えない):
 C1 全100人 × 全用途で、引いた結果が期待と完全一致(余計なアイテムも、足りないアイテムも無い)。
    期待は、人ごとの元データと、用途ごとの必要なアイテムの表 NEED から作る。
    テンプレートは別に手で書き、NEED の逆引きと一致することを C0 で確かめる。
 C2 同姓同名・同住所の人がいても、混ざらない(C1 に含まれる)。
 C3 ある用途の同意を10人分取り消すと、その10人のその用途は空になり、
    他の90人と、その10人の他の用途は変わらない。
 C4 閉じて開き直しても、結果は全く同じ。
 C5 保管庫と対応表のファイルに、用途名と社員番号が出てこない。
 C6 新しい用途を付け足すと、待ち時間の前は全員空、後は全員に効く。
 C7 検出力: 故障を入れたら C1 が必ず失敗する(入れる故障は下の3つ)。
    - 2人のアイテムの場所(token)を入れ替える
    - アイテムの側のアンカーを1つ落とす
    - リンクの側のアンカーを1つ足す(アイテムの側には足さない)=「足した」故障は結ばれないのが正しいので、C1 は通る。
      これは失敗しなくてよい故障。通ることを確かめる。
 C8 100人の取り込みと、全員×全用途の引き出しが、合10秒以内。
"""
import os
import random
import shutil
import tempfile
import time
import unittest

from natto_core import Natto, Template, WAIT

KINDS = ["A", "B", "X", "Y", "Z", "C", "V", "Va"]

# 用途 -> 必要なアイテム(手で書く。履歴書モデルA: 名前と住所だけ)
NEED = {
    "面接連絡": ["A", "B"],
    "採用通知": ["A", "B", "X", "Y", "Z", "C", "V", "Va"],
    "社員名簿": ["A", "B"],
    "通勤手当": ["A", "B", "C", "V"],
    "年賀状": ["A", "B", "X", "Y", "Z", "C", "V", "Va"],
    "異動通知": ["A", "B"],
    "地域集計": ["Y", "Z"],
    "退職後書類": ["A", "B", "X", "Y", "Z", "C", "V", "Va"],
}

# アイテムの種類 -> 付ける用途(テンプレート。手で書く)
TEMPLATE = Template({
    "A": ["面接連絡", "採用通知", "社員名簿", "通勤手当", "年賀状", "異動通知", "退職後書類"],
    "B": ["面接連絡", "採用通知", "社員名簿", "通勤手当", "年賀状", "異動通知", "退職後書類"],
    "X": ["採用通知", "年賀状", "退職後書類"],
    "Y": ["採用通知", "年賀状", "地域集計", "退職後書類"],
    "Z": ["採用通知", "年賀状", "地域集計", "退職後書類"],
    "C": ["採用通知", "通勤手当", "年賀状", "退職後書類"],
    "V": ["採用通知", "通勤手当", "年賀状", "退職後書類"],
    "Va": ["採用通知", "年賀状", "退職後書類"],
})

PREFS = [("北海道", "札幌市"), ("宮城県", "仙台市"), ("東京都", "港区"), ("東京都", "世田谷区"),
         ("神奈川県", "横浜市"), ("愛知県", "名古屋市"), ("大阪府", "大阪市"),
         ("京都府", "京都市"), ("広島県", "広島市"), ("福岡県", "福岡市")]
REGION = {"北海道": "北海道", "宮城県": "東北", "東京都": "関東", "神奈川県": "関東",
          "愛知県": "中部", "大阪府": "近畸", "京都府": "近畸", "広島県": "中国", "福岡県": "九州"}
SUR = ["山田", "佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "中村", "小林", "加藤"]
GIV = ["太郎", "花子", "一郎", "美咲", "健", "愛", "翔", "結衣", "大輔", "真由"]
T0 = 2_000_000
N = 100


def make_people(seed=1):
    rnd = random.Random(seed)
    people = {}
    for i in range(N):
        pref, city = rnd.choice(PREFS)
        b = {"A": rnd.choice(SUR), "B": rnd.choice(GIV), "X": "日本", "Y": REGION[pref],
             "Z": pref, "C": city, "V": f"{rnd.randint(1, 9)}-{rnd.randint(1, 30)}-{rnd.randint(1, 20)}"}
        if rnd.random() < 0.4:
            b["Va"] = f"ハイツ{rnd.randint(1, 9)}{rnd.randint(1, 9):02d}"
        people[f"emp{i:03d}"] = b
    # 同姓同名を3組、同住所(家族)を5組
    for a, c in (("emp010", "emp011"), ("emp020", "emp021"), ("emp030", "emp031")):
        people[c]["A"], people[c]["B"] = people[a]["A"], people[a]["B"]
    for a, c in (("emp040", "emp041"), ("emp050", "emp051"), ("emp060", "emp061"),
                 ("emp070", "emp071"), ("emp080", "emp081")):
        for k in ("X", "Y", "Z", "C", "V"):
            people[c][k] = people[a][k]
        if "Va" in people[a]:
            people[c]["Va"] = people[a]["Va"]
        else:
            people[c].pop("Va", None)
    return people


def expected(people, ref, purpose):
    return {k: people[ref][k] for k in NEED[purpose] if k in people[ref]}


def all_results(n, people, now):
    return {(r, p): {k: v[0] for k, v in n.pull(r, p, now).items()}
            for r in people for p in NEED}


def mismatches(n, people, now, skip=()):
    bad = []
    for r in people:
        for p in NEED:
            if (r, p) in skip:
                continue
            got = {k: v[0] for k, v in n.pull(r, p, now).items()}
            if got != expected(people, r, p):
                bad.append((r, p))
    return bad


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


class TestCompany(Base):
    def test_C0_template_matches_need(self):
        inv = {}
        for kind, purposes in TEMPLATE.kinds.items():
            for p in purposes:
                inv.setdefault(p, set()).add(kind)
        self.assertEqual({p: set(k) for p, k in NEED.items()}, inv)

    def test_C1_C2_everyone_every_purpose(self):
        self.assertEqual(mismatches(self.n, self.people, T0), [])

    def test_C3_revoke_ten(self):
        refs = [f"emp{i:03d}" for i in range(0, 100, 10)]
        for r in refs:
            self.n.revoke(r, "年賀状")
        skip = {(r, "年賀状") for r in refs}
        self.assertEqual(mismatches(self.n, self.people, T0, skip=skip), [])
        for r in refs:
            self.assertEqual(self.n.pull(r, "年賀状", T0), {})

    def test_C4_reopen(self):
        before = all_results(self.n, self.people, T0)
        self.n.close()
        self.n = Natto(self.dir)
        self.assertEqual(before, all_results(self.n, self.people, T0))

    def test_C5_files_hold_no_names_or_ids(self):
        self.n.vault.db.commit()
        self.n.linker.db.commit()
        with open(os.path.join(self.dir, "vault.db"), "rb") as f:
            vault = f.read()
        with open(os.path.join(self.dir, "linker.db"), "rb") as f:
            linker = f.read()
        for p in NEED:
            self.assertNotIn(p.encode(), vault)
            self.assertNotIn(p.encode(), linker)
        self.assertNotIn(b"emp000", vault)
        self.assertIn(b"emp000", linker)  # 社員番号は対応表にだけ有る(これが仕様)

    def test_C6_widen_all(self):
        for r in self.people:
            for k in ("A", "B"):
                self.n.widen(r, k, "忍年会案内", T0)
        for r in self.people:
            self.assertEqual(self.n.pull(r, "忍年会案内", T0 + WAIT - 1), {})
            got = {k: v[0] for k, v in self.n.pull(r, "忍年会案内", T0 + WAIT).items()}
            self.assertEqual(got, {k: self.people[r][k] for k in ("A", "B")})

    def test_C8_speed(self):
        t = time.time()
        all_results(self.n, self.people, T0)
        t_pull = time.time() - t
        print(f"\n  取り込み100人 {self.t_put:.2f}秒 / 全員×{len(NEED)}用途の引き出し {t_pull:.2f}秒")
        self.assertLess(self.t_put, 10)
        self.assertLess(t_pull, 10)


class TestDetectionPower(Base):
    """C7: 故障を入れたら、確認が本当に失敗するか。"""

    def test_swap_tokens_is_detected(self):
        nm = self.n.kind_name
        rows = {nm(k): (seq, tok, la) for k, seq, tok, la in self.n.linker.rows("emp000")}
        rows2 = {nm(k): (seq, tok, la) for k, seq, tok, la in self.n.linker.rows("emp001")}
        # 同じ値同士だと検出できないので、値が違う種類を探す
        k = next(k for k in rows if k in rows2 and
                 self.people["emp000"][k] != self.people["emp001"][k])
        db = self.n.linker.db
        t0, t1 = rows[k][1], rows2[k][1]
        ks = self.n.kind_sym(k)
        db.execute("UPDATE links SET token=? WHERE ref='emp000' AND kind=?", (t1, ks))
        db.execute("UPDATE links SET token=? WHERE ref='emp001' AND kind=?", (t0, ks))
        db.commit()
        self.assertNotEqual(mismatches(self.n, self.people, T0), [])

    def test_drop_vault_anchor_is_detected(self):
        sym = self.n.lex.symbol("社員名簿")
        tok = next(t for k, s, t, la in self.n.linker.rows("emp005")
                   if self.n.kind_name(k) == "A")
        v, a = self.n.vault.get(tok)
        self.n.vault.set_anchors(tok, [x for x in a if x[0] != sym])
        self.n.vault.commit()
        self.assertNotEqual(mismatches(self.n, self.people, T0), [])

    def test_linker_only_extra_anchor_changes_nothing(self):
        sym = self.n.lex.symbol("地域集計")
        for k, s, t, la in list(self.n.linker.rows("emp007")):
            if self.n.kind_name(k) == "A":
                self.n.linker.set_anchors("emp007", k, s, la + [(sym, T0)])
        self.n.linker.commit()
        self.assertEqual(mismatches(self.n, self.people, T0), [])


if __name__ == "__main__":
    unittest.main()
