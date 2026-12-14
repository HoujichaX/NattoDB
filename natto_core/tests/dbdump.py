"""データベースの中身を文字列にして返す。生のバイト列を短い文字で探すと、内部構造と偶然一致するため。"""


def dump(db):
    db.commit()
    out = []
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        for row in db.execute(f"SELECT * FROM {name}").fetchall():
            out.append("|".join(str(x) for x in row))
    return "\n".join(out)
