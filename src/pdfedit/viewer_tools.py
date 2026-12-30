# * PDF viewer and page-rendering helper functions.

import fitz
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap, QColor, QFont

from preview_tools import (
    get_content_font,
    create_content_pixmap,
)

from font_tools import resolve_signature_font


# * Move to the previous PDF page when available.
def go_to_previous_page(window):

    if window.document is None:
        return False

    if window.current_page > 0:

        window.current_page -= 1
        window.selected_content = None
        window.selected_text_block = None
        window.selected_image_region = None

        window.render_page()

        return True

    return False


# * Move to the next PDF page when available.
def go_to_next_page(window):

    if window.document is None:
        return False

    if window.current_page < window.document.page_count - 1:

        window.current_page += 1
        window.selected_content = None
        window.selected_text_block = None
        window.selected_image_region = None

        window.render_page()

        return True

    return False


# * Increase the current PDF zoom level.
def zoom_page_in(window):

    if window.document is None:
        return False

    window.zoom_level *= 1.25
    window.render_page()

    return True


# * Decrease the current PDF zoom level.
def zoom_page_out(window):

    if window.document is None:
        return False

    window.zoom_level /= 1.25
    window.render_page()

    return True


# * Clear the cached PDF page rendering.
def invalidate_render_cache(window):

    window.render_cache_key = None
    window.render_cache_image = None
    window.graphics_background_key = None
    window.graphics_drag_key = None


# * Render and cache the underlying PDF page.
def get_cached_page_image(window, render_document):

    cache_key = (
        render_document,
        window.current_page,
        window.zoom_level,
    )

    if (
        window.render_cache_key == cache_key
        and window.render_cache_image is not None
    ):
        return window.render_cache_image

    page = render_document.load_page(window.current_page)

    matrix = fitz.Matrix(
        window.zoom_level,
        window.zoom_level,
    )

    pix = page.get_pixmap(
        matrix=matrix,
        colorspace=fitz.csRGB,
        alpha=False,
    )

    image = QImage(
        pix.samples,
        pix.width,
        pix.height,
        pix.stride,
        QImage.Format.Format_RGB888,
    ).copy()

    window.render_cache_key = cache_key
    window.render_cache_image = image

    return image


# * Render the stationary PDF background.
def render_graphics_background(window, render_document):

    cache_key = (
        render_document,
        window.current_page,
        window.zoom_level,
    )

    if window.graphics_background_key == cache_key:
        return True

    image = get_cached_page_image(
        window,
        render_document,
    )

    window.graphics_view.set_page_background(
        QPixmap.fromImage(image)
    )

    window.graphics_background_key = cache_key

    return True


# * Render an existing PDF image using an independent layer.
def render_graphics_image_drag(window):

    if (
        window.existing_image_preview_document is None
        or window.existing_image_preview_data is None
    ):
        return False

    view = window.graphics_view
    preview_data = window.existing_image_preview_data
    zoom = window.zoom_level

    x0, y0, x1, y1 = preview_data["bounds"]

    x = (x0 + window.existing_image_drag_delta_x) * zoom
    y = (y0 + window.existing_image_drag_delta_y) * zoom

    drag_key = (
        "Image",
        window.existing_image_preview_document,
        window.current_page,
        zoom,
    )

    # * Generate the image pixmap only when necessary.
    if (
        window.graphics_drag_key != drag_key
        or not view.drag_item.isVisible()
    ):

        width = max(1, math.ceil((x1 - x0) * zoom))
        height = max(1, math.ceil((y1 - y0) * zoom))

        pixmap = QPixmap.fromImage(
            preview_data["image"]
        )

        pixmap = pixmap.scaled(
            width,
            height,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        view.set_drag_content(
            pixmap,
            x,
            y,
        )

        window.graphics_drag_key = drag_key

    else:

        # * Update only the existing graphics item's position.
        view.move_drag_content(x, y)

    return True


# * Render existing PDF text using an independent layer.
def render_graphics_text_drag(window):

    if (
        window.existing_text_preview_document is None
        or not window.existing_text_preview_spans
    ):
        return False

    view = window.graphics_view
    spans = window.existing_text_preview_spans
    zoom = window.zoom_level

    x0 = min(span["bbox"][0] for span in spans)
    y0 = min(span["bbox"][1] for span in spans)
    x1 = max(span["bbox"][2] for span in spans)
    y1 = max(span["bbox"][3] for span in spans)

    # * Allow additional space for font overhang.
    padding = max(span["size"] for span in spans)

    x0 -= padding
    y0 -= padding
    x1 += padding
    y1 += padding

    x = (x0 + window.existing_text_drag_delta_x) * zoom
    y = (y0 + window.existing_text_drag_delta_y) * zoom

    drag_key = (
        "Text",
        window.existing_text_preview_document,
        window.current_page,
        zoom,
    )

    # * Generate the movable text layer only when necessary.
    if (
        window.graphics_drag_key != drag_key
        or not view.drag_item.isVisible()
    ):

        width = max(1, math.ceil((x1 - x0) * zoom))
        height = max(1, math.ceil((y1 - y0) * zoom))

        pixmap = QPixmap(width, height)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)

        painter.setRenderHint(
            QPainter.RenderHint.TextAntialiasing,
            True,
        )

        painter.scale(zoom, zoom)

        for span in spans:

            # * Preserve bundled signature fonts.
            signature_font = resolve_signature_font(
                span["font"]
            )

            if signature_font is not None:

                font = get_content_font({
                    "type": "Signature",
                    "fontfile": signature_font["fontfile"],
                    "size": span["size"],
                })

            else:

                font = QFont(span["font"])

                font.setPixelSize(
                    max(1, round(span["size"]))
                )

            painter.setFont(font)
            painter.setPen(QColor.fromRgb(span["color"]))

            origin_x, origin_y = span["origin"]

            painter.drawText(
                QPointF(
                    origin_x - x0,
                    origin_y - y0,
                ),
                span["text"],
            )

        painter.end()

        view.set_drag_content(
            pixmap,
            x,
            y,
        )

        window.graphics_drag_key = drag_key

    else:

        # * Move the existing text layer without redrawing it.
        view.move_drag_content(x, y)

    return True


