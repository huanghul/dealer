"""色带绘制（FR-02.2：跨格连续色带，多颜色多条细色带叠加）。"""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor

LANE_HEIGHT = 6
LANE_GAP = 2
TOKEN_HEIGHT = 14
FALLBACK_HEX = "#9e9e9e"


def band_rect(col_start, col_end, cell_width, base_y, lane, margin=4):
    """计算一条色带的绘制矩形（列区间按整格计）。"""
    x = col_start * cell_width + margin
    width = (col_end - col_start + 1) * cell_width - margin * 2
    y = base_y + lane * (LANE_HEIGHT + LANE_GAP)
    return QRectF(x, y, max(width, LANE_HEIGHT), LANE_HEIGHT)


def paint_band(painter, rect, hex_value, opens_left=False, opens_right=False):
    """绘制单条色带；未延续到相邻周的一侧画圆弧端头。"""
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(hex_value or FALLBACK_HEX))
    height = rect.height()
    painter.drawRect(rect)
    if not opens_left:
        painter.drawEllipse(QRectF(rect.left(), rect.top(), height, height))
    if not opens_right:
        painter.drawEllipse(
            QRectF(rect.right() - height, rect.top(), height, height)
        )
    painter.restore()


def lanes_height(lane_count):
    if lane_count <= 0:
        return 0
    return lane_count * LANE_HEIGHT + (lane_count - 1) * LANE_GAP
