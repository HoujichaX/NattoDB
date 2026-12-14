"""大きなデータ(画像・音声・身体の特徴)の置き場。丸ごと、別の置き場に置く。

- 1つのデータ = 1つのファイル。名前は乱数(16桁の16進)。中身はそのままのバイト列で、見出しも付けない。
- 置き場は、誰のものか、何のデータかを知らない。同じ中身を2回置いても、別の名前になる(まとめない)。
- 保管庫のアイテムには、このファイルの名前だけが入る。

限界: 顔写真や声の録音は、中身そのものが本人を特定する。置き場を分けて隠せるのは、
「誰のものか」という結びつきだけで、中身から本人がわかることは、防げない。
"""
import os
import secrets


class BlobStore:
    def __init__(self, root):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def put(self, data):
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("大きなデータは bytes で渡す")
        token = secrets.token_hex(8)
        tmp = os.path.join(self.root, token + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(self.root, token))
        return token

    def get(self, token):
        with open(os.path.join(self.root, token), "rb") as f:
            return f.read()

    def delete(self, token):
        """中身を0で塗りつぶしてから、ファイルを消す。(機械やファイルシステムの控えまでは消せない)"""
        path = os.path.join(self.root, token)
        try:
            size = os.path.getsize(path)
        except FileNotFoundError:
            return False
        with open(path, "r+b") as f:
            f.write(b"\0" * size)
            f.flush()
            os.fsync(f.fileno())
        os.remove(path)
        return True
