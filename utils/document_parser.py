"""Document parsing for PDF, DOCX, TXT/MD inputs used by the PRD Assessment Agent."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

try:
    import pdfplumber  # type: ignore
except Exception:  # pragma: no cover - pdfplumber optional at import time
    pdfplumber = None

try:
    import PyPDF2  # type: ignore
except Exception:  # pragma: no cover
    PyPDF2 = None

try:
    from docx import Document  # type: ignore
except Exception:  # pragma: no cover
    Document = None

# A PDF yielding fewer chars than this (across all pages) is treated as scanned/image-only.
SCANNED_TEXT_THRESHOLD = 60


@dataclass
class ParsedDocument:
    text: str
    error: Optional[str]
    scanned: bool
    file_type: str


def extract_text_from_pdf(file_bytes: bytes) -> ParsedDocument:
    """Extract text from a PDF using pdfplumber, with PyPDF2 fallback."""
    text_parts: List[str] = []

    if pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    text_parts.append(page.extract_text() or "")
        except Exception:
            text_parts = []

    if not text_parts or all(not t.strip() for t in text_parts):
        if PyPDF2 is not None:
            try:
                reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
                text_parts = [(page.extract_text() or "") for page in reader.pages]
            except Exception as exc:  # pragma: no cover - defensive
                return ParsedDocument(
                    "", f"Failed to parse PDF: {exc}", True, "pdf"
                )

    text = "\n".join(text_parts).strip()
    # Heuristic: almost no text across all pages => scanned / image-only PDF.
    scanned = len(text) < SCANNED_TEXT_THRESHOLD and len(text_parts) > 0
    return ParsedDocument(text, None, scanned, "pdf")


def extract_text_from_docx(file_bytes: bytes) -> ParsedDocument:
    """Extract text (paragraphs + tables) from a DOCX file."""
    if Document is None:  # pragma: no cover - defensive
        return ParsedDocument("", "python-docx is not installed", False, "docx")
    doc = Document(io.BytesIO(file_bytes))
    parts: List[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return ParsedDocument("\n".join(parts).strip(), None, False, "docx")


def extract_text_from_plain(file_bytes: bytes) -> ParsedDocument:
    """Decode a TXT/MD file, trying common encodings."""
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return ParsedDocument(file_bytes.decode(enc).strip(), None, False, "text")
        except UnicodeDecodeError:
            continue
    return ParsedDocument("", "Unable to decode text file", False, "text")


def parse_uploaded_file(uploaded_file) -> ParsedDocument:
    """Parse a Streamlit UploadedFile into a ParsedDocument."""
    name = (uploaded_file.name or "").lower()
    data = uploaded_file.read()
    if name.endswith(".pdf"):
        return extract_text_from_pdf(data)
    if name.endswith(".docx"):
        return extract_text_from_docx(data)
    if name.endswith((".txt", ".md", ".markdown", ".rst")):
        return extract_text_from_plain(data)
    return ParsedDocument(
        "", f"Unsupported file type: {uploaded_file.name}", False, "unknown"
    )


# ---------------------------------------------------------------------------
# PRD heuristics
# ---------------------------------------------------------------------------

PRD_KEYWORDS = [
    "requirement",
    "user story",
    "persona",
    "scope",
    "out-of-scope",
    "kpi",
    "metric",
    "mvp",
    "feature",
    "acceptance criteria",
    "rollout",
    "risk",
    "dependency",
    "functional",
]


def looks_like_prd(text: str) -> Tuple[bool, List[str]]:
    """Heuristic check: does the text look like a PRD?"""
    low = text.lower()
    hits = [kw for kw in PRD_KEYWORDS if kw in low]
    return len(hits) >= 3, hits


# ---------------------------------------------------------------------------
# Section splitter (used for chunking very long PRDs)
# ---------------------------------------------------------------------------

_HEADER_RE = re.compile(r"^\s*#{1,6}\s+(.+)\s*$")


def split_into_sections(text: str) -> List[Tuple[str, str]]:
    """Split a markdown-ish document into (section_title, body) pairs."""
    sections: List[Tuple[str, str]] = []
    current_title = "Preamble"
    current_lines: List[str] = []
    for line in text.split("\n"):
        m = _HEADER_RE.match(line)
        if m:
            if current_lines:
                sections.append(
                    (current_title, "\n".join(current_lines).strip())
                )
            current_title = m.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_title, "\n".join(current_lines).strip()))
    return sections or [("Full document", text.strip())]