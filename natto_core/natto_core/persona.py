"""ペルソナモデル。核は変えない。

ペルソナ本体(給与・評価・業務履歴)はNattoDBの外にあり、ペルソナIDだけで仕事を進める。
ペルソナIDは、ただのIDの一つ。NattoDBの側は、そのIDで本人のアイテムを引く(用途の範囲だけ)。
名乗りからペルソナIDを探す照合(find)は、照合用の用途が付いたアイテムにだけ使え、IDだけを返す。
"""
import json
import secrets

from .core import _active

LOOKUP_PURPOSES = {"P16"}  # 値からペルソナを探してよい用途


class Persona:
    def __init__(self, natto, template):
        self.n = natto
        self.template = template

    # --- 鍵の発行 ---
    def new_handle(self):
        return "ps-" + secrets.token_hex(16)

    # --- 取り込み・引き出し・取り消し・付け足し ---
    def register(self, items, now=None):
        """IDを発行して、アイテムを登録する。IDは外の仕組みのキーになる。"""
        h = self.new_handle()
        self.put(h, items, now)
        return h

    def put(self, handle, items, now=None):
        self.n.put(handle, items, self.template, now)

    def pull(self, handle, purpose, now=None):
        return self.n.pull(handle, purpose, now)

    def revoke(self, handle, purpose, erase=False):
        return self.n.revoke(handle, purpose, erase=erase)

    def sweep(self, handle=None, limit=None):
        return self.n.sweep(handle, limit=limit)

    def narrow(self, handle, kind, purpose):
        self.n.narrow(handle, kind, purpose)

    def widen(self, handle, kind, purpose, now=None, side="both"):
        self.n.widen(handle, kind, purpose, now, side=side)

    # --- 現実からペルソナへ(名乗りから探す)。返すのはペルソナIDだけ ---
    def find(self, kind, value, purpose, now=None):
        if purpose not in LOOKUP_PURPOSES:
            raise PermissionError("この用途では、値からペルソナを探せない")
        now = self.n._now(now)
        sym = self.n.lex.symbol(purpose)
        ksym = self.n.kind_sym(kind)
        if sym is None or ksym is None:
            return []
        found = set()
        for token, anchors in self.n.vault.db.execute(
                "SELECT token, anchors FROM items WHERE value=?", (value,)).fetchall():
            if not _active([tuple(a) for a in json.loads(anchors)], sym, now):
                continue
            for ref, k, la in self.n.linker.db.execute(
                    "SELECT ref, kind, anchors FROM links WHERE token=?", (token,)).fetchall():
                if k == ksym and _active([tuple(a) for a in json.loads(la)], sym, now):
                    found.add(ref)
        return sorted(found)
