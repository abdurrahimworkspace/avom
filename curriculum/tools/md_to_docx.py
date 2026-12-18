"""
AVOM Strict Black-Only & Transparent-Background Markdown-to-DOCX Exporter.

Enforces project documentation rules:
- 100% pure black text (#000000) across all headings, prose, tables, code, and footers.
- ZERO colored backgrounds or highlights (all backgrounds remain transparent).
- Clean structural layout via typography and thin black borders (#000000) only.
- Automated XML verification on the generated .docx archive.
"""

from __future__ import annotations

import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BLACK = RGBColor(0, 0, 0)
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
INLINE_RE = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[[^\]]+\]\([^)]+\))")
NUM_LIST_RE = re.compile(r"^(\d+)\.\s+(.*)$")


def set_run_black(run, font_name: str = "Calibri", size_pt: float = 10.5, bold: bool = False, italic: bool = False) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = BLACK
    rPr = run._r.get_or_add_rPr()
    for tag in ("w:highlight", "w:shd"):
        el = rPr.find(qn(tag))
        if el is not None:
            rPr.remove(el)
    color_el = rPr.find(qn("w:color"))
    if color_el is not None:
        for attr in ("w:themeColor", "w:themeShade", "w:themeTint"):
            color_el.attrib.pop(qn(attr), None)
        color_el.set(qn("w:val"), "000000")


def scrub_all_styles_strict_black(doc: Document) -> None:
    """Force every style in styles.xml to pure black with zero shading/highlights."""
    styles_el = doc.styles._element
    for rPr in styles_el.iter(qn("w:rPr")):
        for tag in ("w:highlight", "w:shd"):
            for el in list(rPr.findall(qn(tag))):
                rPr.remove(el)
        color_el = rPr.find(qn("w:color"))
        if color_el is None:
            color_el = OxmlElement("w:color")
            rPr.append(color_el)
        for attr in ("w:themeColor", "w:themeShade", "w:themeTint"):
            color_el.attrib.pop(qn(attr), None)
        color_el.set(qn("w:val"), "000000")

    for pPr in styles_el.iter(qn("w:pPr")):
        for el in list(pPr.findall(qn("w:shd"))):
            pPr.remove(el)

    for tcPr in styles_el.iter(qn("w:tcPr")):
        for el in list(tcPr.findall(qn("w:shd"))):
            tcPr.remove(el)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = BLACK


def set_paragraph_border(paragraph, side: str, sz: str = "6", space: str = "4") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    bdr = OxmlElement(f"w:{side}")
    bdr.set(qn("w:val"), "single")
    bdr.set(qn("w:sz"), sz)
    bdr.set(qn("w:space"), space)
    bdr.set(qn("w:color"), "000000")
    pBdr.append(bdr)


def set_table_black_borders(table) -> None:
    tblPr = table._tbl.tblPr
    tblBorders = tblPr.find(qn("w:tblBorders"))
    if tblBorders is not None:
        tblPr.remove(tblBorders)
    tblBorders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "4")
        b.set(qn("w:space"), "0")
        b.set(qn("w:color"), "000000")
        tblBorders.append(b)
    tblPr.append(tblBorders)

    for shd in list(tblPr.iter(qn("w:shd"))):
        shd.getparent().remove(shd)


def set_cell_padding(cell, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for shd in list(tcPr.findall(qn("w:shd"))):
        tcPr.remove(shd)
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is not None:
        tcPr.remove(tcMar)
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def add_inline_runs(paragraph, text: str, base_size: float = 10.5, force_bold: bool = False, force_italic: bool = False) -> None:
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            r = paragraph.add_run(text[pos:m.start()])
            set_run_black(r, "Calibri", base_size, bold=force_bold, italic=force_italic)

        tok = m.group(0)
        if tok.startswith("`") and tok.endswith("`"):
            r = paragraph.add_run(tok[1:-1])
            set_run_black(r, "Consolas", max(base_size - 1.0, 8.5), bold=force_bold, italic=force_italic)
        elif tok.startswith("**") and tok.endswith("**"):
            add_inline_runs(paragraph, tok[2:-2], base_size, force_bold=True, force_italic=force_italic)
        elif tok.startswith("*") and tok.endswith("*"):
            add_inline_runs(paragraph, tok[1:-1], base_size, force_bold=force_bold, force_italic=True)
        elif tok.startswith("[") and "](" in tok and tok.endswith(")"):
            mid = tok.index("](")
            label = tok[1:mid]
            url = tok[mid + 2:-1]
            rendered = label if not url.startswith("http") else f"{label} ({url})"
            r = paragraph.add_run(rendered)
            set_run_black(r, "Calibri", base_size, bold=force_bold, italic=force_italic)
        pos = m.end()

    if pos < len(text):
        r = paragraph.add_run(text[pos:])
        set_run_black(r, "Calibri", base_size, bold=force_bold, italic=force_italic)


def add_page_number_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = 2  # right aligned
    r1 = p.add_run("AVOM Academy  |  Halaman ")
    set_run_black(r1, "Calibri", 8.5)

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r_pg = p.add_run()
    set_run_black(r_pg, "Calibri", 8.5)
    r_pg._r.append(fld_begin)
    r_pg._r.append(instr)
    r_pg._r.append(fld_sep)
    r_pg._r.append(fld_end)


def is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return False
    cells = [c.strip() for c in stripped.strip("|").split("|")]
    return all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c != "")


