# * QR code generation and editing helpers.
import tempfile
from pathlib import Path
import qrcode
from PySide6.QtWidgets import QInputDialog, QMessageBox

_qr_temp_directory = tempfile.TemporaryDirectory(
    prefix="pdfedit_qr_"
)

def generate_qr_code(data: str, output_path=None) -> str:
    """Generate a QR code image and return its absolute file path."""
    if not data.strip():
        raise ValueError("QR code content cannot be empty.")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=5,
        border=4,
    )
    qr.add_data(data.strip())
    qr.make(fit=True)

    img = qr.make_image(
        fill_color="black",
        back_color="white",
    )

    temporary = output_path is None

    if temporary:
        with tempfile.NamedTemporaryFile(
            dir=_qr_temp_directory.name,
            prefix="qr_",
            suffix=".png",
            delete=False,
        ) as temp_file:
            output_path = temp_file.name

    output_path = Path(output_path).resolve()

    try:
        img.save(str(output_path))
    except Exception:
        if temporary:
            output_path.unlink(missing_ok=True)
        raise

    return str(output_path)


def create_qr_content(parent, existing=None):
    title = "Edit QR Code" if existing is not None else "Add QR Code"
    original = existing["qr_data"] if existing is not None else ""
    data, ok = QInputDialog.getText(parent, title, "Enter URL or text:", text=original)
    data = data.strip()
    if not ok or not data or (existing is not None and data == original):
        return None
    try:
        path = generate_qr_code(data)
    except Exception as error:
        QMessageBox.warning(parent, "QR Code Failed", str(error))
        return None
    content = existing.copy() if existing is not None else {"type": "Image", "size": "Small"}
    content.update({"image_path": path, "qr_data": data})
    return content


def resize_qr_content(parent, existing):
    sizes = ["Small", "Medium", "Large", "X-Large"]
    size, ok = QInputDialog.getItem(parent, "Resize QR Code", "QR Code Size:",
                                    sizes, sizes.index(existing["size"]), False)
    if not ok or size == existing["size"]:
        return None
    content = existing.copy()
    content["size"] = size
    return content
