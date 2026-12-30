
# * PDF preview and content-application helper functions.

import fitz

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QImage,
    QImageReader,
    QPainter,
    QColor,
    QPixmap,
)


# * Cache registered signature fonts.
signature_font_cache = {}


# * Determine the display width for sized image content.
def get_image_width(image_size):
    return {
        "Small": 75,
        "Medium": 150,
        "Large": 250,
        "X-Large": 500,
    }.get(image_size, 150)


# * Load images with orientation correction.
def load_content_image(content):
    reader = QImageReader(content["image_path"])
    reader.setAutoTransform(True)
    return reader.read()


# * Resolve the font used for content previews.
def get_content_font(content):
    if content["type"] == "Signature":
        font_path = content["fontfile"]

        if font_path not in signature_font_cache:
            font_id = QFontDatabase.addApplicationFont(font_path)
            families = QFontDatabase.applicationFontFamilies(font_id)

            signature_font_cache[font_path] = (
                families[0] if families else "Helvetica"
            )

        font_name = signature_font_cache[font_path]

    else:
        font_name = content.get("font", "Helvetica")

    font = QFont(font_name)
    font.setPixelSize(max(1, round(content["size"])))

    return font


# * Calculate the bounds of movable content.
def get_content_bounds(content, x, y):
    if content["type"] == "Image":
        image = load_content_image(content)

        if image.isNull():
            return None

        width = get_image_width(content["size"])
        height = width * image.height() / image.width()

        return fitz.Rect(
            x,
            y,
            x + width,
            y + height,
        )

    font = get_content_font(content)
    metrics = QFontMetricsF(font)
    bounds = metrics.boundingRect(content["text"])

    return fitz.Rect(
        x + bounds.left(),
        y + bounds.top(),
        x + bounds.right(),
        y + bounds.bottom(),
    )


# * Store placed content for repositioning before Save As.
def apply_preview_content(window):
    if window.preview_content is None:
        return False

    content = window.preview_content["content"]
    x = window.preview_content["x"]
    y = window.preview_content["y"]

    if get_content_bounds(content, x, y) is None:
        print("Content could not be loaded.")
        return False

    window.movable_text_items.append({
        "page": window.current_page,
        "content": content.copy(),
        "x": x,
        "y": y,
    })

    window.preview_content = None
    window.has_unsaved_changes = True

    window.render_page()

    return True


# * Draw text-like preview content.
def draw_text_preview(painter, content, x, y):
    red, green, blue = content["color"]

    painter.setFont(get_content_font(content))

    painter.setPen(QColor(
        int(red * 255),
        int(green * 255),
        int(blue * 255),
    ))

    painter.drawText(
        QPointF(x, y),
        content["text"],
    )


# * Draw signature preview content.
def draw_signature_preview(painter, content, x, y):
    draw_text_preview(painter, content, x, y)


# * Draw image preview content.
def draw_image_preview(painter, content, x, y):
    image = load_content_image(content)

    if image.isNull():
        return

    width = get_image_width(content["size"])
    height = width * image.height() / image.width()

    painter.drawImage(
        QRectF(x, y, width, height),
        image,
    )


# * Draw any supported content type.
def draw_movable_content(painter, content, x, y):
    if content["type"] in ["Text", "Date", "Signature"]:
        draw_text_preview(painter, content, x, y)

    elif content["type"] == "Image":
        draw_image_preview(painter, content, x, y)


# * Draw active preview content at the current zoom level.
def draw_preview_content(image, preview_content, zoom_level=1.0):
    if preview_content is None:
        return

    content = preview_content["content"]
    x = preview_content["x"]
    y = preview_content["y"]

    painter = QPainter(image)

    painter.scale(zoom_level, zoom_level)

    draw_movable_content(
        painter,
        content,
        x,
        y,
    )

    painter.end()


# * Generate an independent graphics pixmap for movable content.
def create_content_pixmap(content, zoom_level):

    bounds = get_content_bounds(content, 0, 0)

    if bounds is None:
        return None

    # * Allow space for text and signature font overhang.
    padding = 0

    if content["type"] != "Image":
        padding = content["size"]

    x0 = bounds.x0 - padding
    y0 = bounds.y0 - padding
    x1 = bounds.x1 + padding
    y1 = bounds.y1 + padding

    width = max(1, round((x1 - x0) * zoom_level))
    height = max(1, round((y1 - y0) * zoom_level))

    # * Create a transparent graphics surface.
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)

    painter.setRenderHint(
        QPainter.RenderHint.Antialiasing,
        True,
    )

    painter.setRenderHint(
        QPainter.RenderHint.TextAntialiasing,
        True,
    )

    painter.setRenderHint(
        QPainter.RenderHint.SmoothPixmapTransform,
        True,
    )

    painter.scale(zoom_level, zoom_level)

    painter.translate(-x0, -y0)

    # * Reuse the established content-rendering logic.
    draw_movable_content(
        painter,
        content,
        0,
        0,
    )

    painter.end()

    # * Preserve the original placement coordinates.
    return {
        "pixmap": pixmap,
        "offset_x": x0 * zoom_level,
        "offset_y": y0 * zoom_level,
    }
