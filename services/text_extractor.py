"""Resume text extraction and cleaning service for PDF, DOCX, and TXT files."""

from dataclasses import dataclass, field
import re
from docx import Document
from PyPDF2 import PdfReader


class OCRRequiredError(Exception):
    """Raised when a PDF contains pages but no extractable text layer (likely scanned)."""


class TextExtractionError(Exception):
    """Raised when text extraction fails due to corruption or unsupported structure."""


@dataclass
class ExtractionResult:
    text: str
    raw_text: str
    page_count: int = 1
    ocr_required: bool = False
    warnings: list[str] = field(default_factory=list)


def clean_text(raw_text: str) -> str:
    """Normalize line endings, strip control characters, and tidy whitespace while preserving line structure."""
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Replace non-breaking spaces and tabs with single spaces
    text = text.replace("\u00a0", " ").replace("\t", " ")
    # Remove non-printable control characters except newline
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Collapse multiple spaces within each line
    lines = [re.sub(r"[ ]{2,}", " ", line).strip() for line in text.split("\n")]
    # Collapse 3+ consecutive blank lines into 2
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _extract_pdf(file_path: str) -> tuple[str, int, list[str]]:
    warnings = []
    try:
        reader = PdfReader(file_path)
    except Exception as exc:
        raise TextExtractionError(f"Unable to open PDF file: {exc}") from exc

    if reader.is_encrypted:
        try:
            res = reader.decrypt("")
            if res == 0:
                raise TextExtractionError("PDF is password-protected and cannot be read.")
        except TextExtractionError:
            raise
        except Exception as exc:
            raise TextExtractionError("PDF is encrypted and could not be decrypted.") from exc

    pages_text = []
    page_count = len(reader.pages)
    if page_count == 0:
        raise TextExtractionError("PDF contains zero pages.")

    for idx, page in enumerate(reader.pages):
        try:
            txt = page.extract_text() or ""
            pages_text.append(txt)
        except Exception:
            warnings.append(f"Could not cleanly extract text from page {idx + 1}.")

    combined = "\n\n".join(pages_text)
    alnum_count = len(re.findall(r"[A-Za-z0-9]", combined))
    if alnum_count < 30:
        raise OCRRequiredError(
            "This PDF appears to be scanned or image-based (no extractable text layer detected). "
            "OCR preprocessing is required before automated extraction can run."
        )
    return combined, page_count, warnings


def _extract_docx(file_path: str) -> tuple[str, int, list[str]]:
    try:
        doc = Document(file_path)
    except Exception as exc:
        raise TextExtractionError(f"Unable to parse DOCX document: {exc}") from exc

    parts = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            parts.append(para.text.strip())

    # Many resumes use borderless tables for layout
    seen_cells = set()
    for table in doc.tables:
        for row in table.rows:
            row_vals = []
            for cell in row.cells:
                cell_txt = cell.text.strip()
                if cell_txt and cell_txt not in seen_cells:
                    seen_cells.add(cell_txt)
                    row_vals.append(cell_txt)
            if row_vals:
                parts.append(" | ".join(row_vals))

    combined = "\n".join(parts)
    if len(re.findall(r"[A-Za-z0-9]", combined)) < 15:
        raise TextExtractionError("DOCX file contains insufficient readable text.")
    return combined, 1, []


def _extract_txt(file_path: str) -> tuple[str, int, list[str]]:
    warnings = []
    raw_bytes = b""
    try:
        with open(file_path, "rb") as f:
            raw_bytes = f.read()
    except OSError as exc:
        raise TextExtractionError(f"Unable to read TXT file: {exc}") from exc

    text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            if encoding not in ("utf-8-sig", "utf-8"):
                warnings.append(f"Decoded plain text using fallback encoding ({encoding}).")
            break
        except UnicodeDecodeError:
            continue

    if text is None:
        raise TextExtractionError("Unable to decode TXT resume text.")

    if len(re.findall(r"[A-Za-z0-9]", text)) < 15:
        raise TextExtractionError("TXT file contains insufficient readable text.")
    return text, 1, warnings


def extract_text(file_path: str, file_type: str) -> ExtractionResult:
    """Dispatch text extraction by file extension and return cleaned text."""
    ext = (file_type or "").lower().strip()
    if ext == "pdf":
        raw, pages, warnings = _extract_pdf(file_path)
    elif ext == "docx":
        raw, pages, warnings = _extract_docx(file_path)
    elif ext == "txt":
        raw, pages, warnings = _extract_txt(file_path)
    else:
        raise TextExtractionError(f"Unsupported file type: {ext}")

    cleaned = clean_text(raw)
    return ExtractionResult(
        text=cleaned,
        raw_text=raw,
        page_count=pages,
        ocr_required=False,
        warnings=warnings,
    )
