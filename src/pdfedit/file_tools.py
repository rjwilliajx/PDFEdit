# * PDF file-management helper functions.

from pathlib import Path
import io

import fitz

from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QFileDialog, QMessageBox
from PySide6.QtGui import QPainter
from PySide6.QtCore import (
    QByteArray,
    QBuffer,
    QIODevice,
    QRectF,
    Qt,
)

from preview_tools import get_image_width, load_content_image
from viewer_tools import invalidate_render_cache


# * Clear temporary editing and placement state.
def clear_editing_state(window):

    # * Release temporary PDF preview documents.
    if window.existing_text_preview_document is not None:
        window.existing_text_preview_document.close()

    if window.existing_image_preview_document is not None:
        window.existing_image_preview_document.close()

    # * Clear existing-text repositioning state.
    window.existing_text_preview_document = None
    window.existing_text_preview_spans = []
    window.existing_text_drag_delta_x = 0
    window.existing_text_drag_delta_y = 0
    window.dragging_existing_text = False
    window.existing_text_drag_start_x = None
    window.existing_text_drag_start_y = None
    window.existing_text_drag_page = None
    window.existing_text_drag_block = None

    # * Clear existing-image repositioning state.
    window.existing_image_preview_document = None
    window.existing_image_preview_data = None
    window.existing_image_drag_delta_x = 0
    window.existing_image_drag_delta_y = 0
    window.dragging_existing_image = False
    window.existing_image_drag_start_x = None
    window.existing_image_drag_start_y = None
    window.existing_image_drag_page = None
    window.existing_image_drag_block = None

    # * Clear selection state.
    window.selected_text_block = None
    window.selected_content = None
    window.selected_image_region = None

    # * Clear newly placed content.
    window.movable_text_items.clear()
    window.selected_movable_text = None
    window.dragging_movable_text = False
    window.movable_text_drag_offset_x = 0
    window.movable_text_drag_offset_y = 0

    # * Clear pending content and placement previews.
    window.pending_text = None
    window.pending_font = None
    window.pending_size = None
    window.pending_color = None
    window.pending_content = None
    window.preview_content = None
    window.repeat_text_mode = False
    window.is_dragging_preview = False
    window.drag_offset_x = 0
    window.drag_offset_y = 0
    window.preview_moved = False

    # * Clear image-region selection state.
    window.is_selecting_region = False
    window.region_start_x = None
    window.region_start_y = None
    window.region_end_x = None
    window.region_end_y = None

    # * Clear graphics layers and rendering caches.
    window.graphics_view.clear_drag_content()
    window.graphics_view.clear_placed_content()
    window.graphics_view.clear_preview_content()
    window.graphics_view.clear_selection_outlines()

    window.graphics_preview_cache = None

    invalidate_render_cache(window)


# * Open a PDF file and update the active window state.
def open_pdf_file(window):

    file_path, _ = QFileDialog.getOpenFileName(
        window,
        "Open PDF",
        "",
        "PDF Files (*.pdf)",
    )

    if not file_path:
        return False

    try:
        new_document = fitz.open(file_path)

    except Exception as error:
        QMessageBox.critical(
            window,
            "Open PDF Failed",
            f"PDFEdit could not open the PDF:\n\n{error}",
        )
        return False

    previous_document = window.document

    clear_editing_state(window)

    window.document = new_document

    if previous_document is not None:
        previous_document.close()

    window.current_file_path = file_path
    window.current_page = 0
    window.has_unsaved_changes = False

    window.render_page()

    return True


