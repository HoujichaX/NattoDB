"""外の仕組みの模擬。給与の表と評価の表を、IDだけで持つ。個人情報は持たない。"""
import csv
import os
import random

NOTES = ["案件A担当", "案件B担当", "新規開拓", "既存顧客対応", "社内システム保守"]


def build(dir_, handles, seed=7):
    rnd = random.Random(seed)
    os.makedirs(dir_, exist_ok=True)
    salary = {}
    with open(os.path.join(dir_, "salary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "month", "amount"])
        for r, h in handles.items():
            base = rnd.randint(20, 60) * 10000
            for m in range(1, 13):
                amt = base + rnd.randint(0, 9) * 1000
                salary[(r, f"2026-{m:02d}")] = amt
                w.writerow([h, f"2026-{m:02d}", amt])
    with open(os.path.join(dir_, "review.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "period", "score", "note"])
        for r, h in handles.items():
            for per in ("2026-H1", "2026-H2"):
                w.writerow([h, per, rnd.randint(1, 5), rnd.choice(NOTES)])
    return salary


def read_salary(dir_, month):
    with open(os.path.join(dir_, "salary.csv"), encoding="utf-8") as f:
        return [(row["id"], int(row["amount"])) for row in csv.DictReader(f) if row["month"] == month]


def all_text(dir_):
    out = ""
    for fn in sorted(os.listdir(dir_)):
        with open(os.path.join(dir_, fn), encoding="utf-8") as f:
            out += f.read()
    return out
