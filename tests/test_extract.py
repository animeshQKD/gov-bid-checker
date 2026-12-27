"""extract.py and reading_report.py, offline, on files made here (no real solicitation)."""
import json
import os
import zipfile

import openpyxl
import pymupdf

import extract
import reading_report

DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">
<w:body>
 <w:p><w:r><w:t>SECTION L - INSTRUCTIONS</w:t></w:r></w:p>
 <w:p><w:r><w:t xml:space="preserve">The offeror shall have </w:t></w:r><w:r><w:t>three (3) years</w:t></w:r><w:r><w:tab/><w:t>of experience.</w:t></w:r></w:p>
 <w:p><w:r><w:pict><w:txbxContent><w:p><w:r><w:t>9A. AMENDMENT OF SOLICITATION NO. 36C000</w:t></w:r></w:p></w:txbxContent></w:pict></w:r></w:p>
 <w:p><w:sdt><w:sdtPr><w14:checkbox><w14:checked w14:val="1"/></w14:checkbox></w:sdtPr></w:sdt><w:r><w:t> 52.219-6 applies</w:t></w:r></w:p>
 <w:p><w:r><w:fldChar><w:ffData><w:checkBox><w:default w:val="0"/></w:checkBox></w:ffData></w:fldChar></w:r><w:r><w:t> 52.219-14 applies</w:t></w:r></w:p>
 <w:tbl><w:tr><w:tc><w:p><w:r><w:t>NAICS</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>561720</w:t></w:r></w:p></w:tc></w:tr>
        <w:tr><w:tc><w:p><w:r><w:t>Size standard</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>$22.0 million</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""


def make_docx(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", DOC_XML)


def make_pdf(path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Combined Synopsis/Solicitation. This acquisition is set aside for small business.")
    doc.new_page()                                            # a page with no text: a scan would look so
    doc.save(path)
    doc.close()


def make_xlsx(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pricing"
    ws.append(["CLIN", "Description", "Price"])
    ws.append(["0001", "Janitorial services", None])
    ws.append([None, None, None])
    ws.append(["0002", "Option year 1", 1250.5])
    wb.save(path)


def make_notice(folder):
    os.makedirs(folder)
    make_pdf(os.path.join(folder, "01_Solicitation.pdf"))
    make_docx(os.path.join(folder, "02_Amendment.docx"))
    make_xlsx(os.path.join(folder, "03_Price.xlsx"))
    with open(os.path.join(folder, "04_Old.doc"), "wb") as f:
        f.write(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100)
    with open(os.path.join(folder, "05_Wage.txt"), "w", encoding="utf-8") as f:
        f.write("WD 15-5377\n\nRate 21.62\n")
    with open(os.path.join(folder, "description.json"), "w", encoding="utf-8") as f:
        json.dump({"description": "<p>Services for&nbsp;the <b>base</b></p><ul><li>NAICS 561720</li></ul>"}, f)
    with open(os.path.join(folder, "manifest.json"), "w") as f:
        f.write("{}")


def test_read_notice(tmp_path):
    folder = tmp_path / "n1"
    make_notice(str(folder))
    files = extract.read_notice(str(folder))
    assert [f.name for f in files] == ["description.json", "01_Solicitation.pdf", "02_Amendment.docx",
                                       "03_Price.xlsx", "04_Old.doc", "05_Wage.txt"]     # no manifest
    desc, pdf, docx, xlsx, old, txt = files
    assert desc.blocks[0].text == "Services for the base\n• NAICS 561720"
    assert pdf.kind == "pdf" and pdf.pages == 2 and pdf.empty_pages == [2]
    assert pdf.blocks[0].where == "p. 1" and "set aside for small business" in pdf.blocks[0].text
    text = docx.blocks[0].text
    assert docx.kind == "docx" and docx.blocks[0].where == "paragraphs 1-7"
    assert "The offeror shall have three (3) years\tof experience." in text
    assert "9A. AMENDMENT OF SOLICITATION NO. 36C000" in text                 # text box kept
    assert "☒ 52.219-6 applies" in text and "☐ 52.219-14 applies" in text   # both kinds of check box
    assert "NAICS | 561720" in text and "Size standard | $22.0 million" in text
    assert xlsx.blocks[0].where == "sheet Pricing rows 1-4"
    assert xlsx.blocks[0].text == "CLIN | Description | Price\n0001 | Janitorial services\n0002 | Option year 1 | 1250.5"
    assert old.kind == "ole" and old.status.startswith("not read: old binary Office") and not old.blocks
    assert txt.blocks[0].where == "lines 1-3" and "Rate 21.62" in txt.blocks[0].text


def test_kind_comes_from_the_bytes(tmp_path):
    p = tmp_path / "named.docx"
    make_pdf(str(p))
    assert extract.read_file(str(p)).kind == "pdf"
    q = tmp_path / "broken.pdf"
    q.write_bytes(b"%PDF-1.7 not really")
    f = extract.read_file(str(q))
    assert f.kind == "pdf" and f.status.startswith("not read:") and f.blocks == []


def test_long_text_is_split_into_blocks(tmp_path):
    p = tmp_path / "long.txt"
    p.write_text("\n".join("line %04d " % i + "x" * 90 for i in range(60)), encoding="utf-8")
    blocks = extract.read_file(str(p)).blocks
    assert len(blocks) == 5 and blocks[0].where == "lines 1-14" and blocks[-1].where == "lines 57-60"
    assert all(len(b.text) <= extract.BLOCK_CHARS for b in blocks)


def test_reading_report_hides_held_out(tmp_path):
    docs = tmp_path / "documents"
    make_notice(str(docs / "devA"))
    make_notice(str(docs / "heldB"))
    sets = tmp_path / "sets2.json"
    sets.write_text(json.dumps({"development": ["devA"], "held_out": ["heldB"], "reserves": []}), encoding="utf-8")
    rounds = {2: {"sets": str(sets)}}
    out = tmp_path / "r.txt"
    assert reading_report.main(["--out", str(out)], docs_dir=str(docs), rounds=rounds) == 0
    text = out.read_text(encoding="utf-8")
    assert "1. devA: 5 of 6 files read, 1 of 2 PDF pages without text" in text
    assert "04_Old.doc: not read: old binary Office" in text
    assert "heldB" not in text and "held_out: 1 notices" in text and "not read 1" in text


def make_scan(path, words="This acquisition is set aside for small business concerns under NAICS 561720."):
    """A PDF page that is only a picture of text, as a scanner makes it."""
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((72, 100), words, fontsize=14)
    pix = page.get_pixmap(dpi=300)
    out = pymupdf.open()
    out.new_page(width=page.rect.width, height=page.rect.height).insert_image(page.rect, pixmap=pix)
    out.save(path)
    src.close()
    out.close()


def test_scanned_page_without_ocr_is_listed(tmp_path):
    p = tmp_path / "scan.pdf"
    make_scan(str(p))
    f = extract.read_file(str(p))
    assert f.empty_pages == [1] and f.ocr_pages == [] and f.blocks == []


def test_scanned_page_is_read_by_ocr(tmp_path):
    import pytest
    import ocr
    if not ocr.available():
        pytest.skip("no tessdata/eng.traineddata: run python fetch_ocr_data.py")
    p = tmp_path / "scan.pdf"
    make_scan(str(p))
    f = extract.read_file(str(p), use_ocr=True)
    assert f.empty_pages == [1] and f.ocr_pages == [1] and f.blocks[0].where == "p. 1 (OCR)"
    assert "set aside for small business" in f.blocks[0].text and "561720" in f.blocks[0].text