def parse_table_row(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    parts = re.split(r"(?<!\\)\|", stripped)
    return [p.replace("\\|", "|").strip() for p in parts]


def convert_markdown_to_docx(md_path: Path, docx_path: Path) -> None:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    doc = Document()
    scrub_all_styles_strict_black(doc)

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    add_page_number_footer(section)

    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < len(lines) and lines[i].strip().startswith("```"):
                i += 1

            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.1
            p.paragraph_format.keep_together = True
            set_paragraph_border(p, "left", sz="8", space="8")
            code_text = "\n".join(code_lines) if code_lines else " "
            r = p.add_run(code_text)
            set_run_black(r, "Consolas", 8.5)
            continue

        if stripped in ("---", "***", "___"):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            set_paragraph_border(p, "bottom", sz="4", space="1")
            i += 1
            continue

        if stripped.startswith("# "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            set_paragraph_border(p, "bottom", sz="6", space="4")
            add_inline_runs(p, stripped[2:].strip(), base_size=15.0, force_bold=True)
            i += 1
            continue

        if stripped.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            add_inline_runs(p, stripped[3:].strip(), base_size=12.5, force_bold=True)
            i += 1
            continue

        if stripped.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
            add_inline_runs(p, stripped[4:].strip(), base_size=11.0, force_bold=True)
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            headers = parse_table_row(lines[i])
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(parse_table_row(lines[i]))
                i += 1

            col_count = len(headers)
            table = doc.add_table(rows=1 + len(rows), cols=col_count)
            table.autofit = True
            set_table_black_borders(table)

            for c_idx, h_text in enumerate(headers):
                cell = table.rows[0].cells[c_idx]
                set_cell_padding(cell)
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(1)
                cp.paragraph_format.space_after = Pt(1)
                add_inline_runs(cp, h_text, base_size=9.5, force_bold=True)

            for r_idx, row_vals in enumerate(rows):
                for c_idx in range(col_count):
                    val = row_vals[c_idx] if c_idx < len(row_vals) else ""
                    cell = table.rows[r_idx + 1].cells[c_idx]
                    set_cell_padding(cell)
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_before = Pt(1)
                    cp.paragraph_format.space_after = Pt(1)
                    add_inline_runs(cp, val, base_size=9.5)

            spacer = doc.add_paragraph()
            spacer.paragraph_format.space_before = Pt(0)
            spacer.paragraph_format.space_after = Pt(4)
            continue

        if stripped.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(4)
            set_paragraph_border(p, "left", sz="6", space="6")
            add_inline_runs(p, stripped[2:].strip(), base_size=10.0, force_italic=True)
            i += 1
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            item = stripped[2:].strip()
            bullet_prefix = "•  "
            if item.startswith("[ ] "):
                bullet_prefix = "☐  "
                item = item[4:].strip()
            elif item.startswith("[x] ") or item.startswith("[X] "):
                bullet_prefix = "☑  "
                item = item[4:].strip()

            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.7)
            p.paragraph_format.first_line_indent = Cm(-0.4)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(3)
            r_b = p.add_run(bullet_prefix)
            set_run_black(r_b, "Calibri", 10.5)
            add_inline_runs(p, item, base_size=10.5)
            i += 1
            continue

        m_num = NUM_LIST_RE.match(stripped)
        if m_num:
            num, item = m_num.group(1), m_num.group(2).strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.75)
            p.paragraph_format.first_line_indent = Cm(-0.45)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(3)
            r_n = p.add_run(f"{num}. ")
            set_run_black(r_n, "Calibri", 10.5, bold=True)
            add_inline_runs(p, item, base_size=10.5)
            i += 1
            continue

        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith("|")
                or nxt.startswith("- ")
                or nxt.startswith("* ")
                or nxt.startswith("> ")
                or nxt in ("---", "***", "___")
                or NUM_LIST_RE.match(nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1

        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.15
        add_inline_runs(p, " ".join(para_lines), base_size=10.5)

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))


def verify_docx_strict_black(docx_path: Path) -> None:
    """Inspect XML inside .docx ZIP to ensure 100% black font and zero shading/highlight."""
    violations: list[str] = []
    with zipfile.ZipFile(docx_path, "r") as zf:
        xml_targets = [
            name
            for name in zf.namelist()
            if name == "word/document.xml"
            or name == "word/styles.xml"
            or name.startswith("word/header")
            or name.startswith("word/footer")
        ]
        for target in xml_targets:
            root = ET.fromstring(zf.read(target))
            for el in root.iter():
                tag = el.tag.split("}")[-1]
                if tag == "highlight":
                    violations.append(f"{target}: found <w:highlight> ({el.attrib})")
                elif tag == "shd":
                    fill = el.get(f"{{{W_NS}}}fill", "")
                    if fill not in ("", "auto", "none"):
                        violations.append(f"{target}: found <w:shd w:fill='{fill}'>")
                elif tag == "color":
                    val = el.get(f"{{{W_NS}}}val", "")
                    theme = el.get(f"{{{W_NS}}}themeColor")
                    if theme is not None or (val not in ("000000", "auto")):
                        violations.append(
                            f"{target}: found non-black <w:color val='{val}' themeColor='{theme}'>"
                        )

    if violations:
        raise SystemExit(
            f"STRICT BLACK/TRANSPARENT AUDIT FAILED for {docx_path}:\n" + "\n".join(violations[:20])
        )
    print(f"STRICT BLACK/TRANSPARENT AUDIT PASSED: {docx_path}")


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python md_to_docx.py <input.md> <output.docx>", file=sys.stderr)
        return 2
    in_md = Path(sys.argv[1])
    out_docx = Path(sys.argv[2])
    convert_markdown_to_docx(in_md, out_docx)
    verify_docx_strict_black(out_docx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
