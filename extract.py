r"""
extract.py - Phase 1: every file of a notice as text blocks that know where they come from (DECISIONS.md, D5).

    from extract import read_notice
    for f in read_notice(r"documents\afbb742bf8644ffb8343434124eb3965"):
        f.name, f.kind, f.status, f.pages, f.empty_pages
        for b in f.blocks: b.where, b.text          # "p. 3", "paragraphs 12-30", "sheet Pricing rows 1-40"

What each kind of file gives (the kind comes from the file's first bytes, not its name):
  * PDF: one block per page, read with PyMuPDF in reading order (sort=True, as in project 2). A page with
    fewer than MIN_PAGE_CHARS characters is listed in empty_pages: a scan or a picture. With ocr=True
    (and Tesseract's English file in tessdata/: python fetch_ocr_data.py) such a page is read by project
    5's ocr.py, and its block says so ("p. 3 (OCR)"); ocr_pages lists the pages read that way.
  * Word (.docx): read from word/document.xml directly (D5: python-docx missed the text of SF 30 forms):
    every paragraph with every text run under it, text boxes and form fields included; tables as rows
    "cell | cell"; a check box as ☒ (ticked) or ☐. Paragraphs are grouped into blocks of about
    BLOCK_CHARS characters, each saying which paragraphs it holds.
  * Excel (.xlsx): each sheet's rows as "cell | cell", blocks of about BLOCK_CHARS characters with their
    sheet and rows. Values as stored (formulas are not recomputed).
  * Plain text (.txt): blocks of lines.
  * The notice's description (description.json, fetched from the API): its HTML as text, one block.
  * Old binary Office files (.doc, .xls) and anything else: not read in version 1; the status says why.
No text is changed: a later step quotes these blocks, and a quote must match the file.
"""
import html
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

MIN_PAGE_CHARS = 50
BLOCK_CHARS = 1500
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
SKIP = {"manifest.json", "notice.json"}       # notice.json: the API record, read by notice.py


@dataclass
class Block:
    where: str
    text: str


@dataclass
class FileText:
    name: str
    kind: str                       # pdf, docx, xlsx, txt, description, doc-or-xls (old Office), other
    status: str = "read"            # "read", or "not read: <why>"
    blocks: list = field(default_factory=list)
    pages: int = None
    empty_pages: list = field(default_factory=list)
    ocr_pages: list = field(default_factory=list)

    @property
    def chars(self):
        return sum(len(b.text) for b in self.blocks)


def sniff_kind(path):
    """pdf, docx, xlsx, zip, ole, txt or other, from the first bytes (and, for zips, what they hold)."""
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            return "other"
        if "word/document.xml" in names:
            return "docx"
        if "xl/workbook.xml" in names:
            return "xlsx"
        return "zip"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "ole"
    if path.lower().endswith(".txt"):
        return "txt"
    return "other"


def _chunks(units, label):
    """Group (index, text) units into blocks of about BLOCK_CHARS characters; label(first, last) names them."""
    blocks, buf, first, size = [], [], None, 0
    for i, text in units:
        if not text.strip():
            continue
        if buf and size + len(text) > BLOCK_CHARS:
            blocks.append(Block(label(first, last), "\n".join(buf)))
            buf, first, size = [], None, 0
        if first is None:
            first = i
        buf.append(text)
        last = i
        size += len(text) + 1
    if buf:
        blocks.append(Block(label(first, last), "\n".join(buf)))
    return blocks


def _span(word, first, last):
    return f"{word} {first}" if first == last else f"{word}s {first}-{last}"


def ocr_text(page):
    """The page's text by OCR (project 5's ocr.py), or '' for a blank page."""
    import ocr
    one = ocr.read_page(page)
    if one is None:
        return ""
    try:
        return one[0].get_text("text", sort=True)
    finally:
        one.close()


