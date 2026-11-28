"""AiLabs Zero-Dependency Binary Document Parser (.pdf, .docx, .xlsx, .zip).

Extracts clean text & tabular Markdown from binary documents for both:
  - Prompting attachments (`POST /api/files/extract`)
  - Local RAG Knowledge Base ingestion (`POST /api/knowledge/add`)

Uses Python stdlib (`zipfile`, `xml.etree.ElementTree`, `zlib`) plus optional native
`/usr/bin/pdftotext` (with a built-in pure-Python PDF text-stream fallback when absent).
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

MAX_BINARY_BYTES = 12 * 1024 * 1024  # 12 MB upload safety cap
MAX_EXTRACTED_CHARS = 160_000
MAX_ZIP_FILES = 30
BINARY_DOC_EXTS = {".pdf", ".docx", ".xlsx", ".zip"}
TEXT_EXTS = {
    ".md", ".txt", ".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml",
    ".html", ".css", ".sh", ".sql", ".go", ".rs", ".java", ".toml", ".cfg",
    ".ini", ".csv", ".xml", ".log", ".env", ".dockerfile",
}


def _decode_pdf_literal(s: str) -> str:
    s = s.replace(r"\n", "\n").replace(r"\r", "\r").replace(r"\t", "\t")
    s = s.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
    return s


def _extract_pdf_pure_python(raw_bytes: bytes) -> str:
    """Best-effort pure-Python PDF text extractor (FlateDecode streams + Tj/TJ operators)."""
    chunks: List[str] = []
    # Collect both raw and zlib-decompressed stream blocks
    streams: List[bytes] = [raw_bytes]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.DOTALL):
        body = m.group(1)
        try:
            streams.append(zlib.decompress(body))
        except Exception:
            try:
                streams.append(zlib.decompress(body.strip()))
            except Exception:
                pass

    for block in streams:
        txt = block.decode("latin-1", errors="ignore")
        # Extract text inside BT ... ET blocks
        for bt in re.findall(r"BT(.*?)ET", txt, re.DOTALL):
            # Parenthesized string literals inside Tj or TJ arrays
            parts = re.findall(r"\(((?:\\.|[^\\()])*)\)", bt)
            if parts:
                line = "".join(_decode_pdf_literal(p) for p in parts).strip()
                if line and any(c.isalnum() for c in line):
                    chunks.append(line)

    joined = "\n".join(chunks).strip()
    return re.sub(r"\n{3,}", "\n\n", joined)


def extract_pdf_bytes(raw_bytes: bytes) -> Tuple[str, str]:
    """Extract text from PDF bytes via system `pdftotext` if available, else pure-Python fallback."""
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            proc = subprocess.run(
                [pdftotext, "-layout", "-", "-"],
                input=raw_bytes,
                capture_output=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0:
                out = proc.stdout.decode("utf-8", errors="replace").strip()
                if out:
                    return out, "pdftotext"
        except Exception:
            pass
    fallback = _extract_pdf_pure_python(raw_bytes)
    return fallback, "pure_python_pdf"


def extract_docx_bytes(raw_bytes: bytes) -> Tuple[str, int]:
    """Extract paragraphs and tables cleanly from a .docx Word file using stdlib zipfile + XML."""
    blocks: List[str] = []
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        xml_targets = [n for n in ("word/document.xml", "word/header1.xml", "word/footer1.xml") if n in zf.namelist()]
        for target in xml_targets:
            root = ET.fromstring(zf.read(target))
            # Walk body children preserving paragraph & table order
            body = root.find(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}body")
            container = body if body is not None else root
            for child in list(container):
                tag = child.tag.rsplit("}", 1)[-1]
                if tag == "p":
                    texts = [
                        (t.text or "")
                        for t in child.iter()
                        if t.tag.rsplit("}", 1)[-1] in ("t", "tab", "br")
                    ]
                    line = "".join(texts).strip()
                    if line:
                        blocks.append(line)
                elif tag == "tbl":
                    rows: List[List[str]] = []
                    for tr in child.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tr"):
                        cells = []
                        for tc in tr.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tc"):
                            cell_txt = "".join(
                                (t.text or "")
                                for t in tc.iter()
                                if t.tag.rsplit("}", 1)[-1] == "t"
                            ).strip()
                            cells.append(cell_txt.replace("|", "/"))
                        if any(cells):
                            rows.append(cells)
                    if rows:
                        cols = max(len(r) for r in rows)
                        norm = [r + [""] * (cols - len(r)) for r in rows]
                        md_tbl = [
                            "| " + " | ".join(norm[0]) + " |",
                            "| " + " | ".join(["---"] * cols) + " |",
                        ] + ["| " + " | ".join(r) + " |" for r in norm[1:]]
                        blocks.append("\n".join(md_tbl))
    return "\n\n".join(blocks).strip(), len(blocks)


def _col_letters_to_idx(ref: str) -> int:
    m = re.match(r"^([A-Z]+)", ref or "")
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def extract_xlsx_bytes(raw_bytes: bytes) -> Tuple[str, int]:
    """Extract worksheets and cells cleanly from an .xlsx workbook using stdlib zipfile + XML."""
    sections: List[str] = []
    sheet_count = 0
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot:
                if si.tag.rsplit("}", 1)[-1] != "si":
                    continue
                txt = "".join(
                    (el.text or "") for el in si.iter() if el.tag.rsplit("}", 1)[-1] == "t"
                )
                shared_strings.append(txt)

        sheet_names: List[str] = []
        if "xl/workbook.xml" in zf.namelist():
            wroot = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wroot.iter():
                if sh.tag.rsplit("}", 1)[-1] == "sheet":
                    sheet_names.append(sh.attrib.get("name") or f"Sheet{len(sheet_names) + 1}")

        sheet_files = sorted(
            n for n in zf.namelist() if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)
        )
        for s_idx, sf in enumerate(sheet_files[:20]):
            sheet_count += 1
            sname = sheet_names[s_idx] if s_idx < len(sheet_names) else Path(sf).stem
            root = ET.fromstring(zf.read(sf))
            rows: List[List[str]] = []
            for row_el in root.iter():
                if row_el.tag.rsplit("}", 1)[-1] != "row":
                    continue
                row_vals: Dict[int, str] = {}
                max_col = -1
                for c_el in list(row_el):
                    if c_el.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    c_idx = _col_letters_to_idx(c_el.attrib.get("r", "")) if c_el.attrib.get("r") else (max_col + 1)
                    ctype = c_el.attrib.get("t", "")
                    val = ""
                    if ctype == "inlineStr":
                        val = "".join((t.text or "") for t in c_el.iter() if t.tag.rsplit("}", 1)[-1] == "t")
                    else:
                        v_el = next((ch for ch in list(c_el) if ch.tag.rsplit("}", 1)[-1] == "v"), None)
                        raw_v = (v_el.text or "").strip() if v_el is not None else ""
                        if ctype == "s" and raw_v.isdigit():
                            si_i = int(raw_v)
                            val = shared_strings[si_i] if 0 <= si_i < len(shared_strings) else raw_v
                        else:
                            val = raw_v
                    row_vals[c_idx] = val.replace("\n", " ").replace("|", "/").strip()
                    if c_idx > max_col:
                        max_col = c_idx
                if max_col >= 0:
                    line = [row_vals.get(i, "") for i in range(min(max_col + 1, 40))]
                    if any(line):
                        rows.append(line)
                if len(rows) >= 250:
                    break
            if rows:
                cols = max(len(r) for r in rows)
                norm = [r + [""] * (cols - len(r)) for r in rows]
                md = [
                    f"## Sheet: {sname}",
                    "| " + " | ".join(norm[0]) + " |",
                    "| " + " | ".join(["---"] * cols) + " |",
                ] + ["| " + " | ".join(r) + " |" for r in norm[1:]]
                sections.append("\n".join(md))
    return "\n\n".join(sections).strip(), sheet_count


def extract_zip_bytes(raw_bytes: bytes) -> Tuple[str, int]:
    """Safely extract readable text/code/documents from a ZIP archive with size and count caps."""
    parts: List[str] = []
    total_chars = 0
    extracted_count = 0
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        for info in zf.infolist():
            if extracted_count >= MAX_ZIP_FILES or total_chars >= MAX_EXTRACTED_CHARS:
                break
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("__MACOSX/") or "/." in name or ".." in Path(name).parts:
                continue
            if info.file_size > 2_000_000:
                continue
            ext = Path(name).suffix.lower()
            if ext not in TEXT_EXTS and ext not in {".pdf", ".docx", ".xlsx"}:
                continue
            data = zf.read(info)
            if ext == ".pdf":
                txt, _ = extract_pdf_bytes(data)
            elif ext == ".docx":
                txt, _ = extract_docx_bytes(data)
            elif ext == ".xlsx":
                txt, _ = extract_xlsx_bytes(data)
            else:
                txt = data.decode("utf-8", errors="replace").strip()
            if not txt:
                continue
            snippet = txt[:20_000]
            parts.append(f"### Archive Entry: {name}\n{snippet}")
            total_chars += len(snippet)
            extracted_count += 1
    return "\n\n".join(parts).strip(), extracted_count


def extract_document_text(filename: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Unified entrypoint for binary (.pdf, .docx, .xlsx, .zip) or plain text document extraction."""
    if len(raw_bytes) > MAX_BINARY_BYTES:
        raise ValueError(f"File exceeds {MAX_BINARY_BYTES // (1024 * 1024)} MB safety limit.")

    clean_name = Path(filename or "document.txt").name
    ext = Path(clean_name).suffix.lower()
    parser_used = "utf8_text"
    items_count = 1

    if ext == ".pdf":
        text, parser_used = extract_pdf_bytes(raw_bytes)
        fmt = "PDF"
    elif ext == ".docx":
        text, items_count = extract_docx_bytes(raw_bytes)
        parser_used = "stdlib_docx_xml"
        fmt = "DOCX"
    elif ext == ".xlsx":
        text, items_count = extract_xlsx_bytes(raw_bytes)
        parser_used = "stdlib_xlsx_xml"
        fmt = "XLSX"
    elif ext == ".zip":
        text, items_count = extract_zip_bytes(raw_bytes)
        parser_used = "stdlib_zip_archive"
        fmt = "ZIP"
    else:
        text = raw_bytes.decode("utf-8", errors="replace").strip()
        fmt = ext.lstrip(".").upper() or "TEXT"

    truncated = False
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS] + "\n\n[...truncated for context safety...]"
        truncated = True

    if not text.strip():
        raise ValueError(
            f"No readable text could be extracted from '{clean_name}' ({fmt}). "
            "If this is a scanned image-only PDF, attach a screenshot image to a vision model instead."
        )

    return {
        "ok": True,
        "filename": clean_name,
        "format": fmt,
        "parser": parser_used,
        "items_count": items_count,
        "chars": len(text),
        "truncated": truncated,
        "text": text,
    }


def extract_from_base64(filename: str, b64_data: str) -> Dict[str, Any]:
    raw_b64 = (b64_data or "").strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    raw_bytes = base64.b64decode(raw_b64)
    return extract_document_text(filename, raw_bytes)


def extract_from_path(file_path: str | Path) -> Dict[str, Any]:
    p = Path(os.path.expanduser(str(file_path))).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    return extract_document_text(p.name, p.read_bytes())
