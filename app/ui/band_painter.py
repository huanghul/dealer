"""色带绘制（FR-02.2）：圆角条形，跨周时开口端保持平接。"""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor

LANE_HEIGHT = 7
LANE_GAP = 3
BAND_RADIUS = 3.5
MARGIN = 6
FALLBACK_HEX = "#9E9E9E"


def band_rect(
    col_start,
    col_end,
    cell_width,
    base_y,
    lane,
    margin=MARGIN,
    opens_left=False,
    opens_right=False,
):
    """计算一条色带的绘制矩形；延续到相邻周的一侧去掉外边距。"""
    left = col_start * cell_width + (0 if opens_left else margin)
    right = (col_end + 1) * cell_width - (0 if opens_right else margin)
    y = base_y + lane * (LANE_HEIGHT + LANE_GAP)
    return QRectF(left, y, max(right - left, LANE_HEIGHT), LANE_HEIGHT)


def paint_band(painter, rect, hex_value, opens_left=False, opens_right=False):
    """绘制单条圆角色带；未延续的一侧为圆角，延续一侧为平口。"""
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(hex_value or FALLBACK_HEX))
    painter.drawRoundedRect(rect, BAND_RADIUS, BAND_RADIUS)
    if opens_left:
        painter.drawRect(QRectF(rect.left(), rect.top(), BAND_RADIUS, rect.height()))
    if opens_right:
        painter.drawRect(
            QRectF(
                rect.right() - BAND_RADIUS,
                rect.top(),
                BAND_RADIUS,
                rect.height(),
            )
        )
    painter.restore()


def lanes_height(lane_count):
    if lane_count <= 0:
        return 0
    return lane_count * LANE_HEIGHT + (lane_count - 1) * LANE_GAP
