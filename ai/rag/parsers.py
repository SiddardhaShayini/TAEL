"""Document parsers for plain text, code, DOCX, PDF (pypdf + optional pypdfium2), and OCR (Tesseract)."""

from __future__ import annotations

import io
from pathlib import Path
import shutil
from typing import List, Optional, Tuple
import xml.etree.ElementTree as ET
import zipfile

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".py",
    ".rs",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".css",
    ".sql",
    ".csv",
    ".log",
    ".ps1",
    ".sh",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}


class DocumentParseError(RuntimeError):
    """Raised when a document cannot be read or parsed."""


class OcrUnavailableError(DocumentParseError):
    """Raised when OCR is needed but Tesseract OCR binary is not installed."""


def resolve_tesseract_cmd(configured_path: str = "") -> Optional[str]:
    """Locate tesseract.exe from config, PATH, or standard Windows install path."""
    if configured_path and Path(configured_path).is_file():
        return configured_path
    from_path = shutil.which("tesseract")
    if from_path:
        return from_path
    default_win = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if default_win.is_file():
        return str(default_win)
    return None


def _ocr_pil_image(image: object, tesseract_cmd: str = "") -> str:
    import pytesseract

    resolved = resolve_tesseract_cmd(tesseract_cmd)
    if resolved is None:
        raise OcrUnavailableError(
            "Tesseract OCR binary not found. Install UB-Mannheim.TesseractOCR or set "
            "[paths].tesseract_path in config/default.toml."
        )
    pytesseract.pytesseract.tesseract_cmd = resolved
    return str(pytesseract.image_to_string(image)).strip()


def _parse_docx(path: Path) -> str:
    """Extract paragraph text from a .docx archive using Python stdlib only."""
    try:
        with zipfile.ZipFile(path, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                raise DocumentParseError(f"Invalid DOCX archive (missing word/document.xml): {path}")
            xml_bytes = zf.read("word/document.xml")
    except zipfile.BadZipFile as exc:
        raise DocumentParseError(f"Corrupt DOCX file: {path}") from exc

    root = ET.fromstring(xml_bytes)
    paragraphs: List[str] = []
    for p in root.iter():
        if p.tag.endswith("}p"):
            texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
            joined = "".join(texts).strip()
            if joined:
                paragraphs.append(joined)
    return "\n\n".join(paragraphs).strip()


def parse_document_pages(
    file_path: Path | str, *, tesseract_path: str = ""
) -> Tuple[List[Tuple[Optional[int], str]], str]:
    """Extract ``([(page_number, text), ...], mime_type)`` from a local file."""
    path = Path(file_path)
    if not path.is_file():
        raise DocumentParseError(f"Document file not found: {path}")

    ext = path.suffix.lower()

    if ext in TEXT_EXTENSIONS:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        mime = "text/markdown" if ext in (".md", ".markdown") else "text/plain"
        return ([(None, text)] if text else []), mime

    if ext == ".docx":
        text = _parse_docx(path)
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        return ([(None, text)] if text else []), mime

    if ext == ".pdf":
        from pypdf import PdfReader

        pages: List[Tuple[Optional[int], str]] = []
        try:
            reader = PdfReader(str(path))
        except Exception as exc:
            raise DocumentParseError(f"Failed to read PDF file '{path}': {exc}") from exc

        pdfium_doc = None
        try:
            for page_index, page in enumerate(reader.pages):
                try:
                    page_txt = (page.extract_text() or "").strip()
                except Exception:
                    page_txt = ""
                if len(page_txt) < 20:
                    ocr_txt = ""
                    if resolve_tesseract_cmd(tesseract_path) is not None:
                        try:
                            import pypdfium2 as pdfium

                            if pdfium_doc is None:
                                pdfium_doc = pdfium.PdfDocument(str(path))
                            pdf_page = pdfium_doc[page_index]
                            bitmap = pdf_page.render(scale=150 / 72.0)
                            pil_img = bitmap.to_pil()
                            try:
                                ocr_txt = _ocr_pil_image(pil_img, tesseract_cmd=tesseract_path)
                            finally:
                                pil_img.close()
                        except (ImportError, OcrUnavailableError):
                            ocr_txt = ""
                    if ocr_txt:
                        page_txt = ocr_txt
                if page_txt:
                    pages.append((page_index + 1, page_txt))
        finally:
            if pdfium_doc is not None:
                try:
                    pdfium_doc.close()
                except Exception:
                    pass
        return pages, "application/pdf"

    if ext in IMAGE_EXTENSIONS:
        from PIL import Image

        with Image.open(path) as img:
            ocr_txt = _ocr_pil_image(img, tesseract_cmd=tesseract_path)
        return ([(None, ocr_txt)] if ocr_txt else []), f"image/{ext.lstrip('.')}"

    raise DocumentParseError(f"Unsupported document extension: {ext}")


def parse_document(file_path: Path | str, *, tesseract_path: str = "") -> tuple[str, str]:
    """Extract joined text and MIME type from a local file."""
    pages, mime = parse_document_pages(file_path, tesseract_path=tesseract_path)
    joined = "\n\n".join(text for _, text in pages).strip()
    return joined, mime
