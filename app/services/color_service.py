"""颜色模块（FR-08）。

固定 8 个颜色，色值不可增删改；只允许修改每个颜色的自定义含义。
因此本服务刻意不提供 create / delete / 修改色值的方法。
"""

from app.core.result import Err, Ok

MAX_MEANING_LENGTH = 20


class Color:
    __slots__ = ("id", "hex_value", "meaning")

    def __init__(self, color_id, hex_value, meaning):
        self.id = color_id
        self.hex_value = hex_value
        self.meaning = meaning or ""

    @property
    def tooltip(self):
        """选色时展示的提示文本。"""
        return self.meaning or "未设置含义"

    def __repr__(self):
        return "Color(%d, %r, %r)" % (self.id, self.hex_value, self.meaning)


class ColorService:
    def __init__(self, conn):
        self._conn = conn

    def list_colors(self):
        rows = self._conn.execute(
            "SELECT id, hex_value, meaning FROM color ORDER BY id"
        ).fetchall()
        return [Color(row["id"], row["hex_value"], row["meaning"]) for row in rows]

    def get(self, color_id):
        row = self._conn.execute(
            "SELECT id, hex_value, meaning FROM color WHERE id = ?", (color_id,)
        ).fetchone()
        if row is None:
            return None
        return Color(row["id"], row["hex_value"], row["meaning"])

    def update_meaning(self, color_id, meaning):
        return self.update_meanings({color_id: meaning})

    def update_meanings(self, meanings):
        """批量保存含义；先整体校验，再在单个事务内写入。"""
        normalized = {}
        for color_id, meaning in meanings.items():
            text = (meaning or "").strip()
            if len(text) > MAX_MEANING_LENGTH:
                return Err(
                    "MEANING_TOO_LONG",
                    "颜色含义不能超过 %d 字" % MAX_MEANING_LENGTH,
                )
            if self.get(color_id) is None:
                return Err("COLOR_NOT_FOUND", "颜色不存在：%s" % color_id)
            normalized[color_id] = text

        if not normalized:
            return Ok([])

        self._conn.execute("BEGIN")
        try:
            for color_id, text in normalized.items():
                self._conn.execute(
                    "UPDATE color SET meaning = ? WHERE id = ?", (text, color_id)
                )
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        return Ok(self.list_colors())
