from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout,
    QDialogButtonBox, QVBoxLayout,
)


def choose_image_path(parent, title="Select Image"):
    path, _ = QFileDialog.getOpenFileName(
        parent, title, "", "Images (*.png *.jpg *.jpeg *.bmp)"
    )
    return path or None


def choose_image_size(parent, default_size="Small", title="Add Image"):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    size_dropdown = QComboBox()
    size_dropdown.addItems(["Small", "Medium", "Large", "X-Large"])
    size_dropdown.setCurrentText(default_size)
    form_layout = QFormLayout()
    form_layout.addRow("Image Size:", size_dropdown)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
        "Add Image" if title == "Add Image" else "Resize Image"
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addLayout(form_layout)
    layout.addWidget(buttons)
    return size_dropdown.currentText() if dialog.exec() else None


def create_image_content(parent):
    path = choose_image_path(parent)
    if not path:
        return None
    size = choose_image_size(parent)
    if size is None:
        return None
    return {"type": "Image", "image_path": path, "size": size}
