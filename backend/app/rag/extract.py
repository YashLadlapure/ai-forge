"""Text extraction from uploaded files. Parsers are pure Python and bounded; nothing is executed."""

import io
from pathlib import PurePath

MAX_PDF_PAGES = 200
MAX_TEXT_CHARS = 200_000
ALLOWED = (".txt", ".md", ".markdown", ".pdf", ".docx")


class ExtractionError(Exception):
    """Safe to show to users."""


def extract_text(filename: str, data: bytes) -> str:
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED:
        raise ExtractionError(f"Unsupported file type. Use one of: {', '.join(ALLOWED)}")
    if ext in (".txt", ".md", ".markdown"):
        if b"\x00" in data[:4096]:
            raise ExtractionError("This does not look like a text file")
        text = data.decode("utf-8", errors="replace")
    elif ext == ".pdf":
        text = _pdf(data)
    else:
        text = _docx(data)
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise ExtractionError(
            "No text could be extracted from this file (scanned images are not read)"
        )
    if len(text) > MAX_TEXT_CHARS:
        raise ExtractionError(
            f"The text is longer than {MAX_TEXT_CHARS:,} characters; split the document"
        )
    return text


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Password-protected PDFs are not supported")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ExtractionError(f"PDFs are limited to {MAX_PDF_PAGES} pages")
        return "\n\n".join((p.extract_text() or "") for p in reader.pages)
    except ExtractionError:
        raise
    except (PyPdfError, ValueError, KeyError, OSError):
        raise ExtractionError("This PDF could not be read") from None


def _docx(data: bytes) -> str:
    import zipfile

    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ExtractionError("This Word file could not be read") from None
    parts: list[str] = []
    for p in doc.paragraphs:
        if not p.text.strip():
            continue
        level = p.style.name if p.style is not None else ""
        if level.startswith("Heading "):
            digits = level.split(" ", 1)[1]
            parts.append(f"{'#' * int(digits) if digits.isdigit() else '#'} {p.text.strip()}")
        else:
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n\n".join(parts)
