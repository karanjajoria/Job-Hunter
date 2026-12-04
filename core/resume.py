import re
from pathlib import Path

def extract_text(path):
    p = Path(path); ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    if ext == ".docx":
        from docx import Document
        return "\n".join(x.text for x in Document(str(p)).paragraphs)
    return p.read_text(errors="ignore")

def md_to_docx(md, out):
    from docx import Document
    d = Document()
    for line in md.splitlines():
        s = line.strip().replace("**", "")
        if not s: continue
        if s.startswith("# "): d.add_heading(s[2:], 0)
        elif s.startswith("## "): d.add_heading(s[3:], 1)
        elif s[:2] in ("- ", "* ", "• "): d.add_paragraph(s[2:], style="List Bullet")
        else: d.add_paragraph(s)
    d.save(str(out))
