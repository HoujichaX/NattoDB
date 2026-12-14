"""記録(監査ログ)。モデルDの100人の上の出口で。

基準(走らせる前に固定。結果を見てから変えない):
 L1 全ての引き出し・照合(空の結果、拒否された照合も)が、1件ちょうど1行。行数 = 呼び出し回数。
    各行に t, op, purpose, who, n, ok, prev, hash がある。拒否された照合は ok が False、n が 0。
 L2 記録の本文に、ペルソナID(100人分)と、個人の値(苗字・名前・県・市区町村・番地・建物名・口座番号・名義カナ・
    個人番号・パスポート番号)が1つも出てこない。
 L3 何も触らなければ verify_audit が True。次の細工は、全て False になる:
    (a) 1行の中身を書き換える (b) 途中の1行を消す (c) 隣り合う2行を入れ替える (d) 途中に偽の行を挿む。
    末尾の数行を切り捨てる細工は、head を渡さないと見つからない(既知の限界。この通りになることを確かめる)。
    head(最後のhash)を別に控えておけば、末尾の切り捨ても False になる。
 L4 出口を作り直して同じファイルに続けても、連鎖が続き、verify_audit が True。
 L5 追記のみ: 呼び出しを続けたあと、それまでのファイルの中身が、1バイトも変わっていない。
 L6 集計: (日, 用途, 誰が) ごとの件数が、テストで実際に呼んだ回数と完全に一致する。合計は行数と一致する。
    日をまたぐ(一日の上限で翌日に繰り越す)呼び出しが、正しい日に数えられる。
 L7 検出力: 記録を書かない出口は L1 に失敗する。ペルソナIDを書く出口は L2 に失敗する。
    連鎖を確かめず、各行の中身のhashだけを確かめる検査(弱い検査)は、L3 の (b) 途中の1行の削除と
    (c) 2行の入れ替えを見逃す。本物の検査は、同じ細工を見つける。
    (※最初に書いた L7 の3つ目は、検査として成り立っていなかったため、実行後に、この形に作り直した。)
 L8 4,000件の呼び出しと記録が、10秒以内。
"""
import json
import os
import shutil
import tempfile
import time
import unittest

from natto_core import audit
from natto_core.exit_rate import ExitRate
import test_exit_rate as R

IDENT = ["N1", "N2", "R3", "R4", "R5", "R6", "K4", "K5", "S3", "Z1"]



def _rd(path, mode="r", encoding=None):
    with open(path, mode, encoding=encoding) if "b" not in mode else open(path, mode) as f:
        return f.read()

class Fx(R.Fx):
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.dir, "audit.jsonl")

    def ex(self, **kw):
        return ExitRate(self.p, R.T0, audit_path=self.log, **kw)

    def lines(self):
        with open(self.log, encoding="utf-8") as f:
            return f.read().splitlines()

    def write(self, lines):
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))

    def run_calls(self, ex, n=100):
        for i, h in enumerate(self.refs()[:n]):
            ex.pull(h, ["P03", "P04", "P06"][i % 3], who=f"user{i % 4}")


