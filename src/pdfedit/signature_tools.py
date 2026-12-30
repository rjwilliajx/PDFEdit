import sys
from pathlib import Path
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QLineEdit,
    QVBoxLayout, QDialogButtonBox,
)
from debug_tools import debug_print

if getattr(sys, "frozen", False):
    FONT_DIR = Path(sys._MEIPASS) / "assets" / "fonts"
else:
    FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"

FONT_MAP = {
    "Great Vibes": FONT_DIR / "GreatVibes-Regular.ttf",
    "Allura": FONT_DIR / "allura-regular.ttf",
    "Dancing Script": FONT_DIR / "DancingScript-Regular.ttf",
}
SIZE_MAP = {"Conservative": 18, "Typical": 24, "Formal": 28, "Showpiece": 36}
COLOR_MAP = {"Black": (0, 0, 0), "Red": (1, 0, 0), "Blue": (0, 0, 1)}


def show_add_signature_dialog(parent, content=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Edit Signature" if content is not None else "Add Signature")
    signature_input = QLineEdit()
    style_dropdown = QComboBox()
    style_dropdown.addItems(list(FONT_MAP))
    signature_type_dropdown = QComboBox()
    signature_type_dropdown.addItems(list(SIZE_MAP))
    color_dropdown = QComboBox()
    color_dropdown.addItems(list(COLOR_MAP))

    if content is not None:
        signature_input.setText(content["text"])
        for name, path in FONT_MAP.items():
            if path.name == Path(content["fontfile"]).name:
                style_dropdown.setCurrentText(name)
                break
        for name, size in SIZE_MAP.items():
            if size == content["size"]:
                signature_type_dropdown.setCurrentText(name)
                break
        for name, color in COLOR_MAP.items():
            if color == tuple(content["color"]):
                color_dropdown.setCurrentText(name)
                break

    form_layout = QFormLayout()
    form_layout.addRow("Signature:", signature_input)
    form_layout.addRow("Style:", style_dropdown)
    form_layout.addRow("Signature Type:", signature_type_dropdown)
    form_layout.addRow("Color:", color_dropdown)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    buttons.addButton("Save Changes" if content is not None else "Add Signature",
                      QDialogButtonBox.ButtonRole.AcceptRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout()
    layout.addLayout(form_layout)
    layout.addWidget(buttons)
    dialog.setLayout(layout)
    if dialog.exec():
        return (signature_input.text(), style_dropdown.currentText(),
                signature_type_dropdown.currentText(), color_dropdown.currentText())
    return None, None, None, None


def create_signature_content(parent, content=None):
    signature_text, style_name, signature_type, color_name = show_add_signature_dialog(parent, content)
    if not signature_text or not signature_text.strip():
        return None
    debug_print(f"Using font: {FONT_MAP[style_name]}")
    debug_print(f"Signature type: {signature_type}, Size: {SIZE_MAP[signature_type]}")
    return {
        "type": "Signature",
        "text": signature_text,
        "fontfile": str(FONT_MAP[style_name]),
        "size": SIZE_MAP[signature_type],
        "color": COLOR_MAP[color_name],
    }
