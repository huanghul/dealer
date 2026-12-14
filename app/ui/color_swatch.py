"""颜色圆点控件：列表筛选、表单选色、设置展示共用（v0.6.2）。

设计口径：纯圆点 + 极细描边定义轮廓；选中用「外环 + 留白间隙」表达，
圆点内可达性对比色打勾，替代此前的方形色块，避免“土气”的方角与灰边。
"""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QToolButton

from app.ui import theme


def _luminance(hex_value):
    text = (hex_value or "").lstrip("#")
    if len(text) != 6:
        return 0.5
    try:
        red = int(text[0:2], 16)
        green = int(text[2:4], 16)
        blue = int(text[4:6], 16)
    except ValueError:
        return 0.5
    return (red * 299 + green * 587 + blue * 114) / 255000.0


class ColorSwatch(QToolButton):
    """自绘颜色圆点；checkable=True 时用于单选/多选。"""

    def __init__(self, hex_value, diameter=20, checkable=False, parent=None):
        super().__init__(parent)
        self._hex_value = hex_value
        self._diameter = diameter
        self._ring_gap = 2.5
        self.setCheckable(checkable)
        self.setCursor(Qt.PointingHandCursor if checkable else Qt.ArrowCursor)
        side = diameter + 6
        self.setFixedSize(side, side)

    # ---------- 数据 ----------

    def hex_value(self):
        return self._hex_value

    def set_hex_value(self, hex_value):
        self._hex_value = hex_value
        self.update()

    # ---------- 绘制 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = self._diameter / 2.0

        if self.isChecked() or (self.isEnabled() and self.underMouse()):
            ring_radius = radius + self._ring_gap
            painter.setBrush(Qt.NoBrush)
            painter.setPen(
                QPen(
                    QColor(theme.TEXT) if self.isChecked() else QColor(28, 28, 30, 40),
                    1.6,
                )
            )
            painter.drawEllipse(center, ring_radius, ring_radius)

        brush = QColor(self._hex_value)
        if not self.isEnabled():
            brush.setAlpha(110)
        painter.setBrush(brush)
        painter.setPen(QPen(QColor(28, 28, 30, 32), 1.0))
        painter.drawEllipse(center, radius, radius)

        if self.isChecked() and self.isCheckable():
            self._paint_check(painter, center, radius)

    def _paint_check(self, painter, center, radius):
        color = (
            QColor(theme.TEXT)
            if _luminance(self._hex_value) > 0.62
            else QColor("#FFFFFF")
        )
        path = QPainterPath()
        path.moveTo(center.x() - radius * 0.42, center.y() + radius * 0.02)
        path.lineTo(center.x() - radius * 0.10, center.y() + radius * 0.34)
        path.lineTo(center.x() + radius * 0.44, center.y() - radius * 0.30)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color, max(1.4, radius * 0.16), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(path)
