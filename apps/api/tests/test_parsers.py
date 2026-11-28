import pytest

from api.integrations.parsers import ParseError, detect_type, extract
from tests.fixtures import (
    make_docx_zip_bytes,
    make_pdf_bytes,
    make_pptx_bytes,
    make_scanned_pdf_bytes,
)


def test_detect_type_by_content() -> None:
    pdf_bytes = make_pdf_bytes(["Hello PDF"])
    pptx_bytes = make_pptx_bytes(["Hello PPTX"])
    docx_bytes = make_docx_zip_bytes()

    assert detect_type(pdf_bytes) == "pdf"
    assert detect_type(pptx_bytes) == "pptx"
    assert detect_type(docx_bytes) is None
    assert detect_type(b"plain text file") is None
    assert detect_type(b"") is None


def test_extract_pdf_preserves_page_numbers_and_skips_empty() -> None:
    pdf_bytes = make_pdf_bytes(["Page one content", "", "Page three content"])
    pages = extract(pdf_bytes, "pdf")

    assert [(p.number, p.text) for p in pages] == [
        (1, "Page one content"),
        (3, "Page three content"),
    ]


def test_extract_scanned_pdf_returns_empty_list() -> None:
    scanned = make_scanned_pdf_bytes()
    assert detect_type(scanned) == "pdf"
    assert extract(scanned, "application/pdf") == []


def test_extract_pptx_preserves_slide_numbers_and_tables() -> None:
    pptx_bytes = make_pptx_bytes(
        ["Intro slide", "", "Algorithms overview", "Summary slide"],
        table_on_slide=(3, [["Term", "Meaning"], ["CPU", "Processor"]]),
    )
    pages = extract(pptx_bytes, "pptx")

    assert [p.number for p in pages] == [1, 3, 4]
    assert "Intro slide" in pages[0].text
    assert "Algorithms overview" in pages[1].text
    assert "Term | Meaning" in pages[1].text
    assert "CPU | Processor" in pages[1].text
    assert "Summary slide" in pages[2].text


def test_extract_rejects_unsupported_kind() -> None:
    with pytest.raises(ParseError):
        extract(b"abc", "docx")
