"""モデルDB: 用途の表(どの用途が、どのアイテムを使ってよいか)を、データベースとして持つ。

これは NattoDB の「システム概要図」で、個人情報は1つも入らない(アイテムの名前と用途の名前と、その対応だけ)。
そのまま公開できる。どんな分野にも使える形で、履歴書モデル(B～E)は、この形の一例。

表:
  meta(key, value)                 モデルの名前、説明、形式の版
  items(id, name, pos, sensitive, blob)   アイテムの種類。sensitive=要配慮、blob=大きなデータ(別の置き場)
  purposes(id, name, pos)          用途
  uses(purpose_id, bean_id, pos)   その用途が使ってよいアイテム(= 同意の範囲)

使い方: ModelDB(path) で開く(なければ作る)。add_item / add_purpose / allow で組み、check() で確かめる。
        template() は取り込みに渡すテンプレート、blob_kinds は Natto(blob_kinds=...) にそのまま渡せる。
コマンド: python3 -m natto_core.modeldb build DIR  (履歴書モデルB～Eを DIR に書き出す)
"""
import contextlib
import os
import sqlite3
import sys

from .core import Template

FORMAT = "1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, name TEXT NOT NULL, pos INTEGER NOT NULL,
    sensitive INTEGER NOT NULL DEFAULT 0, blob INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS purposes(id TEXT PRIMARY KEY, name TEXT NOT NULL, pos INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS uses(purpose_id TEXT NOT NULL, bean_id TEXT NOT NULL, pos INTEGER NOT NULL,
    PRIMARY KEY(purpose_id, bean_id));
"""


class ModelDB:
    def __init__(self, path, name=None, description=None):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        if self.db.execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 0:
            self.db.executemany("INSERT INTO meta VALUES(?,?)",
                                [("format", FORMAT), ("name", name or ""), ("description", description or "")])
            self.db.commit()

    def close(self):
        self.db.commit()
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # --- 組む ---
    def _pos(self, table):
        return self.db.execute(f"SELECT COALESCE(MAX(pos), -1) + 1 FROM {table}").fetchone()[0]

    def add_item(self, id, name, sensitive=False, blob=False):
        if not id or not name:
            raise ValueError("アイテムの id と名前は空にできない")
        try:
            self.db.execute("INSERT INTO items VALUES(?,?,?,?,?)",
                            (id, name, self._pos("items"), int(sensitive), int(blob)))
        except sqlite3.IntegrityError:
            raise ValueError(f"アイテムの id が重複: {id}") from None
        self.db.commit()

    def add_purpose(self, id, name):
        if not id or not name:
            raise ValueError("用途の id と名前は空にできない")
        try:
            self.db.execute("INSERT INTO purposes VALUES(?,?,?)", (id, name, self._pos("purposes")))
        except sqlite3.IntegrityError:
            raise ValueError(f"用途の id が重複: {id}") from None
        self.db.commit()

    def allow(self, purpose_id, bean_ids):
        """その用途が使ってよいアイテムを足す(同意の範囲)。知らない id は ValueError(何も足さない)。"""
        bean_ids = [bean_ids] if isinstance(bean_ids, str) else list(bean_ids)
        if not self.db.execute("SELECT 1 FROM purposes WHERE id=?", (purpose_id,)).fetchone():
            raise ValueError(f"知らない用途: {purpose_id}")
        for b in bean_ids:
            if not self.db.execute("SELECT 1 FROM items WHERE id=?", (b,)).fetchone():
                raise ValueError(f"知らないアイテム: {b}")
        for b in bean_ids:
            self.db.execute("INSERT OR IGNORE INTO uses VALUES(?,?,?)",
                            (purpose_id, b, self.db.execute(
                                "SELECT COALESCE(MAX(pos), -1) + 1 FROM uses WHERE purpose_id=?",
                                (purpose_id,)).fetchone()[0]))
        self.db.commit()

    # --- 読む ---
    @property
    def meta(self):
        return dict(self.db.execute("SELECT key, value FROM meta"))

    @property
    def items(self):
        return {i: n for i, n in self.db.execute("SELECT id, name FROM items ORDER BY pos")}

    @property
    def sensitive(self):
        return [i for (i,) in self.db.execute("SELECT id FROM items WHERE sensitive=1 ORDER BY pos")]

    @property
    def blob_kinds(self):
        return [i for (i,) in self.db.execute("SELECT id FROM items WHERE blob=1 ORDER BY pos")]

    @property
    def purposes(self):
        out = {}
        for i, n in self.db.execute("SELECT id, name FROM purposes ORDER BY pos"):
            out[i] = (n, [b for (b,) in self.db.execute(
                "SELECT bean_id FROM uses WHERE purpose_id=? ORDER BY pos", (i,))])
        return out

    @property
    def need(self):
        return {p: list(b) for p, (_, b) in self.purposes.items()}

    def template(self):
        kinds = {}
        for p, bs in self.need.items():
            for b in bs:
                kinds.setdefault(b, []).append(p)
        return Template(kinds)

    def markdown(self):
        from .models import markdown_table
        return markdown_table(self.items, self.purposes)

    def check(self):
        """表の不整合を、文章で返す(無ければ空)。"""
        bad = []
        items = {i: n for i, n in self.db.execute("SELECT id, name FROM items")}
        purposes = {i: n for i, n in self.db.execute("SELECT id, name FROM purposes")}
        for i, n in items.items():
            if not n.strip():
                bad.append(f"アイテム {i}: 名前が空")
        for i, n in purposes.items():
            if not n.strip():
                bad.append(f"用途 {i}: 名前が空")
        used_b, used_p = set(), set()
        for p, b in self.db.execute("SELECT purpose_id, bean_id FROM uses"):
            if p not in purposes:
                bad.append(f"対応 ({p}, {b}): 知らない用途 {p}")
            else:
                used_p.add(p)
            if b not in items:
                bad.append(f"対応 ({p}, {b}): 知らないアイテム {b}")
            else:
                used_b.add(b)
        for i in items:
            if i not in used_b:
                bad.append(f"アイテム {i}: どの用途にも使われていない(取り込んでも、誰も引けない)")
        for i in purposes:
            if i not in used_p:
                bad.append(f"用途 {i}: 使えるアイテムが無い")
        return bad


def from_dicts(path, name, items, purposes, sensitive=(), blob=(), description=""):
    """models.py の形(items: id->名前、purposes: id->(名前, [アイテム]))から、モデルDBを作る。"""
    if os.path.exists(path):
        os.remove(path)
    with ModelDB(path, name, description) as m:
        for i, n in items.items():
            m.add_item(i, n, sensitive=i in sensitive, blob=i in blob)
        for p, (n, bs) in purposes.items():
            m.add_purpose(p, n)
            m.allow(p, bs)
    return path


def shipped():
    """同梱する履歴書モデル: 名前 -> (アイテム, 用途, 要配慮, 大きなデータ, 説明)。"""
    from . import models as M
    return {
        "modelB": ("履歴書モデルB", M.ITEMS, M.PURPOSES, [], [], "名前・住所・電話・生年月日・口座を意味でばらしたもの"),
        "modelC": ("履歴書モデルC", M.ITEMS_C, {**M.PURPOSES, **M.PURPOSES_C}, [], [], "Bに、職歴・家族・資格・学歴などを足したもの"),
        "modelD": ("履歴書モデルD", M.ITEMS_D, M.PURPOSES_D, M.SENSITIVE, [], "Cに、勤務先・ID・法定の番号・要配慮の情報を足したもの"),
        "modelE": ("履歴書モデルE", M.ITEMS_E, M.PURPOSES_E, M.SENSITIVE, M.BLOB_KINDS_E, "Dに、顔写真・声・指紋などの大きなデータを足したもの"),
    }


def build(directory):
    os.makedirs(directory, exist_ok=True)
    for key, (name, items, purposes, sens, blob, desc) in shipped().items():
        from_dicts(os.path.join(directory, key + ".sqlite"), name, items, purposes, sens, blob, desc)
        with contextlib.closing(sqlite3.connect(os.path.join(directory, key + ".sqlite"))) as _:
            pass
        with ModelDB(os.path.join(directory, key + ".sqlite")) as m:
            with open(os.path.join(directory, key + "_table.md"), "w", encoding="utf-8") as f:
                f.write(f"# {name} 用途の表\n\n{m.markdown()}\n")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "build":
        build(sys.argv[2])
    else:
        print("使い方: python3 -m natto_core.modeldb build DIR")