# * Save the active PDF to a new file path.
def save_pdf_as_file(window):

    if window.document is None:
        QMessageBox.information(
            window,
            "Save As",
            "Open a PDF before saving.",
        )
        return False

    default_path = ""

    if window.current_file_path:
        original = Path(window.current_file_path)

        default_path = str(
            original.with_name(
                f"{original.stem}_edited{original.suffix}"
            )
        )

    file_path, _ = QFileDialog.getSaveFileName(
        window,
        "Save PDF As",
        default_path,
        "PDF Files (*.pdf)",
    )

    if not file_path:
        return False

    target_path = Path(file_path)

    if target_path.suffix.lower() != ".pdf":
        target_path = target_path.with_name(
            target_path.name + ".pdf"
        )

    # * Prevent overwriting the active PDF.
    if (
        window.current_file_path
        and target_path.resolve()
        == Path(window.current_file_path).resolve()
    ):
        QMessageBox.warning(
            window,
            "Choose a New File Name",
            "PDFEdit does not overwrite the original PDF. "
            "Please choose a different file name.",
        )
        return False

    try:
        # * Create an independent copy of the working PDF.
        pdf_bytes = window.document.tobytes(
            garbage=3,
            deflate=True,
            encryption=fitz.PDF_ENCRYPT_KEEP,
        )

        working_document = fitz.open(
            stream=io.BytesIO(pdf_bytes),
            filetype="pdf",
        )

        try:
            # * Commit all movable content to its final position.
            for item in window.movable_text_items:

                page = working_document.load_page(
                    item["page"]
                )

                content = item["content"]

                x = item["x"]
                y = item["y"]
                content_type = content["type"]

                # * Commit text and dates.
                if content_type in ["Text", "Date"]:

                    result = page.insert_text(
                        (x, y),
                        content["text"],
                        fontname=content["font"],
                        fontsize=content["size"],
                        color=content["color"],
                    )

                    if result <= 0:
                        raise ValueError(
                            f"Could not save {content_type}."
                        )

                # * Commit signatures using their selected font.
                elif content_type == "Signature":

                    font_names = {
                        "GreatVibes-Regular.ttf":
                            "signature_greatvibes",
                        "allura-regular.ttf":
                            "signature_allura",
                        "DancingScript-Regular.ttf":
                            "signature_dancing",
                    }

                    font_path = Path(content["fontfile"])
                    font_name = font_names[font_path.name]

                    result = page.insert_text(
                        (x, y),
                        content["text"],
                        fontname=font_name,
                        fontfile=str(font_path),
                        fontsize=content["size"],
                        color=content["color"],
                    )

                    if result <= 0:
                        raise ValueError(
                            "Could not save signature."
                        )

                # * Commit images and QR codes.
                elif content_type == "Image":

                    image = load_content_image(content)

                    if image.isNull():
                        raise ValueError(
                            "Image could not be loaded."
                        )

                    width = get_image_width(content["size"])

                    height = (
                        width
                        * image.height()
                        / image.width()
                    )

                    image_rect = fitz.Rect(
                        x,
                        y,
                        x + width,
                        y + height,
                    )

                    # * Preserve image resolution in memory.
                    image_bytes = QByteArray()
                    buffer = QBuffer(image_bytes)

                    if not buffer.open(
                        QIODevice.OpenModeFlag.WriteOnly
                    ):
                        raise ValueError(
                            "Could not open image buffer."
                        )

                    try:
                        if not image.save(buffer, "PNG"):
                            raise ValueError(
                                "Could not encode image."
                            )

                    finally:
                        buffer.close()

                    page.insert_image(
                        image_rect,
                        stream=bytes(image_bytes),
                    )

                else:
                    raise ValueError(
                        f"Unsupported content type: {content_type}"
                    )

            working_document.save(
                str(target_path),
                garbage=3,
                deflate=True,
                encryption=fitz.PDF_ENCRYPT_KEEP,
            )

        finally:
            working_document.close()

        # * Load the saved PDF containing committed content.
        saved_document = fitz.open(str(target_path))

    except Exception as error:
        QMessageBox.critical(
            window,
            "Save As Failed",
            f"PDFEdit could not save or reopen the PDF:\n\n{error}",
        )
        return False

    previous_document = window.document

    clear_editing_state(window)

    window.document = saved_document
    previous_document.close()

    window.current_file_path = str(target_path)
    window.has_unsaved_changes = False

    window.render_page()

    return True


# * Print the currently rendered PDF page.
def print_pdf_file(window):

    if window.document is None:
        return False

    # * Prevent printing an incomplete drag operation.
    if (
        window.dragging_existing_image
        or window.dragging_existing_text
        or window.dragging_movable_text
    ):
        QMessageBox.information(
            window,
            "Print PDF",
            "Finish repositioning the selected content before printing.",
        )
        return False

    printer = QPrinter(
        QPrinter.PrinterMode.HighResolution
    )

    dialog = QPrintDialog(printer, window)

    if dialog.exec() != QPrintDialog.DialogCode.Accepted:
        return False

    view = window.graphics_view

    # * Ensure the graphics scene reflects the active page.
    window.render_page()

    # * Exclude temporary previews and selection outlines.
    temporary_items = [
        view.preview_item,
        view.drag_item,
        view.selection_item,
        view.region_item,
    ]

    visibility_states = [
        item.isVisible()
        for item in temporary_items
    ]

    painter = QPainter()

    try:
        for item in temporary_items:
            item.hide()

        if not painter.begin(printer):
            raise RuntimeError(
                "Could not initialize the printer."
            )

        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform,
            True,
        )

        # * Scale the active PDF page to the printable area.
        source_rect = view.background_item.sceneBoundingRect()

        target_rect = QRectF(
            printer.pageLayout().paintRectPixels(
                printer.resolution()
            )
        )

        # * Use the printer's printable-area origin.
        target_rect.moveTopLeft(
            QRectF(0, 0, 0, 0).topLeft()
        )

        view.pdf_scene.render(
            painter,
            target_rect,
            source_rect,
            Qt.AspectRatioMode.KeepAspectRatio,
        )

    except Exception as error:
        QMessageBox.critical(
            window,
            "Print Failed",
            f"PDFEdit could not print the PDF:\n\n{error}",
        )
        return False

    finally:
        if painter.isActive():
            painter.end()

        # * Restore the temporary display layers.
        for item, was_visible in zip(
            temporary_items,
            visibility_states,
        ):
            item.setVisible(was_visible)

    return True


# * Close the active PDF and reset the display state.
def close_pdf_file(window):

    previous_document = window.document

    clear_editing_state(window)

    window.document = None

    if previous_document is not None:
        previous_document.close()

    window.current_page = 0
    window.current_file_path = None
    window.has_unsaved_changes = False

    # * Restore the graphics-based welcome screen.
    window.graphics_view.show_welcome()

    window.page_status_label.setText(
        "Page 0 of 0"
    )

    return True


# * Reload the active PDF from disk.
def reset_pdf_file(window):

    if window.current_file_path is None:
        return False

    try:
        new_document = fitz.open(
            window.current_file_path
        )

    except Exception as error:
        QMessageBox.critical(
            window,
            "Reset PDF Failed",
            f"PDFEdit could not reload the PDF:\n\n{error}",
        )
        return False

    previous_document = window.document

    clear_editing_state(window)

    window.document = new_document

    if previous_document is not None:
        previous_document.close()

    window.current_page = 0
    window.has_unsaved_changes = False

    window.render_page()

    return True