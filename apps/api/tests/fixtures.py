import io
import zipfile

import pymupdf
from pptx import Presentation
from pptx.util import Inches


def make_pdf_bytes(pages: list[str]) -> bytes:
    """Create an in-memory PDF with one page per entry in `pages`."""
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def make_scanned_pdf_bytes() -> bytes:
    """Create a PDF containing only an image rectangle and zero text."""
    doc = pymupdf.open()
    page = doc.new_page()
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pixmap.clear_with(200)
    page.insert_image(pymupdf.Rect(50, 50, 150, 150), pixmap=pixmap)
    data = doc.tobytes()
    doc.close()
    return data


def make_pptx_bytes(
    slides: list[str],
    *,
    table_on_slide: tuple[int, list[list[str]]] | None = None,
) -> bytes:
    """Create an in-memory PPTX with one slide per entry in `slides`."""
    prs = Presentation()
    blank_layout = prs.slide_layouts[6]
    for idx, text in enumerate(slides, start=1):
        slide = prs.slides.add_slide(blank_layout)
        if text:
            textbox = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1.5))
            textbox.text_frame.text = text
        if table_on_slide is not None and table_on_slide[0] == idx:
            rows_data = table_on_slide[1]
            table_shape = slide.shapes.add_table(
                len(rows_data),
                len(rows_data[0]),
                Inches(1),
                Inches(3),
                Inches(6),
                Inches(1.5),
            )
            for r_idx, row in enumerate(rows_data):
                for c_idx, cell_text in enumerate(row):
                    table_shape.table.cell(r_idx, c_idx).text = cell_text
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_docx_zip_bytes() -> bytes:
    """Create a minimal .docx-like ZIP archive (without ppt/presentation.xml)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document><w:body><w:p>Hello</w:p></w:body></w:document>")
    return buf.getvalue()