# * Synchronize newly placed content with the graphics scene.
def sync_graphics_placed_content(window):

    view = window.graphics_view
    zoom = window.zoom_level

    active_keys = set()

    for item in window.movable_text_items:

        if item["page"] != window.current_page:
            continue

        item_key = id(item)
        active_keys.add(item_key)

        cache_key = (zoom, item["content"].copy())

        cached = item.get("graphics_cache")

        if (
            cached is None
            or cached["key"] != cache_key
        ):

            rendered = create_content_pixmap(
                item["content"],
                zoom,
            )

            if rendered is None:
                active_keys.discard(item_key)
                continue

            cached = {
                "key": cache_key,
                "rendered": rendered,
            }

            item["graphics_cache"] = cached

            needs_update = True

        else:

            needs_update = False

        rendered = cached["rendered"]

        # * Preserve the original placement coordinates.
        x = item["x"] * zoom + rendered["offset_x"]
        y = item["y"] * zoom + rendered["offset_y"]

        if (
            needs_update
            or item_key not in view.placed_content_items
        ):

            view.set_placed_content(
                item_key,
                rendered["pixmap"],
                x,
                y,
            )

        else:

            view.move_placed_content(
                item_key,
                x,
                y,
            )

    # * Remove graphics items belonging to other pages.
    for item_key in list(view.placed_content_items):

        if item_key not in active_keys:

            graphics_item = view.placed_content_items.pop(
                item_key
            )

            view.pdf_scene.removeItem(graphics_item)

    return True


# * Synchronize the temporary content-placement preview.
def sync_graphics_preview_content(window):

    view = window.graphics_view
    zoom = window.zoom_level

    preview = window.preview_content

    if preview is None:

        view.clear_preview_content()
        window.graphics_preview_cache = None

        return True

    content = preview["content"]

    cache_key = (zoom, content.copy())

    cached = window.graphics_preview_cache

    if (
        cached is None
        or cached["key"] != cache_key
    ):

        rendered = create_content_pixmap(
            content,
            zoom,
        )

        if rendered is None:

            view.clear_preview_content()
            window.graphics_preview_cache = None

            return False

        cached = {
            "key": cache_key,
            "rendered": rendered,
        }

        window.graphics_preview_cache = cached

        needs_update = True

    else:

        needs_update = False

    rendered = cached["rendered"]

    x = preview["x"] * zoom + rendered["offset_x"]
    y = preview["y"] * zoom + rendered["offset_y"]

    if (
        needs_update
        or not view.preview_item.isVisible()
    ):

        view.set_preview_content(
            rendered["pixmap"],
            x,
            y,
        )

    else:

        view.move_preview_content(x, y)

    return True


# * Synchronize independent selection outlines.
def sync_graphics_selection_outlines(window):

    view = window.graphics_view
    zoom = window.zoom_level

    # * Hide selection outlines during existing-content movement.
    if (
        window.existing_image_preview_document is not None
        or window.existing_text_preview_document is not None
    ):

        view.clear_selection_outlines()

        return True

    selection_bounds = None
    region_bounds = None

    if window.selected_content is not None:

        selection_bounds = window.selected_content["bounds"]

    if window.selected_image_region is not None:

        region_bounds = window.selected_image_region["bounds"]

    view.set_selection_outline(
        selection_bounds,
        zoom,
    )

    view.set_region_outline(
        region_bounds,
        zoom,
    )

    return True


# * Render the active PDF page using independent graphics layers.
def render_pdf_page(window):

    if window.document is None:
        return False

    view = window.graphics_view

    # * Determine which document supplies the background.
    if window.existing_image_preview_document is not None:

        render_document = window.existing_image_preview_document

    elif window.existing_text_preview_document is not None:

        render_document = window.existing_text_preview_document

    else:

        render_document = window.document

    # * Update the stationary background only when necessary.
    render_graphics_background(
        window,
        render_document,
    )

    # * Synchronize newly placed content.
    sync_graphics_placed_content(window)

    # * Synchronize existing content being repositioned.
    if window.existing_image_preview_document is not None:

        if not render_graphics_image_drag(window):
            view.clear_drag_content()
            window.graphics_drag_key = None

    elif window.existing_text_preview_document is not None:

        if not render_graphics_text_drag(window):
            view.clear_drag_content()
            window.graphics_drag_key = None

    else:

        view.clear_drag_content()
        window.graphics_drag_key = None

    # * Synchronize content awaiting final placement.
    sync_graphics_preview_content(window)

    # * Synchronize selection outlines.
    sync_graphics_selection_outlines(window)

    # * Update the page navigation status only when necessary.
    page_status = (
        f"Page {window.current_page + 1} "
        f"of {window.document.page_count}"
    )

    if window.page_status_label.text() != page_status:

        window.page_status_label.setText(page_status)

    return True