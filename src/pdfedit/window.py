# * Main PDFEdit application window.

import fitz

from image_edit_tools import replace_selected_image as replace_image_block
from image_edit_tools import move_selected_image as move_image_block
from menu_tools import setup_menus
from debug_tools import debug_print
from content_tools import show_add_content_menu
from text_tools import create_text_content, show_edit_text_dialog
from date_tools import create_date_content
from signature_tools import create_signature_content
from image_tools import create_image_content, choose_image_size, choose_image_path
from qr_tools import create_qr_content, resize_qr_content
from PySide6.QtGui import QAction, QImage, QPixmap, QColor, QPen, QCursor
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGraphicsView,
    QGraphicsScene,
    QToolBar,
    QLabel,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QFileDialog,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QMenu,
)

from file_tools import (
    open_pdf_file,
    close_pdf_file,
    save_pdf_as_file,
    reset_pdf_file,
    print_pdf_file,
)

from preview_tools import apply_preview_content as apply_preview
from preview_tools import get_content_bounds

from selection_tools import (
    build_selected_content,
    build_selected_image_region,
    build_selected_text_block,
)

from text_edit_tools import delete_content_block
from text_edit_tools import replace_selected_text as replace_text_block
from text_edit_tools import move_selected_text as move_text_block

from viewer_tools import (
    go_to_next_page,
    go_to_previous_page,
    render_pdf_page,
    zoom_page_in,
    zoom_page_out,
    invalidate_render_cache,
)


