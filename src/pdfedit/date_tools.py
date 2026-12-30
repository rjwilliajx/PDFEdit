from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QFormLayout, QPushButton,
    QVBoxLayout, QDialogButtonBox, QMessageBox,
)

DATE_FORMATS = {
    "MM/DD/YYYY": "MM/dd/yyyy",
    "MM-DD-YYYY": "MM-dd-yyyy",
    "Month DD, YYYY": "MMMM d, yyyy",
    "YYYY-MM-DD": "yyyy-MM-dd",
}
COLOR_MAP = {
    "Black": (0, 0, 0),
    "Red": (1, 0, 0),
    "Blue": (0, 0, 1),
}


def show_add_date_dialog(parent, content=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Edit Date" if content is not None else "Add Date")

    date_picker = QDateEdit()
    date_picker.setCalendarPopup(True)
    date_picker.setDate(QDate.currentDate())

    format_dropdown = QComboBox()
    format_dropdown.addItems(list(DATE_FORMATS))
    font_dropdown = QComboBox()
    font_dropdown.addItems(["Helvetica", "Times-Roman", "Courier"])
    size_dropdown = QComboBox()
    size_dropdown.addItems(["8", "10", "12", "14", "18", "24", "36"])
    color_dropdown = QComboBox()
    color_dropdown.addItems(list(COLOR_MAP))

    if content is not None:
        # * Recover the original date and format from its displayed text.
        for label, pattern in DATE_FORMATS.items():
            parsed = QDate.fromString(content["text"], pattern)
            if parsed.isValid():
                date_picker.setDate(parsed)
                format_dropdown.setCurrentText(label)
                break
        else:
            QMessageBox.warning(parent, "Edit Date Failed", "The original date format could not be recognized.")
            return None, None, None, None, None
        font_dropdown.setCurrentText(content["font"])
        size_dropdown.setCurrentText(str(content["size"]))
        for name, color in COLOR_MAP.items():
            if tuple(content["color"]) == color:
                color_dropdown.setCurrentText(name)
                break

    form_layout = QFormLayout()
    form_layout.addRow("Date:", date_picker)
    form_layout.addRow("Format:", format_dropdown)
    form_layout.addRow("Font:", font_dropdown)
    form_layout.addRow("Size:", size_dropdown)
    form_layout.addRow("Color:", color_dropdown)

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    action = buttons.addButton("Save Changes" if content is not None else "Add Date", QDialogButtonBox.ButtonRole.AcceptRole)
    action.clicked.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout()
    layout.addLayout(form_layout)
    layout.addWidget(buttons)
    dialog.setLayout(layout)

    if dialog.exec():
        return (date_picker.date(), format_dropdown.currentText(),
                font_dropdown.currentText(), int(size_dropdown.currentText()),
                color_dropdown.currentText())
    return None, None, None, None, None


def create_date_content(parent, content=None):
    selected_date, date_format, font_name, font_size, color_name = show_add_date_dialog(parent, content)
    if selected_date is None:
        return None
    return {
        "type": "Date",
        "text": selected_date.toString(DATE_FORMATS[date_format]),
        "font": font_name,
        "size": font_size,
        "color": COLOR_MAP[color_name],
    }