class TestAudit(Fx):
    def test_L1_one_line_per_call(self):
        ex = self.ex()
        self.run_calls(ex)
        ex.pull("ps-nobody", "P03", who="x")
        ex.pull(self.h["emp000"], "存在しない用途", who="x")
        ex.find("N1", "山田", "P16", who="y")
        with self.assertRaises(PermissionError):
            ex.find("N1", "山田", "P04", who="y")
        recs = [json.loads(x) for x in self.lines()]
        self.assertEqual(len(recs), 104)
        for r in recs:
            for k in ("t", "op", "purpose", "who", "n", "ok", "prev", "hash"):
                self.assertIn(k, r)
        self.assertEqual((recs[-1]["ok"], recs[-1]["n"], recs[-1]["op"]), (False, 0, "FIND"))
        self.assertEqual(recs[100]["n"], 0)  # 存在しないID

    def test_L2_no_personal_values_or_ids(self):
        ex = self.ex()
        self.run_calls(ex)
        for r in list(self.people)[:30]:
            ex.find("N1", self.people[r]["N1"], "P16", who="y")
        text = _rd(self.log, encoding="utf-8")
        for h in self.h.values():
            self.assertNotIn(h, text)
        for r, b in self.people.items():
            for k in IDENT:
                if k in b:
                    self.assertNotIn(b[k], text, (r, k))

    def test_L3_tamper_detection(self):
        ex = self.ex()
        self.run_calls(ex, 50)
        head = ex.prev
        orig = self.lines()
        self.assertTrue(audit.verify_audit(self.log))
        # (a) 書き換え
        a = list(orig)
        rec = json.loads(a[10]); rec["who"] = "someone_else"; a[10] = json.dumps(rec, ensure_ascii=False)
        self.write(a); self.assertFalse(audit.verify_audit(self.log))
        # (b) 途中の1行を消す
        self.write(orig[:20] + orig[21:]); self.assertFalse(audit.verify_audit(self.log))
        # (c) 隣り合う2行を入れ替える
        c = list(orig); c[30], c[31] = c[31], c[30]
        self.write(c); self.assertFalse(audit.verify_audit(self.log))
        # (d) 偽の行を挿む
        fake = json.dumps({"t": 1.0, "op": "PULL", "purpose": "P03", "who": "x", "n": 1, "ok": True,
                           "prev": json.loads(orig[5])["hash"], "hash": "0" * 64})
        self.write(orig[:6] + [fake] + orig[6:]); self.assertFalse(audit.verify_audit(self.log))
        # 末尾の切り捨て: headが無ければ見つからない(既知の限界)。headがあれば見つかる。
        self.write(orig[:-5])
        self.assertTrue(audit.verify_audit(self.log))
        self.assertFalse(audit.verify_audit(self.log, head=head))
        self.write(orig)
        self.assertTrue(audit.verify_audit(self.log, head=head))

    def test_L4_chain_continues_after_restart(self):
        ex = self.ex()
        self.run_calls(ex, 30)
        ex2 = self.ex()
        self.run_calls(ex2, 30)
        self.assertEqual(len(self.lines()), 60)
        self.assertTrue(audit.verify_audit(self.log, head=ex2.prev))

    def test_L5_append_only(self):
        ex = self.ex()
        self.run_calls(ex, 30)
        before = _rd(self.log, "rb")
        self.run_calls(ex, 30)
        after = _rd(self.log, "rb")
        self.assertTrue(after.startswith(before))
        self.assertGreater(len(after), len(before))

    def test_L6_summary_matches_calls(self):
        ex = self.ex(daily_cap=30)
        expect = {}
        for i, h in enumerate(self.refs()):
            p, w = ["P03", "P04", "P06"][i % 3], f"user{i % 4}"
            ex.pull(h, p, who=w)
            day = i // 30  # 上限30: 30件ごとに翌日へ繰り越す
            expect[(day, p, w)] = expect.get((day, p, w), 0) + 1
        calls, items = audit.summarize(self.log)
        self.assertEqual(dict(calls), expect)
        self.assertEqual(sum(calls.values()), len(self.lines()))
        self.assertTrue(all(v > 0 for v in items.values()))


class TestDetection(Fx):
    def test_L7a_no_log_fails_L1(self):
        class NoLog(ExitRate):
            def _log(self, ev):
                pass
        ex = NoLog(self.p, R.T0, audit_path=self.log)
        self.run_calls(ex, 10)
        self.assertFalse(os.path.exists(self.log) and len(self.lines()) == 10)

    def test_L7b_logging_ids_fails_L2(self):
        class Leaky(ExitRate):
            def pull(self, handle, purpose, who=None):
                self._log({"t": round(self.clock, 3), "op": "PULL", "purpose": purpose, "who": who,
                           "n": 0, "ok": True, "handle": handle})
                return super().pull(handle, purpose, who)
        ex = Leaky(self.p, R.T0, audit_path=self.log)
        self.run_calls(ex, 10)
        text = _rd(self.log, encoding="utf-8")
        self.assertTrue(any(h in text for h in self.h.values()))

    def test_L7c_hash_only_check_misses_deletion_and_swap(self):
        def hash_only(path):  # 弱い検査: 各行の中身とhashが合うかだけを見る
            for line in _rd(path, encoding="utf-8").splitlines():
                rec = json.loads(line)
                h = rec.pop("hash")
                if audit._hash(rec) != h:
                    return False
            return True
        ex = self.ex()
        self.run_calls(ex, 30)
        orig = self.lines()
        deleted = orig[:10] + orig[11:]
        swapped = list(orig); swapped[5], swapped[6] = swapped[6], swapped[5]
        for tampered in (deleted, swapped):
            self.write(tampered)
            self.assertTrue(hash_only(self.log))               # 弱い検査は見逃す
            self.assertFalse(audit.verify_audit(self.log))     # 本物の検査は見つける


class TestSpeed(Fx):
    def test_L8_four_thousand_calls(self):
        ex = self.ex()
        t = time.time()
        refs = self.refs()
        for i in range(4000):
            ex.pull(refs[i % 100], "P03", who="u")
        dt = time.time() - t
        print(f"\n  4,000件の引き出しと記録 {dt:.2f}秒")
        self.assertLess(dt, 10)
        self.assertEqual(len(self.lines()), 4000)
        self.assertTrue(audit.verify_audit(self.log, head=ex.prev))


if __name__ == "__main__":
    unittest.main()
