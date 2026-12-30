# * Image editing helper functions.
# * Replace the currently selected image while preserving its original bounds.
import fitz
from PIL import Image, ImageOps
from io import BytesIO
from debug_tools import debug_print
def replace_selected_image(
    document,
    page_number,
    selected_image,
    selected_image_region,
    replacement_path,
):

    if document is None:
        return False

    if selected_image is None:
        return False

    if selected_image.get("type") != "Image":
        return False

    if selected_image_region is None:
        return False

    if selected_image_region.get("type") != "ImageRegion":
        return False

    x0, y0, x1, y1 = selected_image_region["bounds"]
    image_rect = (x0, y0, x1, y1)

    debug_print("Replace selected image called.")
    debug_print(f"Original bounds: {selected_image['bounds']}")
    debug_print(f"Original XREF: {selected_image['xref']}")
    debug_print(f"Replacement file: {replacement_path}")
    debug_print(f"Selected region bounds: {image_rect}")

    page = document.load_page(page_number)
    # Load the replacement and correct EXIF orientation.
    with Image.open(replacement_path) as source_image:
        replacement_image = ImageOps.exif_transpose(source_image)
        replacement_image = replacement_image.convert("RGB")

    # Calculate dimensions that fit inside the green selection.
    target_width = x1 - x0
    target_height = y1 - y0

    image_width, image_height = replacement_image.size

    scale = min(
        target_width / image_width,
        target_height / image_height,
    )

    scaled_width = image_width * scale
    scaled_height = image_height * scale

    # Center the replacement inside the selected region.
    left = x0 + (target_width - scaled_width) / 2
    top = y0 + (target_height - scaled_height) / 2

    replacement_rect = fitz.Rect(
        left,
        top,
        left + scaled_width,
        top + scaled_height,
    )

    # Encode the corrected image in memory.
    image_buffer = BytesIO()
    replacement_image.save(image_buffer, format="PNG")

    # Insert the corrected image.
    page = document.load_page(page_number)

    page.insert_image(
        replacement_rect,
        stream=image_buffer.getvalue(),
        keep_proportion=True,
    )

    return True

# * Reposition an existing PDF image.
def move_selected_image(
    document,
    page_number,
    selected_image,
    delta_x,
    delta_y,
):

    if document is None or selected_image is None:
        print("Move rejected: No document or selected image.")
        return None

    if selected_image.get("type") != "Image":
        print("Move rejected: Selected content is not an image.")
        return None

    working_document = None

    try:

        working_document = fitz.open(
            "pdf",
            document.tobytes(),
        )

        page = working_document.load_page(page_number)

        original_rect = fitz.Rect(
            selected_image["bounds"]
        )

        destination_rect = original_rect + (
            delta_x,
            delta_y,
            delta_x,
            delta_y,
        )

        if not page.rect.contains(destination_rect):
            print("Move rejected: Destination outside page bounds.")
            print(f"Destination: {destination_rect}")
            print(f"Page bounds: {page.rect}")
            working_document.close()
            return None

        xref = selected_image["xref"]

        # * Prevent unintended changes to reused images.
        occurrences = page.get_image_rects(xref)

        if len(occurrences) != 1:
            print(
                f"Move rejected: Found {len(occurrences)} "
                f"image occurrences for XREF {xref}."
            )
            working_document.close()
            return None

        for other_page in working_document:

            if other_page.number == page_number:
                continue

            if other_page.get_image_rects(xref):
                print(
                    f"Move rejected: Image shared with "
                    f"page {other_page.number + 1}."
                )
                working_document.close()
                return None

        # * Capture the original image and transparency.
        image_data = working_document.extract_image(xref)

        if not image_data:
            print(f"Move rejected: Unable to extract image XREF {xref}.")
            working_document.close()
            return None

        image_stream = image_data["image"]

        mask_xref = image_data.get("smask", 0)

        if mask_xref:

            image_pixmap = fitz.Pixmap(
                working_document,
                xref,
            )

            mask_pixmap = fitz.Pixmap(
                working_document,
                mask_xref,
            )

            combined_pixmap = fitz.Pixmap(
                image_pixmap,
                mask_pixmap,
            )

            image_stream = combined_pixmap.tobytes("png")

        # * Remove the original image.
        page.delete_image(xref)

        # * Insert the image at its new position.
        page.insert_image(
            destination_rect,
            stream=image_stream,
            keep_proportion=False,
        )

        return working_document

    except Exception as error:

        if working_document is not None:
            working_document.close()

        print(f"Image repositioning failed: {error}")

        return None