def read_pdf(path, ft, use_ocr=False):
    import pymupdf
    can_ocr = False
    if use_ocr:
        import ocr
        can_ocr = ocr.available()
    with pymupdf.open(path) as doc:
        ft.pages = doc.page_count
        for n, page in enumerate(doc, start=1):
            text = page.get_text("text", sort=True)
            where = f"p. {n}"
            if len(text.strip()) < MIN_PAGE_CHARS:
                ft.empty_pages.append(n)
                if can_ocr:
                    read = ocr_text(page)
                    if len(read.strip()) > len(text.strip()):
                        text, where = read, f"p. {n} (OCR)"
                        ft.ocr_pages.append(n)
            if text.strip():
                ft.blocks.append(Block(where, text.rstrip()))


def _run_text(el):
    """The text of a paragraph or cell: runs, tabs, breaks and check boxes, in document order."""
    out = []
    for node in el.iter():
        tag = node.tag
        if tag == W + "t":
            out.append(node.text or "")
        elif tag == W + "tab":
            out.append("\t")
        elif tag in (W + "br", W + "cr"):
            out.append("\n")
        elif tag == W14 + "checked":                          # a content-control check box
            out.append("☒" if node.get(W14 + "val") in ("1", "true") else "☐")
        elif tag == W + "checkBox":                           # a legacy form-field check box
            checked = node.find(W + "checked")
            default = node.find(W + "default")
            if checked is not None:
                on = checked.get(W + "val", "1") in ("1", "true", "on")
            else:
                on = default is not None and default.get(W + "val") in ("1", "true", "on")
            out.append("☒" if on else "☐")
    return "".join(out)


def _docx_units(body):
    """(paragraph number, text) for each paragraph and table row at the top level of the body."""
    n = 0
    for child in body:
        if child.tag == W + "p":
            n += 1
            yield n, _run_text(child)
        elif child.tag == W + "tbl":
            for row in child.iter(W + "tr"):
                n += 1
                cells = [re.sub(r"\s+", " ", _run_text(c)).strip() for c in row.findall(W + "tc")]
                yield n, " | ".join(cells)
        elif child.tag == W + "sdt":                      # a content control around paragraphs
            for p in child.iter(W + "p"):
                n += 1
                yield n, _run_text(p)


def read_docx(path, ft):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(W + "body")
    ft.blocks = _chunks(list(_docx_units(body if body is not None else [])),
                        lambda a, b: _span("paragraph", a, b))


def read_xlsx(path, ft):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
                cells = ["" if v is None else str(v).strip() for v in row]
                while cells and not cells[-1]:
                    cells.pop()
                if any(cells):
                    rows.append((i, " | ".join(cells)))
            ft.blocks += _chunks(rows, lambda a, b, s=ws.title: f"sheet {s} " + _span("row", a, b))
    finally:
        wb.close()


def read_txt(path, ft):
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    ft.blocks = _chunks(list(enumerate(text.splitlines(), start=1)), lambda a, b: _span("line", a, b))


def html_to_text(s):
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>|</h\d>", "\n", s or "")
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    return "\n".join(line.strip() for line in s.splitlines() if line.strip())


def read_description(path, ft):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    text = html_to_text(data.get("description", "") if isinstance(data, dict) else "")
    if text:
        ft.blocks = [Block("description", text)]


READERS = {"pdf": read_pdf, "docx": read_docx, "xlsx": read_xlsx, "txt": read_txt}


def read_file(path, use_ocr=False):
    name = os.path.basename(path)
    if name == "description.json":
        ft = FileText(name, "description")
        read_description(path, ft)
        return ft
    kind = sniff_kind(path)
    ft = FileText(name, kind)
    if kind == "ole":
        ft.status = "not read: old binary Office file (.doc or .xls), not read in version 1"
    elif kind not in READERS:
        ft.status = f"not read: {kind} file"
    else:
        try:
            if kind == "pdf":
                read_pdf(path, ft, use_ocr)
            else:
                READERS[kind](path, ft)
        except Exception as err:                  # a damaged file must not stop the notice
            ft.status = f"not read: {type(err).__name__}: {str(err)[:120]}"
            ft.blocks = []
    return ft


def read_notice(folder, use_ocr=False):
    """Every file of a notice's folder (the description first, then the attachments in order)."""
    names = sorted(n for n in os.listdir(folder) if n not in SKIP and os.path.isfile(os.path.join(folder, n)))
    names.sort(key=lambda n: n != "description.json")
    return [read_file(os.path.join(folder, n), use_ocr) for n in names]
