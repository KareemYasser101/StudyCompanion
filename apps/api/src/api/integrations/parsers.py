from dataclasses import dataclass
import io
from typing import Any, Literal
import zipfile

import pymupdf
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

FileKind = Literal["pdf", "pptx"]

PDF_MIME = "application/pdf"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

_KIND_TO_MIME: dict[FileKind, str] = {
    "pdf": PDF_MIME,
    "pptx": PPTX_MIME,
}

_VALUE_TO_KIND: dict[str, FileKind] = {
    "pdf": "pdf",
    PDF_MIME: "pdf",
    "pptx": "pptx",
    PPTX_MIME: "pptx",
}


class ParseError(Exception):
    """Raised when a document cannot be parsed or its format is unsupported."""


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    text: str


def kind_to_mime(kind: FileKind) -> str:
    return _KIND_TO_MIME[kind]


def mime_to_kind(value: str) -> FileKind | None:
    return _VALUE_TO_KIND.get(value.strip().lower())


def detect_type(data: bytes) -> FileKind | None:
    """Detect supported document type (pdf or pptx) strictly from file content."""
    if not data:
        return None
    if data.startswith(b"%PDF"):
        return "pdf"

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if "ppt/presentation.xml" in archive.namelist():
                return "pptx"
    except (zipfile.BadZipFile, OSError):
        return None

    return None


def _extract_pdf(data: bytes) -> list[Page]:
    try:
        pages: list[Page] = []
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for number, page in enumerate(doc, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append(Page(number=number, text=text))
        return pages
    except Exception as exc:
        raise ParseError("Failed to extract text from PDF document.") from exc


def _extract_shapes_text(shapes: Any) -> list[str]:
    parts: list[str] = []
    for shape in shapes:
        if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP or hasattr(shape, "shapes"):
            nested = getattr(shape, "shapes", None)
            if nested is not None:
                parts.extend(_extract_shapes_text(nested))
                continue

        if getattr(shape, "has_text_frame", False):
            text = shape.text_frame.text.strip()
            if text:
                parts.append(text)

        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
    return parts


def _extract_pptx(data: bytes) -> list[Page]:
    try:
        presentation = Presentation(io.BytesIO(data))
        pages: list[Page] = []
        for number, slide in enumerate(presentation.slides, start=1):
            parts = _extract_shapes_text(slide.shapes)
            if getattr(slide, "has_notes_slide", False):
                notes_frame = getattr(slide.notes_slide, "notes_text_frame", None)
                if notes_frame is not None:
                    notes_text = notes_frame.text.strip()
                    if notes_text:
                        parts.append(notes_text)
            text = "\n".join(parts).strip()
            if text:
                pages.append(Page(number=number, text=text))
        return pages
    except Exception as exc:
        raise ParseError("Failed to extract text from PPTX presentation.") from exc


def extract(data: bytes, kind: str) -> list[Page]:
    """Extract non-empty text pages/slides (1-based) from PDF or PPTX bytes."""
    normalized = mime_to_kind(kind)
    if normalized == "pdf":
        return _extract_pdf(data)
    if normalized == "pptx":
        return _extract_pptx(data)
    raise ParseError(f"Unsupported document kind: {kind}")