# * Graphics-based PDF display with mouse interaction.
class PDFGraphicsView(QGraphicsView):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.pdf_scene = QGraphicsScene(self)
        self.setScene(self.pdf_scene)
        self.setBackgroundBrush(QColor(215, 215, 215))

        # * Establish the stationary PDF background.
        self.background_item = QGraphicsPixmapItem()
        self.background_item.setZValue(0)
        self.pdf_scene.addItem(self.background_item)

        # * Track newly placed content.
        self.placed_content_items = {}

        # * Establish the independent movable content layer.
        self.drag_item = QGraphicsPixmapItem()
        self.drag_item.setZValue(20)
        self.drag_item.hide()
        self.pdf_scene.addItem(self.drag_item)

        # * Establish the temporary content-placement layer.
        self.preview_item = QGraphicsPixmapItem()
        self.preview_item.setZValue(30)
        self.preview_item.hide()
        self.pdf_scene.addItem(self.preview_item)

        # * Establish the selected-content outline.
        self.selection_item = QGraphicsRectItem()
        self.selection_item.setPen(
            QPen(QColor(0, 120, 215))
        )
        self.selection_item.setZValue(40)
        self.selection_item.hide()
        self.pdf_scene.addItem(self.selection_item)

        # * Establish the selected image-region outline.
        self.region_item = QGraphicsRectItem()
        self.region_item.setPen(
            QPen(QColor(0, 200, 0))
        )
        self.region_item.setZValue(41)
        self.region_item.hide()
        self.pdf_scene.addItem(self.region_item)

        # * Establish the welcome screen.
        self.welcome_item = self.pdf_scene.addText(
            "PDFEdit\n\n"
            "Open a PDF using File → Open PDF.\n\n"
            "Use View to navigate pages, zoom, or close the PDF."
        )

        font = self.welcome_item.font()
        font.setPixelSize(16)
        self.welcome_item.setFont(font)
        self.welcome_item.setDefaultTextColor(
            self.palette().text().color()
        )
        self.welcome_item.setPos(30, 30)
        self.welcome_item.setZValue(50)

        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

        self.setAlignment(
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
        )

        self.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate
        )

        self.context_handler = None
        self.press_handler = None
        self.placement_active_handler = None
        self.move_handler = None
        self.release_handler = None

        # * Keep placement alerts independent of mouse events.
        self.placement_alert = QLabel(self.viewport())
        self.placement_alert.setText(
            "Content must be placed within the PDF page."
        )
        self.placement_alert.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.placement_alert.setStyleSheet(
            "QLabel { background-color: #fff4ce; color: #302600; "
            "border: 1px solid #a68b40; border-radius: 5px; padding: 8px; }"
        )
        self.placement_alert.hide()
        self.placement_alert_timer = QTimer(self)
        self.placement_alert_timer.setSingleShot(True)
        self.placement_alert_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.placement_alert_timer.timeout.connect(self.placement_alert.hide)

        self.show_welcome()

    # * Display the welcome screen when no PDF is open.
    def show_welcome(self):
        self.placement_alert_timer.stop()
        self.placement_alert.hide()

        self.background_item.setPixmap(QPixmap())
        self.background_item.hide()

        self.clear_drag_content()
        self.clear_placed_content()
        self.clear_preview_content()
        self.clear_selection_outlines()

        self.setBackgroundBrush(self.palette().base())
        self.welcome_item.show()

        self.pdf_scene.setSceneRect(
            self.welcome_item.sceneBoundingRect().adjusted(
                -30, -30, 30, 30
            )
        )

    # * Update the stationary PDF background.
    def set_page_background(self, pixmap):

        self.welcome_item.hide()
        self.setBackgroundBrush(QColor(215, 215, 215))

        self.background_item.setPixmap(pixmap)
        self.background_item.show()

        self.pdf_scene.setSceneRect(
            self.background_item.boundingRect()
        )

    # * Initialize the independent drag layer.
    def set_drag_content(self, pixmap, x, y):

        self.drag_item.setPixmap(pixmap)
        self.drag_item.setPos(x, y)
        self.drag_item.show()

    # * Move selected content without rebuilding the page.
    def move_drag_content(self, x, y):

        self.drag_item.setPos(x, y)

    # * Hide the drag layer when repositioning is complete.
    def clear_drag_content(self):

        self.drag_item.hide()

    # * Create or update independently placed content.
    def set_placed_content(self, item_key, pixmap, x, y):

        graphics_item = self.placed_content_items.get(item_key)

        if graphics_item is None:
            graphics_item = QGraphicsPixmapItem()
            graphics_item.setZValue(10)

            self.pdf_scene.addItem(graphics_item)
            self.placed_content_items[item_key] = graphics_item

        graphics_item.setPixmap(pixmap)
        graphics_item.setPos(x, y)

    # * Reposition placed content without redrawing it.
    def move_placed_content(self, item_key, x, y):

        graphics_item = self.placed_content_items.get(item_key)

        if graphics_item is not None:
            graphics_item.setPos(x, y)

    # * Remove all placed content from the graphics scene.
    def clear_placed_content(self):

        for graphics_item in self.placed_content_items.values():
            self.pdf_scene.removeItem(graphics_item)

        self.placed_content_items.clear()

    # * Display content awaiting final placement.
    def set_preview_content(self, pixmap, x, y):

        self.preview_item.setPixmap(pixmap)
        self.preview_item.setPos(x, y)
        self.preview_item.show()

    # * Reposition the temporary placement preview.
    def move_preview_content(self, x, y):

        self.preview_item.setPos(x, y)

    # * Hide the temporary placement preview.
    def clear_preview_content(self):

        self.preview_item.hide()

    # * Display the selected-content outline.
    def set_selection_outline(self, bounds, zoom):

        if bounds is None:
            self.selection_item.hide()
            return

        x0, y0, x1, y1 = bounds

        self.selection_item.setRect(
            x0 * zoom,
            y0 * zoom,
            (x1 - x0) * zoom,
            (y1 - y0) * zoom,
        )

        self.selection_item.show()

    # * Display the selected image-region outline.
    def set_region_outline(self, bounds, zoom):

        if bounds is None:
            self.region_item.hide()
            return

        x0, y0, x1, y1 = bounds

        self.region_item.setRect(
            x0 * zoom,
            y0 * zoom,
            (x1 - x0) * zoom,
            (y1 - y0) * zoom,
        )

        self.region_item.show()

    # * Clear all selection outlines.
    def clear_selection_outlines(self):

        self.selection_item.hide()
        self.region_item.hide()

    # * Display a timed, non-interactive alert inside the viewport.
    def show_placement_alert(self, position):
        alert = self.placement_alert
        viewport = self.viewport()
        alert.setWordWrap(True)
        alert.setFixedWidth(min(340, max(1, viewport.width() - 16)))
        alert.adjustSize()
        x = max(0, min(position.x() + 12, viewport.width() - alert.width()))
        y = position.y() + 18
        if y + alert.height() > viewport.height():
            y = position.y() - alert.height() - 8
        y = max(0, min(y, viewport.height() - alert.height()))
        alert.move(x, y)
        alert.raise_()
        alert.show()
        self.placement_alert_timer.start(3000)

    def contextMenuEvent(self, event):
        position = self.mapToScene(event.pos())
        if (
            self.background_item.isVisible()
            and self.background_item.sceneBoundingRect().contains(position)
            and self.context_handler is not None
        ):
            self.context_handler(position.x(), position.y(), event.globalPos())
        event.accept()

    def mousePressEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:

            position = self.mapToScene(
                event.position().toPoint()
            )

            if not self.background_item.isVisible():
                event.accept()
                return

            if not self.background_item.sceneBoundingRect().contains(position):
                # * Reject placement outside the PDF without cancelling it.
                if (
                        self.placement_active_handler is not None
                        and self.placement_active_handler()
                ):
                    self.show_placement_alert(event.position().toPoint())
                event.accept()
                return

            shift_pressed = bool(
                event.modifiers()
                & Qt.KeyboardModifier.ShiftModifier
            )

            if self.press_handler:
                self.press_handler(
                    position.x(),
                    position.y(),
                    shift_pressed,
                )

            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):

        if self.background_item.isVisible():

            position = self.mapToScene(
                event.position().toPoint()
            )

            if self.move_handler:
                self.move_handler(
                    position.x(),
                    position.y(),
                )

        event.accept()

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:

            if self.background_item.isVisible():

                position = self.mapToScene(
                    event.position().toPoint()
                )

                if self.release_handler:
                    self.release_handler(
                        position.x(),
                        position.y(),
                    )

            event.accept()
            return

        super().mouseReleaseEvent(event)


class PDFEditWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.is_selecting_region = False
        self.region_start_x = None
        self.region_start_y = None
        self.region_end_x = None
        self.region_end_y = None
        self.selected_image_region = None

        self.document = None
        self.pending_text = None
        self.pending_font = None
        self.pending_size = None
        self.pending_color = None
        self.pending_content = None
        self.preview_content = None

        # * Track text additions until Save As commits them.
        self.movable_text_items = []
        self.selected_movable_text = None
        self.dragging_movable_text = False
        self.movable_text_drag_offset_x = 0
        self.movable_text_drag_offset_y = 0

        # * Track repositioning of existing PDF text.
        self.dragging_existing_text = False
        self.existing_text_drag_start_x = None
        self.existing_text_drag_start_y = None
        self.existing_text_drag_page = None
        self.existing_text_drag_block = None
        self.existing_text_drag_threshold = 5

        # * Track repositioning of existing PDF images.
        self.dragging_existing_image = False
        self.existing_image_drag_start_x = None
        self.existing_image_drag_start_y = None
        self.existing_image_drag_page = None
        self.existing_image_drag_block = None
        self.existing_image_drag_threshold = 5

        # * Track the temporary existing-image drag preview.
        self.existing_image_preview_document = None
        self.existing_image_preview_data = None
        self.existing_image_drag_delta_x = 0
        self.existing_image_drag_delta_y = 0

        # * Track the temporary existing-text drag preview.
        self.existing_text_preview_document = None
        self.existing_text_preview_spans = []
        self.existing_text_drag_delta_x = 0
        self.existing_text_drag_delta_y = 0

        self.selected_content = None
        self.selected_text_block = None
        self.is_dragging_preview = False
        self.drag_offset_x = 0
        self.drag_offset_y = 0
        self.preview_moved = False
        self.repeat_text_mode = False

        self.last_text_font = "Helvetica"
        self.last_text_size = 8
        self.last_text_color = "Black"

        self.current_page = 0
        self.zoom_level = 1.0
        self.current_file_path = None
        self.has_unsaved_changes = False

        # * Track the cached PDF page rendering.
        self.render_cache_key = None
        self.render_cache_image = None

        # * Track the independent graphics rendering caches.
        self.graphics_background_key = None
        self.graphics_drag_key = None
        self.graphics_preview_cache = None

        self.setWindowTitle("PDFEdit")
        self.setMinimumSize(900, 700)

        self.last_click_x = 72
        self.last_click_y = 72

        # * Establish the graphics-based PDF display.
        self.graphics_view = PDFGraphicsView(self)

        self.graphics_view.context_handler = self.show_content_context_menu
        self.graphics_view.press_handler = self.handle_pdf_click
        self.graphics_view.placement_active_handler = (
            self.is_content_placement_active
        )
        self.graphics_view.move_handler = self.handle_pdf_move
        self.graphics_view.release_handler = self.handle_pdf_release

        self.setCentralWidget(self.graphics_view)

        setup_menus(self)

        self.navigation_toolbar = QToolBar("Page Navigation")
        self.navigation_toolbar.setMovable(False)
        self.addToolBar(self.navigation_toolbar)

        previous_page_action = QAction("Previous", self)
        previous_page_action.triggered.connect(self.previous_page)
        self.navigation_toolbar.addAction(previous_page_action)

        self.page_status_label = QLabel("Page 0 of 0")
        self.navigation_toolbar.addWidget(self.page_status_label)

        next_page_action = QAction("Next", self)
        next_page_action.triggered.connect(self.next_page)
        self.navigation_toolbar.addAction(next_page_action)

    def add_content(self):

        content_type = show_add_content_menu(self)

        if content_type is None:
            return

        debug_print(f"Selected Content Type: {content_type}")

        if content_type == "Text":
            self.add_text()

        elif content_type == "Date":
            self.add_date()

        elif content_type == "Signature":
            self.add_signature()

        elif content_type == "Image":
            self.add_image()

        elif content_type == "QR Code":
            self.add_qr_code()

        else:
            debug_print(f"{content_type} selected")

    def add_text(self):

        if self.document is None:
            return

        content = create_text_content(
            self,
            default_font=self.last_text_font,
            default_size=self.last_text_size,
            default_color=self.last_text_color,
        )

        if content is None:
            self.repeat_text_mode = False
            return

        self.last_text_font = content["font"]
        self.last_text_size = content["size"]

        color_to_name = {
            (0, 0, 0): "Black",
            (1, 0, 0): "Red",
            (0, 0, 1): "Blue",
        }

        self.last_text_color = color_to_name.get(
            content["color"],
            "Black",
        )

        self.repeat_text_mode = False
        self.begin_content_preview(content)


    def add_date(self):

        if self.document is None:
            return

        self.repeat_text_mode = False
        content = create_date_content(self)

        if content is None:
            return

        self.begin_content_preview(content)

    def add_signature(self):

        if self.document is None:
            return

        self.repeat_text_mode = False
        content = create_signature_content(self)

        if content is None:
            return

        self.begin_content_preview(content)

    def add_image(self):

        if self.document is None:
            return

        self.repeat_text_mode = False
        content = create_image_content(self)

        if content is None:
            return

        self.begin_content_preview(content)

    def add_qr_code(self):

        if self.document is None:
            return

        self.repeat_text_mode = False

        content = create_qr_content(self)
        if content is not None:
            self.begin_content_preview(content)

    # * Activate a floating preview immediately after content entry.
    def begin_content_preview(self, content, x=None, y=None):
        if self.document is None or content is None:
            return False

        if x is None or y is None:
            view = self.graphics_view
            cursor_position = view.viewport().mapFromGlobal(QCursor.pos())
            scene_position = view.mapToScene(cursor_position)
            x = scene_position.x() / self.zoom_level
            y = scene_position.y() / self.zoom_level

        position = self.constrain_content_position(content, x, y)
        if position is None:
            self.pending_content = None
            self.repeat_text_mode = False
            QMessageBox.warning(
                self, "Content Cannot Fit",
                "The content could not be loaded or is too large for this page."
            )
            return False

        self.selected_content = None
        self.selected_text_block = None
        self.selected_image_region = None
        self.selected_movable_text = None
        self.preview_content = {
            "content": content,
            "x": position[0],
            "y": position[1],
        }
        self.pending_content = None
        self.repeat_text_mode = False
        debug_print("Move the preview into position, then click to place it.")
        self.render_page()
        return True

    def open_pdf(self):
        open_pdf_file(self)

    def save_pdf_as(self):
        save_pdf_as_file(self)

    def print_pdf(self):
        print_pdf_file(self)

    def close_pdf(self):
        close_pdf_file(self)

    def reset_document(self):
        reset_pdf_file(self)

    def previous_page(self):
        self.selected_movable_text = None
        go_to_previous_page(self)

    def next_page(self):
        self.selected_movable_text = None
        go_to_next_page(self)

    def zoom_in(self):
        zoom_page_in(self)

    def zoom_out(self):
        zoom_page_out(self)

    def render_page(self):
        render_pdf_page(self)

    # * Determine whether new content is awaiting placement.
    def is_content_placement_active(self):
        return self.document is not None and (
                self.pending_content is not None
                or self.preview_content is not None
        )

    # * Constrain content anchors using their full bounds, including baselines.
    def constrain_content_position(self, content, x, y):
        if self.document is None:
            return None

        key = (self.document, self.current_page, content.copy())
        cached = getattr(self, "_placement_bounds_cache", None)
        if cached is None or cached[0] != key:
            bounds = get_content_bounds(content, 0, 0)
            if bounds is None:
                return None
            page = self.document.load_page(self.current_page).rect
            self._placement_bounds_cache = (key, bounds, page)
        else:
            _, bounds, page = cached
        return self.constrain_bounds_position(bounds, page, x, y)

    @staticmethod
    def constrain_bounds_position(bounds, page, x, y):
        min_x = page.x0 - bounds.x0
        max_x = page.x1 - bounds.x1
        min_y = page.y0 - bounds.y0
        max_y = page.y1 - bounds.y1

        if min_x > max_x or min_y > max_y:
            return None

        return (
            min(max(x, min_x), max_x),
            min(max(y, min_y), max_y),
        )

    # * Find movable content at the clicked position.
    def find_movable_text_at(self, x, y):
        if self.document is None:
            return None

        for item in reversed(self.movable_text_items):
            if item["page"] != self.current_page:
                continue

            bounds = get_content_bounds(
                item["content"],
                item["x"],
                item["y"],
            )

            if bounds is None:
                continue

            if bounds.contains(fitz.Point(x, y)):
                return item

        return None

    def handle_pdf_click(self, x, y, shift_pressed=False):

        x = x / self.zoom_level
        y = y / self.zoom_level

        self.last_click_x = x
        self.last_click_y = y

        debug_print(
            f"Stored X={self.last_click_x}, "
            f"Stored Y={self.last_click_y}"
        )

        debug_print(
            f"Pending content at click: {self.pending_content}"
        )

        if self.preview_content is not None:

            position = self.constrain_content_position(
                self.preview_content["content"], x, y
            )
            if position is None:
                return
            self.preview_content["x"], self.preview_content["y"] = position

            debug_print(
                f"Committing preview at X={self.preview_content['x']}, "
                f"Y={self.preview_content['y']}"
            )

            self.apply_preview_content()
            return

        if self.pending_content is None:

            # * Check whether the user clicked newly added text.
            movable_item = self.find_movable_text_at(x, y)

            if movable_item is not None:
                self.selected_movable_text = movable_item
                self.dragging_movable_text = True

                self.movable_text_drag_offset_x = (
                        x - movable_item["x"]
                )

                self.movable_text_drag_offset_y = (
                        y - movable_item["y"]
                )

                self.selected_content = None
                self.selected_text_block = None

                self.render_page()
                return

            self.selected_movable_text = None

            self.inspect_pdf_click(x, y)

            # * Prepare selected PDF text for repositioning.
            if self.selected_text_block is not None:

                self.dragging_existing_text = True
                self.existing_text_drag_start_x = x
                self.existing_text_drag_start_y = y
                self.existing_text_drag_page = self.current_page

                self.existing_text_drag_block = (
                    self.selected_text_block.copy()
                )

            # * Handle existing PDF images and QR codes.
            elif (
                    self.selected_content is not None
                    and self.selected_content["type"] == "Image"
            ):

                if shift_pressed:

                    # * Select an image region for replacement.
                    self.is_selecting_region = True
                    self.region_start_x = x
                    self.region_start_y = y
                    self.region_end_x = x
                    self.region_end_y = y
                    self.selected_image_region = None

                    debug_print(
                        f"Started image-region selection at X={x}, Y={y}"
                    )

                else:

                    # * Prepare the entire image for repositioning.
                    self.dragging_existing_image = True
                    self.existing_image_drag_start_x = x
                    self.existing_image_drag_start_y = y
                    self.existing_image_drag_page = self.current_page

                    self.existing_image_drag_block = (
                        self.selected_content.copy()
                    )

            return

        self.begin_content_preview(self.pending_content, x, y)

    # * Prepare a temporary PDF for existing-text dragging.
    def prepare_existing_text_preview(self):

        if (
                self.document is None
                or self.existing_text_drag_block is None
        ):
            return False

        preview_document = None

        try:

            preview_document = fitz.open(
                "pdf",
                self.document.tobytes(),
            )

            page = preview_document.load_page(self.current_page)

            original_rect = fitz.Rect(
                self.existing_text_drag_block["bounds"]
            )

            spans = []

            # * Capture the original text and formatting.
            for block in page.get_text("dict")["blocks"]:

                if block.get("type") != 0:
                    continue

                for line in block["lines"]:

                    for span in line["spans"]:

                        span_rect = fitz.Rect(span["bbox"])

                        if original_rect.contains(span_rect):

                            if tuple(line["dir"]) != (1.0, 0.0):
                                preview_document.close()
                                return False

                            spans.append(span)

            if not spans:
                preview_document.close()
                return False

            # * Remove text from the temporary page only.
            page.add_redact_annot(
                original_rect,
                fill=False,
            )

            page.apply_redactions(
                images=0,
                graphics=0,
                text=0,
            )

            self.existing_text_preview_document = preview_document
            self.existing_text_preview_spans = spans
            self.existing_text_drag_delta_x = 0
            self.existing_text_drag_delta_y = 0

            return True

        except Exception as error:

            if preview_document is not None:
                preview_document.close()

            debug_print(f"Text drag preview failed: {error}")

            return False

    # * Prepare the background and image once per drag.
    def prepare_existing_image_preview(self):

        if (
                self.document is None
                or self.existing_image_drag_block is None
        ):
            return False

        preview_document = None

        try:

            preview_document = fitz.open(
                "pdf",
                self.document.tobytes(),
            )

            page = preview_document.load_page(
                self.existing_image_drag_page
            )

            xref = self.existing_image_drag_block["xref"]

            # * Prevent unintended changes to reused images.
            if len(page.get_image_rects(xref)) != 1:
                preview_document.close()
                return False

            for other_page in preview_document:

                if other_page.number == page.number:
                    continue

                if other_page.get_image_rects(xref):
                    preview_document.close()
                    return False

            # * Extract the image once.
            image_data = preview_document.extract_image(xref)

            if not image_data:
                preview_document.close()
                return False

            image_stream = image_data["image"]
            mask_xref = image_data.get("smask", 0)

            if mask_xref:
                image_pixmap = fitz.Pixmap(
                    preview_document,
                    xref,
                )

                mask_pixmap = fitz.Pixmap(
                    preview_document,
                    mask_xref,
                )

                combined_pixmap = fitz.Pixmap(
                    image_pixmap,
                    mask_pixmap,
                )

                image_stream = combined_pixmap.tobytes("png")

            # * Decode the image once for live rendering.
            cached_image = QImage.fromData(image_stream)

            if cached_image.isNull():
                preview_document.close()
                print("Image drag preview failed: Unable to decode image.")
                return False

            # * Remove the image from the temporary background.
            page.delete_image(xref)

            # * Cache the decoded image and original bounds.
            self.existing_image_preview_data = {
                "image": cached_image,
                "bounds": self.existing_image_drag_block["bounds"],
            }

            self.existing_image_preview_document = preview_document
            self.existing_image_drag_delta_x = 0
            self.existing_image_drag_delta_y = 0

            invalidate_render_cache(self)

            return True

        except Exception as error:

            if preview_document is not None:
                preview_document.close()

            debug_print(f"Image drag preview failed: {error}")

            return False

    def handle_pdf_move(self, x, y):

        x = x / self.zoom_level
        y = y / self.zoom_level

        # * Reposition existing PDF images while dragging.
        if self.dragging_existing_image:

            delta_x = x - self.existing_image_drag_start_x
            delta_y = y - self.existing_image_drag_start_y

            distance = (delta_x ** 2 + delta_y ** 2) ** 0.5

            # * Prepare the temporary background only once.
            if self.existing_image_preview_document is None:

                if distance < self.existing_image_drag_threshold:
                    return

                if not self.prepare_existing_image_preview():
                    return

            # * Validate the destination against the page boundaries.
            page = self.document.load_page(
                self.existing_image_drag_page
            )

            original_rect = fitz.Rect(
                self.existing_image_drag_block["bounds"]
            )

            position = self.constrain_bounds_position(
                original_rect, page.rect, delta_x, delta_y
            )
            if position is None:
                return
            delta_x, delta_y = position

            # * Update the image position.
            self.existing_image_drag_delta_x = delta_x
            self.existing_image_drag_delta_y = delta_y

            self.render_page()
            return

        # * Reposition existing PDF text while dragging.
        if self.dragging_existing_text:

            delta_x = x - self.existing_text_drag_start_x
            delta_y = y - self.existing_text_drag_start_y

            distance = (delta_x ** 2 + delta_y ** 2) ** 0.5

            # * Prepare the temporary background only once.
            if self.existing_text_preview_document is None:

                if distance < self.existing_text_drag_threshold:
                    return

                if not self.prepare_existing_text_preview():
                    return

            page = self.document.load_page(self.existing_text_drag_page)
            bounds = fitz.Rect(self.existing_text_drag_block["bounds"])
            position = self.constrain_bounds_position(
                bounds, page.rect, delta_x, delta_y
            )
            if position is None:
                return
            delta_x, delta_y = position

            # * Update the text position.
            self.existing_text_drag_delta_x = delta_x
            self.existing_text_drag_delta_y = delta_y

            self.render_page()
            return

        # * Reposition newly added content while dragging.
        if (
                self.dragging_movable_text
                and self.selected_movable_text is not None
        ):
            position = self.constrain_content_position(
                self.selected_movable_text["content"],
                x - self.movable_text_drag_offset_x,
                y - self.movable_text_drag_offset_y,
            )
            if position is None:
                return
            self.selected_movable_text["x"], self.selected_movable_text["y"] = position

            self.render_page()
            return

        # * Update the selected image region.
        if self.is_selecting_region:
            self.region_end_x = x
            self.region_end_y = y

            self.selected_image_region = build_selected_image_region(
                self.document.load_page(self.current_page),
                self.region_start_x,
                self.region_start_y,
                self.region_end_x,
                self.region_end_y,
            )

            self.render_page()
            return

        # * Reposition content awaiting final placement.
        if self.preview_content is None:
            return

        position = self.constrain_content_position(
            self.preview_content["content"], x, y
        )
        if position is None:
            return
        self.preview_content["x"], self.preview_content["y"] = position

        self.render_page()

    def handle_pdf_release(self, x, y):

        x = x / self.zoom_level
        y = y / self.zoom_level

        # * Finish repositioning existing PDF images.
        if self.dragging_existing_image:

            # * Commit the last valid preview position.
            delta_x = self.existing_image_drag_delta_x
            delta_y = self.existing_image_drag_delta_y

            selected_block = self.existing_image_drag_block
            page_number = self.existing_image_drag_page

            # * Close and clear the temporary image preview.
            if self.existing_image_preview_document is not None:
                self.existing_image_preview_document.close()

            self.existing_image_preview_document = None
            self.existing_image_preview_data = None
            self.existing_image_drag_delta_x = 0
            self.existing_image_drag_delta_y = 0

            # * Discard the temporary background rendering.
            invalidate_render_cache(self)

            # * Clear existing-image drag state.
            self.dragging_existing_image = False
            self.existing_image_drag_start_x = None
            self.existing_image_drag_start_y = None
            self.existing_image_drag_page = None
            self.existing_image_drag_block = None

            distance = (delta_x ** 2 + delta_y ** 2) ** 0.5

            if distance < self.existing_image_drag_threshold:
                self.render_page()
                return

            if (
                    self.document is None
                    or page_number != self.current_page
            ):
                self.render_page()
                return

            moved_document = move_image_block(
                self.document,
                page_number,
                selected_block,
                delta_x,
                delta_y,
            )

            if moved_document is None:
                self.render_page()

                QMessageBox.warning(
                    self,
                    "Move Image Failed",
                    "The selected image could not be repositioned.",
                )

                return

            previous_document = self.document
            self.document = moved_document
            previous_document.close()

            self.has_unsaved_changes = True
            self.selected_content = None
            self.selected_text_block = None
            self.selected_image_region = None

            self.render_page()
            return

        # * Finish repositioning existing PDF text.
        if self.dragging_existing_text:

            delta_x = self.existing_text_drag_delta_x
            delta_y = self.existing_text_drag_delta_y

            selected_block = self.existing_text_drag_block
            page_number = self.existing_text_drag_page

            # * Close and clear the temporary drag preview.
            if self.existing_text_preview_document is not None:
                self.existing_text_preview_document.close()

            self.existing_text_preview_document = None
            self.existing_text_preview_spans = []
            self.existing_text_drag_delta_x = 0
            self.existing_text_drag_delta_y = 0

            invalidate_render_cache(self)

            # * Clear existing-text drag state.
            self.dragging_existing_text = False
            self.existing_text_drag_start_x = None
            self.existing_text_drag_start_y = None
            self.existing_text_drag_page = None
            self.existing_text_drag_block = None

            distance = (delta_x ** 2 + delta_y ** 2) ** 0.5

            if distance < self.existing_text_drag_threshold:
                self.render_page()
                return

            if (
                    self.document is None
                    or page_number != self.current_page
            ):
                self.render_page()
                return

            moved_document = move_text_block(
                self.document,
                page_number,
                selected_block,
                delta_x,
                delta_y,
            )

            if moved_document is None:
                self.render_page()

                QMessageBox.warning(
                    self,
                    "Move Text Failed",
                    "The selected text could not be repositioned.",
                )

                return

            previous_document = self.document
            self.document = moved_document
            previous_document.close()

            self.has_unsaved_changes = True
            self.selected_content = None
            self.selected_text_block = None

            self.render_page()
            return

        # * Finish repositioning newly added text.
        if self.dragging_movable_text:
            # * Preserve the last constrained position from mouse movement.
            self.dragging_movable_text = False
            self.has_unsaved_changes = True

            self.render_page()
            return

        # * Finish selecting an image region.
        if self.is_selecting_region:

            self.region_end_x = x
            self.region_end_y = y

            self.selected_image_region = build_selected_image_region(
                self.document.load_page(self.current_page),
                self.region_start_x,
                self.region_start_y,
                self.region_end_x,
                self.region_end_y,
            )

            self.is_selecting_region = False

            if self.selected_image_region is not None:
                x0, y0, x1, y1 = self.selected_image_region["bounds"]

                debug_print("Image region selected:")

                debug_print(
                    f"Bounds: X={x0:.2f} to {x1:.2f}, "
                    f"Y={y0:.2f} to {y1:.2f}"
                )

            self.render_page()
            return

    def apply_preview_content(self):

        apply_preview(self)

    def inspect_pdf_click(self, x, y):

        self.selected_image_region = None
        self.is_selecting_region = False

        if self.document is None:
            self.selected_content = None
            self.selected_text_block = None

            debug_print("No PDF is open.")
            return

        page = self.document.load_page(self.current_page)

        self.selected_content = build_selected_content(
            page,
            x,
            y,
        )

        if self.selected_content is None:
            self.selected_text_block = None

            debug_print("No editable content found at that location.")

            self.render_page()
            return

        x0, y0, x1, y1 = self.selected_content["bounds"]
        content_type = self.selected_content["type"]

        debug_print(f"Clicked {content_type.lower()} block:")

        debug_print(
            f"Bounds: X={x0:.2f} to {x1:.2f}, "
            f"Y={y0:.2f} to {y1:.2f}"
        )

        if content_type == "Text":

            self.selected_text_block = self.selected_content

            debug_print(f"Text: {self.selected_text_block['text']}")

            debug_print(
                f"Font: {self.selected_text_block['font_name']}, "
                f"Size: {self.selected_text_block['font_size']}, "
                f"Color: {self.selected_text_block['color']}"
            )

            debug_print(
                f"Line height: "
                f"{self.selected_text_block['line_height']}"
            )

        elif content_type == "Image":

            self.selected_text_block = None

            debug_print(f"XREF: {self.selected_content['xref']}")

            debug_print(
                f"Image size: {self.selected_content['width']:.2f} x "
                f"{self.selected_content['height']:.2f} points"
            )

        self.render_page()

    # * Select content without initiating a drag and show available actions.
    def show_content_context_menu(self, x, y, global_position):
        if self.document is None or self.is_content_placement_active():
            return
        if (self.dragging_movable_text or self.dragging_existing_text
                or self.dragging_existing_image or self.is_selecting_region):
            return

        x /= self.zoom_level
        y /= self.zoom_level
        self.last_click_x, self.last_click_y = x, y
        item = self.find_movable_text_at(x, y)
        self.selected_movable_text = item
        self.selected_content = None
        self.selected_text_block = None
        self.selected_image_region = None

        menu = QMenu(self)
        if item is not None:
            if item["content"]["type"] == "Text":
                menu.addAction("Edit Text", self.view_edit_selected_text)
                menu.addAction("Delete Text", self.delete_content_block)
            elif item["content"]["type"] == "Date":
                menu.addAction("Edit Date", self.edit_selected_date)
                menu.addAction("Delete Date", self.delete_content_block)
            elif item["content"]["type"] == "Signature":
                menu.addAction("Edit Signature", self.edit_selected_signature)
                menu.addAction("Delete Signature", self.delete_content_block)
            elif item["content"]["type"] == "Image" and "qr_data" in item["content"]:
                menu.addAction("Edit QR Code", self.edit_movable_qr)
                menu.addAction("Resize QR Code", self.resize_movable_qr)
                menu.addAction("Delete QR Code", self.delete_content_block)
            elif item["content"]["type"] == "Image":
                menu.addAction("Replace Image", self.replace_movable_image)
                menu.addAction("Resize Image", self.resize_movable_image)
                menu.addAction("Delete Image", self.delete_content_block)
        else:
            self.inspect_pdf_click(x, y)
            if self.selected_text_block is not None:
                menu.addAction("Edit Text", self.view_edit_selected_text)
                menu.addAction("Delete Text", self.delete_content_block)
            elif self.selected_content is None:
                menu.addAction("Add Content", self.add_content)

        self.render_page()
        if not menu.isEmpty():
            menu.exec(global_position)
        menu.deleteLater()

    # * Edit selected PDF text and formatting.
    def view_edit_selected_text(self):
        if self.document is None or self.is_content_placement_active():
            return

        item = self.selected_movable_text
        if (
            item is not None
            and item["page"] == self.current_page
            and any(candidate is item for candidate in self.movable_text_items)
            and item["content"]["type"] == "Text"
        ):
            self.edit_movable_text(item)
            return

        if self.selected_text_block is None:
            QMessageBox.information(
                self,
                "No Text Selected",
                "Please select a text block first.",
            )
            return

        updated_block = show_edit_text_dialog(
            self,
            self.selected_text_block,
        )

        if updated_block is None:
            return

        original_block = self.selected_text_block
        self.selected_text_block = updated_block

        replaced = replace_text_block(
            self.document,
            self.current_page,
            self.selected_text_block,
        )

        if not replaced:
            self.selected_text_block = original_block

            QMessageBox.warning(
                self,
                "Edit Text Failed",
                "The updated text could not fit within the available area.",
            )
            return

        self.has_unsaved_changes = True
        invalidate_render_cache(self)
        self.selected_text_block = None
        self.selected_content = None
        self.render_page()

    # * Edit a newly placed date using its original date dialog.
    def edit_selected_date(self):
        item = self.selected_movable_text
        if (self.document is None or self.is_content_placement_active()
                or item is None or item["page"] != self.current_page
                or item["content"]["type"] != "Date"
                or not any(candidate is item for candidate in self.movable_text_items)):
            return
        new_content = create_date_content(self, item["content"])
        if new_content is None:
            return
        position = self.constrain_content_position(new_content, item["x"], item["y"])
        if position is None:
            QMessageBox.warning(self, "Edit Date Failed", "The updated date is too large for this page.")
            return
        item["content"] = new_content
        item["x"], item["y"] = position
        item.pop("graphics_cache", None)
        self.has_unsaved_changes = True
        self.render_page()

    # * Edit a newly placed signature using its original signature dialog.
    def edit_selected_signature(self):
        item = self.selected_movable_text
        if (self.document is None or self.is_content_placement_active()
                or item is None or item["page"] != self.current_page
                or item["content"]["type"] != "Signature"
                or not any(candisignature is item for candisignature in self.movable_text_items)):
            return
        new_content = create_signature_content(self, item["content"])
        if new_content is None:
            return
        position = self.constrain_content_position(new_content, item["x"], item["y"])
        if position is None:
            QMessageBox.warning(self, "Edit Signature Failed", "The updated signature is too large for this page.")
            return
        item["content"] = new_content
        item["x"], item["y"] = position
        item.pop("graphics_cache", None)
        self.has_unsaved_changes = True
        self.render_page()

    # * Validate a selected, uncommitted QR code.
    def get_selected_movable_qr(self):
        item = self.selected_movable_text
        if (self.document is None or self.is_content_placement_active()
                or item is None or item["page"] != self.current_page
                or item["content"]["type"] != "Image"
                or "qr_data" not in item["content"]
                or not any(candidate is item for candidate in self.movable_text_items)):
            return None
        return item

    def edit_movable_qr(self):
        item = self.get_selected_movable_qr()
        if item is None:
            return
        content = create_qr_content(self, item["content"])
        if content is not None:
            self.update_movable_image(item, content)

    def resize_movable_qr(self):
        item = self.get_selected_movable_qr()
        if item is None:
            return
        content = resize_qr_content(self, item["content"])
        if content is not None:
            self.update_movable_image(item, content)

    # * Validate the selected, uncommitted image.
    def get_selected_movable_image(self):
        item = self.selected_movable_text
        if (self.document is None or self.is_content_placement_active()
                or item is None or item["page"] != self.current_page
                or item["content"]["type"] != "Image"
                or "qr_data" in item["content"]
                or not any(candidate is item for candidate in self.movable_text_items)):
            return None
        return item

    def update_movable_image(self, item, content):
        position = self.constrain_content_position(content, item["x"], item["y"])
        if position is None:
            QMessageBox.warning(self, "Image Edit Failed",
                                "The image could not be loaded or is too large for this page.")
            return
        item["content"] = content
        item["x"], item["y"] = position
        item.pop("graphics_cache", None)
        self.has_unsaved_changes = True
        self.render_page()

    def replace_movable_image(self):
        item = self.get_selected_movable_image()
        if item is None:
            return
        path = choose_image_path(self, "Choose Replacement Image")
        if not path:
            return
        content = item["content"].copy()
        content["image_path"] = path
        self.update_movable_image(item, content)

    def resize_movable_image(self):
        item = self.get_selected_movable_image()
        if item is None:
            return
        size = choose_image_size(self, item["content"]["size"], "Resize Image")
        if size is None:
            return
        content = item["content"].copy()
        content["size"] = size
        self.update_movable_image(item, content)

    # * Edit newly placed text without modifying the underlying PDF.
    def edit_movable_text(self, item):
        content = item["content"]
        red, green, blue = (round(value * 255) for value in content["color"])
        selected_block = {
            "text": content["text"],
            "font_name": content["font"],
            "font_size": content["size"],
            "color": (red << 16) | (green << 8) | blue,
        }
        updated = show_edit_text_dialog(self, selected_block)
        if updated is None:
            return

        # * Newly placed text currently uses single-line rendering.
        if len(updated["text"].splitlines()) != 1 or "\n" in updated["text"]:
            QMessageBox.warning(
                self, "Edit Text Failed",
                "Newly added text must remain on a single line."
            )
            return

        color = updated["color"]
        new_content = content.copy()
        new_content.update({
            "text": updated["text"],
            "font": updated["font_name"],
            "size": updated["font_size"],
            "color": (
                ((color >> 16) & 255) / 255,
                ((color >> 8) & 255) / 255,
                (color & 255) / 255,
            ),
        })
        position = self.constrain_content_position(
            new_content, item["x"], item["y"]
        )
        if position is None:
            QMessageBox.warning(
                self, "Edit Text Failed",
                "The updated text is too large for this page."
            )
            return

        item["content"] = new_content
        item["x"], item["y"] = position
        item.pop("graphics_cache", None)
        self.has_unsaved_changes = True
        self.render_page()

    def replace_selected_text(self):

        if self.selected_text_block is None:
            return

        replaced = replace_text_block(
            self.document,
            self.current_page,
            self.selected_text_block,
        )

        if not replaced:
            return

        self.has_unsaved_changes = True
        invalidate_render_cache(self)
        self.selected_text_block = None

        self.render_page()

    def replace_selected_image(self):

        if (
                self.selected_content is None
                or self.selected_content["type"] != "Image"
        ):
            QMessageBox.information(
                self,
                "No Image Selected",
                "Please select an image first.",
            )

            return

        if self.selected_image_region is None:
            QMessageBox.information(
                self,
                "No Image Region Selected",
                "Please select the part of the image you want to replace.",
            )

            return

        replacement_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Replacement Image",
            "",
            "Image Files (*.png *.jpg *.jpeg *.bmp)",
        )

        if not replacement_path:
            return

        replaced = replace_image_block(
            self.document,
            self.current_page,
            self.selected_content,
            self.selected_image_region,
            replacement_path,
        )

        if not replaced:
            return

        self.has_unsaved_changes = True
        invalidate_render_cache(self)
        self.selected_content = None

        self.render_page()

    def delete_content_block(self):
        if self.document is None or self.is_content_placement_active():
            return
        item = self.selected_movable_text
        if (item is not None and item["page"] == self.current_page
                and item["content"]["type"] in ("Text", "Date", "Signature", "Image")
                and any(candidate is item for candidate in self.movable_text_items)):
            content_type = "QR Code" if "qr_data" in item["content"] else item["content"]["type"]
            answer = QMessageBox.question(
                self, f"Delete {content_type}", f"Delete the selected {content_type.lower()}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.movable_text_items[:] = [
                    candidate for candidate in self.movable_text_items
                    if candidate is not item
                ]
                self.selected_movable_text = None
                self.has_unsaved_changes = True
                self.render_page()
            return


        if self.selected_text_block is None:
            QMessageBox.information(
                self,
                "No Text Selected",
                "Please select a text block first.",
            )

            return

        confirmation_box = QMessageBox(self)

        confirmation_box.setWindowTitle("Delete Content Block")
        confirmation_box.setIcon(QMessageBox.Icon.Warning)
        confirmation_box.setText("Delete Content Block")

        confirmation_box.setInformativeText(
            "This will permanently delete the selected content "
            "block from the PDF.\n\n"
            "This action cannot be undone.\n\n"
            "Do you want to continue?"
        )

        confirmation_box.setStandardButtons(
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        confirmation_box.setDefaultButton(
            QMessageBox.StandardButton.No
        )

        confirmation = confirmation_box.exec()

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        deleted = delete_content_block(
            self.document,
            self.current_page,
            self.selected_text_block,
        )

        if not deleted:
            return

        self.has_unsaved_changes = True
        invalidate_render_cache(self)
        self.selected_text_block = None

        self.render_page()

