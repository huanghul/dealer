"""构建期工具：把 assets 下的 SVG 渲染成多尺寸 ICO 与 PNG 预览。

用法：python tools/build_icons.py
说明：不引入 Pillow；ICO 采用 32bpp BMP 条目（含 AND 掩码），兼容 Win7。
"""

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QSize, Qt  # noqa: E402
from PyQt5.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PyQt5.QtSvg import QSvgRenderer  # noqa: E402

DETAILED = ROOT / "assets" / "app_icon.svg"
SMALL = ROOT / "assets" / "app_icon_small.svg"
ICO_PATH = ROOT / "assets" / "app_icon.ico"
PREVIEW_DIR = ROOT / "docs" / "acceptance" / "T-21"

SIZES = (16, 24, 32, 48, 64, 128, 256)
SMALL_MAX = 32


def render(svg_path, size):
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError("无法解析 %s" % svg_path)
    image = QImage(QSize(size, size), QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()
    return image


def _raw(image):
    converted = image.convertToFormat(QImage.Format_ARGB32)
    width = converted.width()
    height = converted.height()
    stride = converted.bytesPerLine()
    bits = converted.constBits().asstring(stride * height)
    return width, height, stride, bits


def dib_bytes(image):
    """生成 ICO 内的 BMP 条目：BITMAPINFOHEADER + BGRA 倒序像素 + AND 掩码。"""
    width, height, stride, bits = _raw(image)
    header = struct.pack(
        "<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0, width * height * 4, 0, 0, 0, 0
    )

    xor_rows = []
    mask_rows = []
    mask_stride = ((width + 31) // 32) * 4
    for y in range(height - 1, -1, -1):
        row = bits[y * stride : (y + 1) * stride]
        line = bytearray(width * 4)
        mask = bytearray(mask_stride)
        for x in range(width):
            offset = x * 4
            blue = row[offset]
            green = row[offset + 1]
            red = row[offset + 2]
            alpha = row[offset + 3]
            line[offset : offset + 4] = bytes((blue, green, red, alpha))
            if alpha < 128:
                mask[x // 8] |= 0x80 >> (x % 8)
        xor_rows.append(bytes(line))
        mask_rows.append(bytes(mask))
    return header + b"".join(xor_rows) + b"".join(mask_rows)


def build():
    QGuiApplication([])
    blobs = []
    for size in SIZES:
        source = SMALL if size <= SMALL_MAX else DETAILED
        image = render(source, size)
        blobs.append((size, dib_bytes(image)))
        preview = image.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        print("  %3dpx  %5d bytes" % (size, len(blobs[-1][1])))

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    render(DETAILED, 256).save(str(PREVIEW_DIR / "icon-256.png"))
    render(SMALL, 32).save(str(PREVIEW_DIR / "icon-32.png"))
    render(SMALL, 16).save(str(PREVIEW_DIR / "icon-16.png"))

    offset = 6 + 16 * len(blobs)
    directory = []
    payload = []
    for size, data in blobs:
        directory.append(
            struct.pack(
                "<BBBBHHII",
                size % 256,
                size % 256,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        payload.append(data)
        offset += len(data)

    ico = struct.pack("<HHH", 0, 1, len(blobs)) + b"".join(directory) + b"".join(payload)
    ICO_PATH.write_bytes(ico)
    print("已生成 %s（%d 字节）" % (ICO_PATH, len(ico)))


if __name__ == "__main__":
    build()
