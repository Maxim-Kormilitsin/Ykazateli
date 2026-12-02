from __future__ import annotations

import zlib
from app.models import PageFormat, SheetConfig
from app.renderer import render_sheet_image

MM_TO_PT = 72.0 / 25.4

PAGE_SPECS = {
    "A3": {
        "width_mm": 420.0,
        "height_mm": 297.0,
        "margin_mm": 10.0,
    },
    "A4": {
        "width_mm": 297.0,
        "height_mm": 210.0,
        "margin_mm": 10.0,
    },
}


def build_pdf_bytes(sheets: list[SheetConfig], fmt: PageFormat) -> bytes:
    """
    Builds a multi-page lossless PDF directly without Word raster tiling.
    Each page embeds one contiguous FlateDecode RGB image inside exact A3/A4 landscape margins,
    completely eliminating white tile grid seams.
    """
    filtered = [s for s in sheets if s.format == fmt]
    if not filtered:
        raise ValueError(f"Нет листов формата {fmt} для генерации PDF.")

    spec = PAGE_SPECS[fmt]
    page_w_pt = spec["width_mm"] * MM_TO_PT
    page_h_pt = spec["height_mm"] * MM_TO_PT
    avail_w_pt = (spec["width_mm"] - 2.0 * spec["margin_mm"]) * MM_TO_PT
    avail_h_pt = (spec["height_mm"] - 2.0 * spec["margin_mm"]) * MM_TO_PT

    # PDF object IDs:
    # 1 = Catalog, 2 = Pages
    # Per page i (0-based):
    #   page_id = 3 + i * 3
    #   content_id = 4 + i * 3
    #   image_id = 5 + i * 3
    objects: dict[int, bytes] = {}
    page_ids: list[int] = []

    for idx, sheet in enumerate(filtered):
        page_id = 3 + idx * 3
        content_id = 4 + idx * 3
        image_id = 5 + idx * 3
        page_ids.append(page_id)

        img = render_sheet_image(sheet, mode="print")
        if img.mode != "RGB":
            img = img.convert("RGB")
        w_px, h_px = img.size
        compressed_rgb = zlib.compress(img.tobytes(), level=6)

        scale = min(avail_w_pt / w_px, avail_h_pt / h_px)
        draw_w_pt = w_px * scale
        draw_h_pt = h_px * scale
        x_pt = (page_w_pt - draw_w_pt) / 2.0
        y_pt = (page_h_pt - draw_h_pt) / 2.0

        content_stream = (
            f"q {draw_w_pt:.4f} 0 0 {draw_h_pt:.4f} {x_pt:.4f} {y_pt:.4f} cm /Im0 Do Q\n"
        ).encode("ascii")

        objects[image_id] = (
            f"<< /Type /XObject /Subtype /Image /Width {w_px} /Height {h_px} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode "
            f"/Length {len(compressed_rgb)} >>\nstream\n"
        ).encode("ascii") + compressed_rgb + b"\nendstream"

        objects[content_id] = (
            f"<< /Length {len(content_stream)} >>\nstream\n".encode("ascii")
            + content_stream
            + b"endstream"
        )

        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {page_w_pt:.4f} {page_h_pt:.4f}] "
            f"/Resources << /ProcSet [/PDF /ImageC] /XObject << /Im0 {image_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    total_objs = 2 + len(filtered) * 3
    out = bytearray()
    out.extend(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    offsets: list[int] = [0] * (total_objs + 1)
    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {total_objs + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        out.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))

    out.extend(
        f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)
